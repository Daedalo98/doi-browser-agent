"""
Playbook executor: run human-readable YAML "recipes" of actions
against the currently open page.

Actions supported:
- wait_for:       wait for a selector (visible or just present)
- type:           type text into a selector (supports {{DOI}} placeholder)
- press:          press a key on a selector (e.g., Enter)
- click:          click a selector
- click_if_visible: click if selector resolves to a visible element (skip otherwise)
- sleep:          wait for N seconds
- wait_for_pdf:   wait for a network response with Content-Type application/pdf

You can run playbook AFTER letting the human solve CAPTCHA
by using the CLI flag --pause-before.
"""

from typing import Dict, Any, Optional
import time
import yaml
from playwright.sync_api import Page, TimeoutError as PWTimeoutError
from .logger import info, ok, warn, err

class Playbook:
    def __init__(self, doc: Dict[str, Any]):
        self.doc = doc or {}

    @staticmethod
    def load(path: str) -> "Playbook":
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        return Playbook(data)

    def maybe_override_url(self) -> Optional[str]:
        return self.doc.get("target_url")

    def run(self, page: Page, doi: str, pdf_waiter, default_timeouts: Dict[str, int]):
        """
        Execute steps against the given page.
        pdf_waiter: callable(timeout_ms) -> Optional[str] to detect pdf URL via network.
        default_timeouts: fallback timeouts (e.g., {"pdf": 15000})
        """
        steps = self.doc.get("steps") or []
        for idx, step in enumerate(steps, 1):
            action = (step.get("action") or "").lower().strip()
            info(f"Playbook step {idx}/{len(steps)}: {action}")

            try:
                if action == "wait_for":
                    selector = step["selector"]
                    timeout = int(step.get("timeout", 10000))
                    page.wait_for_selector(selector, timeout=timeout, state="visible")

                elif action == "type":
                    selector = step["selector"]
                    text = step.get("text", "")
                    text = text.replace("{{DOI}}", doi)
                    box = page.locator(selector)
                    box.click()
                    box.fill("")
                    box.type(text, delay=20)

                elif action == "press":
                    selector = step["selector"]
                    key = step.get("key", "Enter")
                    page.locator(selector).press(key)

                elif action == "click":
                    selector = step["selector"]
                    page.locator(selector).first.click()

                elif action == "click_if_visible":
                    selector = step["selector"]
                    loc = page.locator(selector)
                    if loc.count() > 0:
                        try:
                            loc.first.wait_for(state="visible", timeout=1000)
                            loc.first.click()
                        except PWTimeoutError:
                            warn(f"Element not visible yet: {selector} (skipping)")

                elif action == "sleep":
                    seconds = float(step.get("seconds", 0.5))
                    time.sleep(seconds)

                elif action == "wait_for_pdf":
                    timeout = int(step.get("timeout", default_timeouts.get("pdf", 15000)))
                    url = pdf_waiter(timeout_ms=timeout)
                    if url:
                        ok(f"PDF detected by playbook: {url}")
                        # Return early: downstream runner can download this URL
                        return url
                else:
                    warn(f"Unknown action: {action} — skipping.")
            except Exception as e:
                warn(f"Step failed ({action}): {e}")
                # You can decide to continue; for robustness we don't abort the playbook here.

        return None
