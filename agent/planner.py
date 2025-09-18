"""
Planner opzionale con LLM:
- se le euristiche non trovano un PDF, estraiamo i pulsanti/link principali
- chiediamo al LLM quale cliccare
- ritorniamo un selettore CSS semplice da provare
"""

from typing import Optional, List, Tuple
from playwright.sync_api import Page
from .llm import LocalLLM
from .logger import info, warn

PROMPT_PICK = """You are controlling a browser to obtain a PDF for an academic article.
Below is a list of clickable elements (index, text). Choose ONE index that is most likely to open/download the PDF.
Prefer items containing words like: PDF, Full text, Download, View PDF, Open PDF, Article PDF.
Reply ONLY with the index number. If none look promising, reply -1.

Elements:
{elems}
"""

def pick_clickable_with_llm(page: Page, llm: LocalLLM) -> Optional[str]:
    # raccogli un piccolo set di ancore/bottoni con testo significativo
    items = []
    loc = page.locator("a, button")
    count = min(loc.count(), 30)  # non troppi
    for i in range(count):
        try:
            h = loc.nth(i)
            txt = (h.inner_text() or "").strip()
            if not txt: continue
            if any(k in txt.lower() for k in ["pdf", "full text", "download", "view article", "open article"]):
                # costruiamo un selettore CSS semplice (nth-of-type è tricky; meglio usare locator nth)
                items.append((i, txt[:120]))
        except Exception:
            continue

    if not items:
        return None

    elems_str = "\n".join([f"{idx}: {txt}" for idx, txt in items])
    out = llm.complete(PROMPT_PICK.format(elems=elems_str), max_tokens=16).strip()
    try:
        choice = int(out)
    except Exception:
        warn(f"LLM returned non-integer: {out!r}")
        return None

    if choice == -1:
        return None

    # Mappa index sicuro a un locator Nth
    matches = [idx for idx, _ in items if idx == choice]
    if not matches:
        return None

    css = f"xpath=(//a|//button)[{choice+1}]"
    info(f"LLM suggests clicking element index {choice}")
    return css
