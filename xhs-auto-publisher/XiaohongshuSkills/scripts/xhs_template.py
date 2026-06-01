"""
Xiaohongshu template selection mixin for long articles.
"""
import json
import time

from xhs_selectors import SELECTORS, TEMPLATE_WAIT
from xhs_utils import CDPError


class TemplateMixin:
    """Template discovery and selection for Xiaohongshu long articles."""
    def _wait_for_templates(self) -> bool:
        """Wait for template cards to appear after clicking auto-format."""
        print("[cdp_publish] Waiting for template cards to load...")
        selector = SELECTORS["template_card"]

        for attempt in range(TEMPLATE_WAIT):
            found = self._evaluate(
                f"document.querySelectorAll('{selector}').length"
            )
            if found and found > 0:
                print(f"[cdp_publish] Found {found} template card(s).")
                return True
            time.sleep(1)

        print("[cdp_publish] Warning: No template cards found within timeout.")
        return False

    def get_template_names(self) -> list[str]:
        """Get the list of available template names from the page."""
        selector = SELECTORS["template_card"]
        names = self._evaluate(f"""
            (function() {{
                var cards = document.querySelectorAll('{selector}');
                var names = [];
                for (var i = 0; i < cards.length; i++) {{
                    var title = cards[i].querySelector('.template-title');
                    names.push(title ? title.textContent.trim() : 'Template ' + i);
                }}
                return names;
            }})();
        """)
        return names or []

    def select_template(self, name: str) -> bool:
        """Select a template by clicking the card with the matching name."""
        print(f"[cdp_publish] Selecting template: {name}...")
        selector = SELECTORS["template_card"]

        clicked = self._evaluate(f"""
            (function() {{
                var cards = document.querySelectorAll('{selector}');
                for (var i = 0; i < cards.length; i++) {{
                    var title = cards[i].querySelector('.template-title');
                    if (title && title.textContent.trim() === {json.dumps(name)}) {{
                        cards[i].click();
                        return true;
                    }}
                }}
                return false;
            }})();
        """)

        if clicked:
            print(f"[cdp_publish] Template '{name}' selected.")
            time.sleep(ACTION_INTERVAL)
        else:
            print(f"[cdp_publish] Warning: Template '{name}' not found.")

        return bool(clicked)


