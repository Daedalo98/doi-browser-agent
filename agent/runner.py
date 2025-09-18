"""
runner.py
Adds a minimal interactive flow:
0) open URL (you solve CAPTCHA etc.)
1) you hit 'p' in the terminal to enable pick mode,
   then click the DOI input in the browser
2) agent pastes the DOI and presses Enter
(we purposely stop here to validate the interaction sequence)
"""

from typing import Optional
from .browser import BrowserSession
from .config import Settings
from .logger import info, ok, warn

def interactive_paste_only(
    doi: str,
    settings: Settings,
    headless: bool,
    selector_cache: dict,
) -> bool:
    """
    - Opens browser (or uses existing open session via selector_cache trick).
    - Lets you pick a selector once; caches it for subsequent DOIs in the same run.
    - Pastes DOI and presses Enter.
    Returns True if the action sequence was executed.
    """
    # We open the browser once per run outside; this function assumes one session per call?
    # For simplicity here, we open/close every time this is called if no cached session.
    # In CLI we call this within a single session loop (see main), so it's efficient.
    raise NotImplementedError("This flow is controlled by CLI; see agent.cli for orchestration.")
