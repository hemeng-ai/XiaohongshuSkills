"""
Low-level CDP (Chrome DevTools Protocol) client.

Provides connection management, command dispatch, and JS evaluation
primitives. Used as a base class for browser automation.
"""
import json
import time
from typing import Any

import requests
import websockets.sync.client as ws_client

from xhs_selectors import CDP_HOST, CDP_PORT, XHS_CREATOR_URL
from xhs_utils import CDPError


class CDPClient:
    """Low-level CDP connection and command primitives."""

    def __init__(self, host: str = CDP_HOST, port: int = CDP_PORT, **kwargs):
        self.host = host
        self.port = port
        self.ws = None
        self._msg_id = 0
        self._event_buffer: list[dict] = []
        # Store extra kwargs for subclasses (e.g. timing_jitter, account_name)
        for key, value in kwargs.items():
            setattr(self, key, value)

    # ------------------------------------------------------------------
    # Target (tab) discovery and management
    # ------------------------------------------------------------------

    def _get_targets(self) -> list[dict]:
        """Get list of available browser targets (tabs). Retries once on failure."""
        url = f"http://{self.host}:{self.port}/json"
        for attempt in range(2):
            try:
                resp = requests.get(url, timeout=5)
                resp.raise_for_status()
                return resp.json()
            except Exception as e:
                if attempt == 0:
                    print(f"[cdp] CDP connection failed ({e}), restarting Chrome...")
                    from chrome_launcher import ensure_chrome
                    ensure_chrome(self.port)
                    time.sleep(2)
                else:
                    raise CDPError(f"Cannot reach Chrome on {self.host}:{self.port}: {e}")

    def _find_or_create_tab(
        self,
        target_url_prefix: str = "",
        create_new: bool = True,
        new_tab_url: str = "",
    ) -> str:
        """Find an existing tab matching the URL prefix, or create/reuse one.

        Args:
            target_url_prefix: If set, look for a tab whose URL starts with this.
            create_new: If True (default), create a new tab when no match is found.
                If False, reuse the first available page tab instead.
            new_tab_url: URL to open when creating a new tab. Defaults to XHS creator.
        """
        targets = self._get_targets()
        pages = [t for t in targets if t.get("type") == "page"]

        if target_url_prefix:
            for t in pages:
                if t.get("url", "").startswith(target_url_prefix):
                    return t["webSocketDebuggerUrl"]

        # Reuse existing tab when create_new is False
        if not create_new and pages:
            return pages[0]["webSocketDebuggerUrl"]

        # Create a new tab
        tab_url = new_tab_url or XHS_CREATOR_URL
        resp = requests.put(
            f"http://{self.host}:{self.port}/json/new?{tab_url}",
            timeout=5,
        )
        if resp.ok:
            return resp.json().get("webSocketDebuggerUrl", "")

        # Fallback: use first available page
        if pages:
            return pages[0]["webSocketDebuggerUrl"]

        raise CDPError("No browser tabs available.")

    # ------------------------------------------------------------------
    # WebSocket connection
    # ------------------------------------------------------------------

    def connect(
        self,
        target_url_prefix: str = "",
        create_new: bool = True,
        new_tab_url: str = "",
        reuse_existing_tab: bool = False,
    ):
        """Connect to a Chrome tab via WebSocket.

        Args:
            target_url_prefix: Look for a tab whose URL starts with this.
            create_new: If True, create a new tab when no match found.
                If False, reuse an existing tab.
            new_tab_url: URL to open when creating a new tab.
        """
        _create = False if reuse_existing_tab else create_new
        ws_url = self._find_or_create_tab(
            target_url_prefix, create_new=_create, new_tab_url=new_tab_url,
        )
        if not ws_url:
            raise CDPError("Could not obtain WebSocket URL for any tab.")

        print(f"[cdp] Connecting to {ws_url}")
        self.ws = ws_client.connect(ws_url)
        print("[cdp] Connected to Chrome tab.")

    def disconnect(self):
        """Close the WebSocket connection."""
        if self.ws:
            self.ws.close()
            self.ws = None

    # ------------------------------------------------------------------
    # CDP command primitives
    # ------------------------------------------------------------------

    def _send(self, method: str, params: dict | None = None,
              timeout_seconds: float = 30.0) -> dict:
        """Send a CDP command and return the result.

        Buffers incoming CDP events (not command responses) in _event_buffer.
        Uses a configurable timeout to prevent deadlocks.
        """
        if not self.ws:
            raise CDPError("Not connected. Call connect() first.")

        self._msg_id += 1
        msg = {"id": self._msg_id, "method": method}
        if params:
            msg["params"] = params

        self.ws.send(json.dumps(msg))

        # Wait for the matching response, buffering events along the way
        import time as _time
        deadline = _time.monotonic() + timeout_seconds
        while True:
            remaining = deadline - _time.monotonic()
            if remaining <= 0:
                raise CDPError(
                    f"Timeout waiting for CDP response: {method} (id={self._msg_id})"
                )
            try:
                raw = self.ws.recv(timeout=min(0.5, remaining))
            except TimeoutError:
                continue
            except Exception as e:
                raise CDPError(f"WebSocket recv error: {e}")

            data = json.loads(raw)
            if data.get("id") == self._msg_id:
                if "error" in data:
                    raise CDPError(f"CDP error: {data['error']}")
                return data.get("result", {})
            elif "method" in data:
                # It's an incoming CDP event ??buffer it
                self._event_buffer.append(data)
            # else: unknown message, skip

    def _wait_for_cdp_event(
        self, event_method: str, timeout_seconds: float = 15.0,
    ) -> dict | None:
        """Wait for a specific CDP event, checking buffer first then stream.

        Returns the event params dict, or None on timeout.
        """
        import time as _time

        # Check buffered events first
        for i, ev in enumerate(self._event_buffer):
            if ev.get("method") == event_method:
                del self._event_buffer[i]
                return ev.get("params", {})

        # Poll from WebSocket stream
        deadline = _time.monotonic() + timeout_seconds
        while _time.monotonic() < deadline:
            remaining = deadline - _time.monotonic()
            try:
                raw = self.ws.recv(timeout=min(0.5, remaining))
                data = json.loads(raw)
                if data.get("method") == event_method:
                    return data.get("params", {})
                if "method" in data and "id" not in data:
                    self._event_buffer.append(data)
            except TimeoutError:
                continue
            except Exception:
                continue

        return None

    def _evaluate(self, expression: str) -> Any:
        """Execute JavaScript in the page and return the result value."""
        result = self._send("Runtime.evaluate", {
            "expression": expression,
            "returnByValue": True,
            "awaitPromise": True,
        })
        remote_obj = result.get("result", {})
        if remote_obj.get("subtype") == "error":
            raise CDPError(f"JS error: {remote_obj.get('description', remote_obj)}")
        return remote_obj.get("value")

    def _navigate(self, url: str):
        """Navigate the current tab to the given URL and wait for load."""
        print(f"[cdp] Navigating to {url}")
        self._send("Page.enable")
        self._send("Page.navigate", {"url": url})
        time.sleep(3)  # PAGE_LOAD_WAIT
