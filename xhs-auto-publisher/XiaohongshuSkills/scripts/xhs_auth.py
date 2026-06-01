"""
Xiaohongshu authentication mixin.

Provides login check, cookie clearing, and login page navigation.
Requires CDPClient as a base class (provides _navigate, _evaluate, _send).
"""
import time

from xhs_selectors import XHS_LOGIN_CHECK_URL


class AuthMixin:
    """Login and authentication operations for Xiaohongshu."""

    def check_login(self) -> bool:
        """Navigate to Xiaohongshu creator center and check if the user is logged in.

        Returns True if logged in. If not logged in, prints instructions
        and returns False.
        """
        self._navigate(XHS_LOGIN_CHECK_URL)
        time.sleep(2)

        # Check if we got redirected to a login page
        current_url = self._evaluate("window.location.href")
        print(f"[auth] Current URL: {current_url}")

        if "login" in current_url.lower():
            print(
                "\n[auth] NOT LOGGED IN.\n"
                "  Please scan the QR code in the Chrome window to log in,\n"
                "  then run this script again.\n"
            )
            return False

        print("[auth] Login confirmed.")
        return True

    def check_home_login(self) -> bool:
        """Navigate to Xiaohongshu main site and check if the user is logged in.

        Returns True if logged in, False if redirected to login page.
        """
        self._navigate("https://www.xiaohongshu.com")
        time.sleep(2)

        current_url = self._evaluate("window.location.href")
        print(f"[auth] 主站 URL: {current_url}")

        if "login" in current_url.lower():
            print("[auth] 主站未登录，请先扫码登录")
            return False

        print("[auth] 主站登录确认.")
        return True

    def clear_cookies(self, domain: str = ".xiaohongshu.com"):
        """Clear all cookies for the given domain to force re-login.

        Used when switching accounts.
        """
        print(f"[auth] Clearing cookies for {domain}...")
        self._send("Network.enable")
        self._send("Network.clearBrowserCookies")
        # Also clear storage
        self._send("Storage.clearDataForOrigin", {
            "origin": "https://www.xiaohongshu.com",
            "storageTypes": "cookies,local_storage,session_storage",
        })
        self._send("Storage.clearDataForOrigin", {
            "origin": "https://creator.xiaohongshu.com",
            "storageTypes": "cookies,local_storage,session_storage",
        })
        print("[auth] Cookies and storage cleared.")

    def open_login_page(self):
        """Navigate to the Xiaohongshu login page for QR code scanning.

        Used for initial login or after clearing cookies for account switch.
        """
        self._navigate(XHS_LOGIN_CHECK_URL)
        time.sleep(2)
        current_url = self._evaluate("window.location.href")
        if "login" not in current_url.lower():
            # Already logged in, navigate to login page explicitly
            self._navigate("https://creator.xiaohongshu.com/login")
            time.sleep(2)
        print(
            "\n[auth] Login page is open.\n"
            "  Please scan the QR code in the Chrome window to log in.\n"
        )
