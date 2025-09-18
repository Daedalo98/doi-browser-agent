"""
Browser management (Playwright, visible window) with:
- pick_selector(): interactive picking
- ensure_input_ready(): CAPTCHA-aware (interactive only when caller requests)
- paste_and_enter(): type doi + Enter
- wait_for_pdf_or_error(): fast loop watching network + URL + CAPTCHA
- recover_from_502(): layered recovery (reload -> cache-busted reopen -> new tab)
- auto_recover_to_input(): NON-INTERACTIVE loop to restore the previously picked input,
  but if CAPTCHA is detected, DO NOT refresh — immediately return 'captcha' so the caller can ask the human.
"""

import time, random
from typing import Optional, Tuple
from urllib.parse import urlencode, urlparse, parse_qsl, urlunparse
from playwright.sync_api import sync_playwright, Browser, BrowserContext, Page
from .logger import info, ok, warn, console

# Error text patterns commonly seen on upstream/CDN error pages (body/title)
_ERR_SNIPPETS = (
    "502 bad gateway", "bad gateway", "error 502", "gateway timeout",
    "temporarily unavailable", "service unavailable", "cloudflare", "nginx", "ray id", "upstream",
)

# CAPTCHA patterns: reCAPTCHA, hCaptcha, Cloudflare Turnstile, generic “not a robot”
_CAPTCHA_SNIPPETS = (
    "i'm not a robot", "prove you're not a robot", "verify you are human",
    "recaptcha", "g-recaptcha", "hcaptcha", "cf-challenge", "turnstile",
)

