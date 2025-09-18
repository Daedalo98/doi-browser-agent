"""
agent/downloader.py
Small, robust PDF downloader used by the interactive paste loop.
- Streams to disk
- Accepts either Content-Type: application/pdf OR URL ending with .pdf
- Double-checks with '%PDF-' magic bytes when possible
"""

from typing import Optional
import os, re, requests
from .logger import info, ok, warn, err

def _sanitize_filename(name: str) -> str:
    s = re.sub(r"[^\w\-.]+", "_", (name or "").strip())[:180]
    return s or "document"

def download_pdf(url: str, out_dir: str, name_hint: str) -> Optional[str]:
    """
    Download URL to out_dir/name_hint.pdf
    Returns the saved path on success, else None.
    """
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, _sanitize_filename(name_hint) + ".pdf")
    headers = {"User-Agent": "doi-browser-agent/1.2"}
    try:
        # First request to check headers and (optionally) magic bytes
        with requests.get(url, headers=headers, stream=True, timeout=25) as r:
            r.raise_for_status()
            ctype = (r.headers.get("Content-Type") or "").lower()
            looks_like_pdf = ("application/pdf" in ctype) or url.lower().endswith(".pdf")

        if not looks_like_pdf:
            # Try reading a few bytes for %PDF- magic
            with requests.get(url, headers=headers, stream=True, timeout=25) as r2:
                r2.raise_for_status()
                head = next(r2.iter_content(chunk_size=5), b"")
                if head != b"%PDF-":
                    warn(f"Not a PDF response (Content-Type={ctype!r}); skipping download.")
                    return None

        # Do the actual save (fresh stream)
        with requests.get(url, headers=headers, stream=True, timeout=35) as r3:
            r3.raise_for_status()
            with open(path, "wb") as f:
                for chunk in r3.iter_content(chunk_size=65536):
                    if chunk:
                        f.write(chunk)

        ok(f"Saved PDF -> {path}")
        return path
    except Exception as e:
        err(f"Download failed: {e}")
        return None