class BrowserSession:
    def __init__(self, headless: bool = False, downloads_dir: str = "data/output/downloads"):
        self.headless = headless
        self.downloads_dir = downloads_dir
        self._pw = None
        self.browser: Optional[Browser] = None
        self.context: Optional[BrowserContext] = None
        self.page: Optional[Page] = None

    def __enter__(self):
        self._pw = sync_playwright().start()
        self.browser = self._pw.chromium.launch(headless=self.headless)
        self.context = self.browser.new_context(accept_downloads=True, bypass_csp=True)
        self.page = self.context.new_page()
        info("Browser launched (visible window)." if not self.headless else "Browser launched (headless).")
        return self

    def __exit__(self, exc_type, exc, tb):
        if self.context:
            self.context.close()
        if self.browser:
            self.browser.close()
        if self._pw:
            self._pw.stop()
        info("Browser closed.")

    def goto(self, url: str):
        info(f"Navigating to: {url}")
        self.page.goto(url, wait_until="load")

    # ========== CAPTCHA / input detection helpers ==========

    def _has_captcha(self) -> bool:
        try:
            html = (self.page.content() or "").lower()
            if any(s in html for s in _CAPTCHA_SNIPPETS):
                return True
            frames = [f.url.lower() for f in self.page.frames]
            if any(("recaptcha" in u or "hcaptcha" in u or "turnstile" in u) for u in frames):
                return True
        except Exception:
            pass
        return False

    def wait_captcha_clear(self, max_wait_ms: int, check_interval_ms: int) -> bool:
        deadline = time.time() + max_wait_ms / 1000.0
        while time.time() < deadline:
            if not self._has_captcha():
                ok("CAPTCHA cleared.")
                return True
            time.sleep(check_interval_ms / 1000.0)
        warn("CAPTCHA still detected after waiting.")
        return False

    def _selector_ready(self, selector: str) -> bool:
        try:
            loc = self.page.locator(selector)
            if loc.count() == 0: return False
            el = loc.first
            el.wait_for(state="visible", timeout=800)
            try:
                disabled = el.get_attribute("disabled")
                readonly = el.get_attribute("readonly")
                if disabled or readonly: return False
            except Exception:
                pass
            return True
        except Exception:
            return False

    def selector_ready(self, selector: str) -> bool:
        return self._selector_ready(selector)

    def pick_selector(self) -> Optional[str]:
        from .picker import JS_PICKER
        info("Entering PICK mode. Hover the DOI field and CLICK it… (Esc to cancel)")
        sel = self.page.evaluate(JS_PICKER)
        if not sel:
            warn("Pick mode cancelled or no selector generated.")
            return None
        ok(f"Picked selector: {sel}")
        return sel

    def ensure_input_ready(self, selector: Optional[str],
                           repick_if_missing: bool,
                           captcha_wait_ms: int,
                           captcha_check_ms: int) -> Optional[str]:
        # If CAPTCHA present, ask human to solve (interactive)
        if self._has_captcha():
            console().print("[warn]CAPTCHA detected. Please solve it in the browser.[/warn]")
            self.wait_captcha_clear(captcha_wait_ms, captcha_check_ms)

        if selector and self._selector_ready(selector):
            return selector
        if repick_if_missing:
            console().print("[info]The DOI input is not ready or not found. Type 'p' + ENTER here, then CLICK the input field in the browser.[/info]")
            cmd = input(">> Type 'p' to pick a new input selector (or 'q' to abort): ").strip().lower()
            if cmd == "p":
                sel = self.pick_selector()
                return sel if (sel and self._selector_ready(sel)) else None
            return None
        return None

    # ========== Typing & detection ==========

    def paste_and_enter(self, selector: str, text: str):
        loc = self.page.locator(selector).first
        loc.click()
        try:
            loc.fill("")
        except Exception:
            pass
        info(f"Pasting DOI into {selector}: {text}")
        loc.type(text, delay=12)
        loc.press("Enter")

    def _page_has_502_text(self) -> bool:
        try:
            title = (self.page.title() or "").lower()
            if any(s in title for s in _ERR_SNIPPETS):
                return True
            html = (self.page.content() or "").lower()
            return any(s in html for s in _ERR_SNIPPETS)
        except Exception:
            return False

    def wait_for_pdf_or_error(self, total_timeout_ms: int) -> Tuple[Optional[str], Optional[str]]:
        """
        Returns:
          (pdf_url, None)     -> success
          (None, 'captcha')   -> CAPTCHA page appeared; caller should ask human
          (None, '502')       -> Bad Gateway
          (None, 'timeout')   -> nothing interesting within budget
        """
        deadline = time.time() + (total_timeout_ms / 1000.0)
        while time.time() < deadline:
            # Early CAPTCHA detection: refreshing is useless here.
            if self._has_captcha():
                warn("CAPTCHA detected during detection loop.")
                return None, "captcha"

            slice_ms = 700
            cur_url = self.page.url
            if cur_url.lower().endswith(".pdf"):
                ok(f"Detected PDF by URL change: {cur_url}")
                return cur_url, None
            try:
                with self.page.expect_response(lambda r: True, timeout=slice_ms) as resp_info:
                    resp = resp_info.value
                    ctype = (resp.headers.get("content-type") or "").lower()
                    status = resp.status
                    if status == 502 or "502" in (resp.status_text or "").lower():
                        return None, "502"
                    if "application/pdf" in ctype:
                        return resp.url, None
            except Exception:
                pass
            if self._page_has_502_text():
                return None, "502"
        return None, "timeout"

    # ========== 502 recovery ==========

    def _with_cache_buster(self, url: str) -> str:
        u = urlparse(url)
        q = dict(parse_qsl(u.query))
        q["_"] = str(int(time.time()*1000)) + "-" + str(random.randint(1000, 9999))
        new_q = urlencode(q)
        return urlunparse((u.scheme, u.netloc, u.path, u.params, new_q, u.fragment))

    def recover_from_502(self, start_url: str, max_reloads: int, reload_wait_ms: int) -> bool:
        # 1) Reload loop
        for i in range(max_reloads):
            if not self._page_has_502_text():
                return True
            warn(f"502 detected, reloading… ({i+1}/{max_reloads})")
            self.page.reload(wait_until="load")
            self.page.wait_for_timeout(reload_wait_ms)

        # 2) Cache-busted reopen
        if self._page_has_502_text():
            bust = self._with_cache_buster(start_url)
            warn("502 persists, reopening start URL with cache-buster.")
            self.goto(bust)
            self.page.wait_for_timeout(reload_wait_ms)
        if not self._page_has_502_text():
            ok("502 cleared after cache-busted reopen.")
            return True

        # 3) Fresh tab in same context
        warn("502 still persists, opening a fresh tab in the same session.")
        try:
            self.page.close()
        except Exception:
            pass
        self.page = self.context.new_page()
        self.goto(self._with_cache_buster(start_url))
        self.page.wait_for_timeout(reload_wait_ms)
        ok_now = not self._page_has_502_text()
        if ok_now:
            ok("502 cleared after new tab.")
        else:
            warn("502 persists after all recovery steps.")
        return ok_now

    # ========== NEW: non-interactive auto-restore ==========
    def auto_recover_to_input(self, selector: str, start_url: str, limit: int, wait_ms: int) -> Tuple[bool, Optional[str]]:
        """
        Try up to `limit` iterations to get back to a state where:
          - The page is NOT a 502 page
          - The previously-picked input `selector` is present, visible, and enabled
        IMPORTANT: If CAPTCHA is detected at any time, DO NOT refresh — return (False, 'captcha')
        Returns (restored, event) where event is None | 'captcha' | 'limit'
        """
        for attempt in range(1, max(1, limit) + 1):
            # If CAPTCHA appears, don't waste time refreshing — caller must involve the human.
            if self._has_captcha():
                warn("CAPTCHA detected during auto-recovery; skipping refresh and deferring to human.")
                return False, "captcha"

            # If ready, we’re done.
            if not self._page_has_502_text() and self._selector_ready(selector):
                ok(f"Input restored and ready (attempt {attempt}/{limit}).")
                return True, None

            warn(f"State not ready (attempt {attempt}/{limit}). Recovering…")
            # If 502, run the layered recovery; else try a quick reload, then cache-busted reopen on exception.
            if self._page_has_502_text():
                self.recover_from_502(start_url, max_reloads=1, reload_wait_ms=wait_ms)
            else:
                try:
                    self.page.reload(wait_until="load")
                    self.page.wait_for_timeout(wait_ms)
                except Exception:
                    self.goto(self._with_cache_buster(start_url))
                    self.page.wait_for_timeout(wait_ms)

        warn("Auto-recovery limit reached without restoring the input.")
        return False, "limit"
