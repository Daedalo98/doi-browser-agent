## 📄 README.md (copy/paste this whole block into `README.md`)

# doi-browser-agent

> A human-in-the-loop browser agent that pastes DOIs into a website, submits, detects PDFs fast (by network **and** URL change), downloads them, updates your input JSONL so re-runs skip successes, and robustly handles **502 Bad Gateway** and **mid-flow CAPTCHA** challenges — while you watch it act in a visible browser window.

---

## Why this exists

Bulk PDF retrieval often fails when sites use interactive flows: forms, redirects, “are you human?” checks, transient 502s, or embedded viewers. Headless scrapers die here.

This agent uses **Playwright (Python)** to open a **real Chromium window**. You:

1) solve any initial CAPTCHA/login once;
2) **press `p`** to pick (click) the DOI input field;
3) let the agent paste each DOI, submit, detect PDFs quickly, download them, and **update your JSONL**.

If mid-flow the site throws a **502**, the agent auto-recovers (reload → cache-busted reopen → fresh tab) and re-submits automatically.  
If mid-flow the site asks to **“verify you’re human”**, the agent **stops refreshing**, calls you to solve it, then resumes.

---

## Repository layout

```

doi-browser-agent/
├─ agent/
│  ├─ **init**.py
│  ├─ browser.py           # Playwright session, picking, typing, fast detection, 502 recovery, auto-restore
│  ├─ cli.py               # Command-line entry point (interactive-paste workflow)
│  ├─ config.py            # .env parsing (timeouts, recovery knobs, etc.)
│  ├─ downloader.py        # Robust PDF downloader (%PDF- magic check)
│  ├─ io\_utils.py          # JSONL read + atomic in-place update
│  ├─ logger.py            # Pretty logging to console
│  ├─ models.py            # Light article/record helper
│  ├─ picker.py            # In-page hover outline + click-to-capture selector
│  └─ playbook.py          # (optional) YAML playbook executor (not required for interactive-paste)
├─ data/
│  ├─ input/
│  │  └─ found\_urls.jsonl  # Your input JSONL (will be UPDATED on success)
│  └─ output/
│     └─ downloads/        # Saved PDFs
├─ .env.example            # Copy to .env and customize
├─ requirements.txt
└─ README.md

````

> You already have these files if you followed the setup steps. This README explains how to run and customize.

---

## Input JSONL format

Each line is a JSON object. We look for `article.doi`.  
When a DOI is successfully downloaded, we **update the same line** with:

```json
{
  "ok": true,
  "strategy": "INTERACTIVE_PASTE",
  "pdf_url": "<detected pdf url>",
  "save_path": "data/output/downloads/<doi>.pdf",
  "article": {
    "doi": "10.1234/abc.def"
  }
}
````

On the next run, successful items are **skipped**.

Minimum viable record:

```json
{"article": {"doi": "10.1234/xyz.789"}}
```

---

## Installation

1. **Create & activate a virtual environment**

   ```bash
   python -m venv .venv
   source .venv/bin/activate  # Windows: .venv\Scripts\activate
   ```

2. **Install dependencies**

   ```bash
   pip install -r requirements.txt
   ```

3. **Install Playwright browsers (Chromium only is fine)**

   ```bash
   python -m playwright install chromium
   # If Linux server/WSL is missing libs:
   python -m playwright install --with-deps chromium
   ```

---

## Configure

Copy `.env.example` → `.env` and adjust:

```dotenv
# Target page where you paste DOIs
TARGET_SITE_URL=https://example.com/doi-lookup

# Where to save PDFs
DOWNLOAD_DIR=data/output/downloads

# Fast PDF detection budget (ms) after you press Enter
PDF_DETECT_TIMEOUT_MS=6000

# Between-DOI pacing (ms)
BETWEEN_DOI_MS=300

# What to do after each attempt to reset for next DOI
NAV_ON_FAIL=back          # back | reopen | none

# 502 recovery tuning
ERROR_REFRESH_RETRIES=8
ERROR_REFRESH_WAIT_MS=600
AUTO_RECOVER_LIMIT=10     # non-interactive cycles to restore the input before asking human

# CAPTCHA handling
CAPTCHA_WAIT_MAX_MS=60000
CAPTCHA_CHECK_INTERVAL_MS=600
REPICK_IF_INPUT_MISSING=true
```

> You do **not** need to set browser selectors here — you’ll pick the input in the live page by pressing `p`.

---

## Usage (interactive paste mode)

1. Put your input file at `data/input/found_urls.jsonl`.

2. Run the agent **with a visible browser**:

   ```bash
   python -m agent.cli \
     --input data/input/found_urls.jsonl \
     --max 50 \
     --headless false \
     --interactive-paste
   ```

3. The browser opens at `TARGET_SITE_URL`.

   * If the site shows a CAPTCHA/login, **solve it now**.
   * In the terminal, type **`p`** + Enter → the page shows a blue hover outline → **click the DOI input field**.

4. Watch the agent:

   * paste each DOI,
   * press Enter,
   * detect PDFs instantly (via **network** `Content-Type: application/pdf` **or** URL ending with `.pdf`),
   * **download** the PDF,
   * **update** that line in your JSONL,
   * reset the page, go to the next DOI.

5. If the site shows **“verify you’re human” mid-flow**, the agent **won’t refresh** (that’s useless). It will prompt you to solve it, then resume.

6. If the site returns **502 Bad Gateway**, the agent **auto-recovers** (reload → cache-busted reopen → new tab in same session) and re-submits automatically. Only after *AUTO\_RECOVER\_LIMIT* cycles without success will it ask you for help.

---

## How it works (short, but sharp)

* **Picking the input**: `picker.py` injects a tiny overlay into the page; your click yields a robust CSS-like selector (prefers `#id`, falls back to tag + `nth-of-type` + `[name=]`/`[type=]` for inputs).

* **Paste + submit**: the agent focuses the selector, clears if possible, types the DOI with a small delay, then presses Enter.

* **PDF detection** *(fast and resilient)*:

  * **Race 1:** network responses for `application/pdf`
  * **Race 2:** URL change ending with `.pdf`
  * (If your site uses an embedded viewer with neither signal, we can add a “viewer present” detector for `<embed type="application/pdf">` or viewer-specific DOM.)

* **Robust 502 handling**:

  * Detects 502 in **title** and **HTML body** (many CDNs serve 200 OK with an HTML error page).
  * **Layered recovery**: `reload()` → reopen `TARGET_SITE_URL` with a timestamp cache-buster → open a **fresh tab** in the same **context** (cookies survive) and reopen.
  * After recovery, **re-submits the same DOI**.

* **Mid-flow CAPTCHA**:

  * Detected at three points; the agent **stops refreshing**, calls you to solve it, waits until it disappears, and continues.

* **Idempotent**:

  * On success, line is updated: re-runs **skip** completed DOIs.

---

## Realistic tips

* If the site is slow, bump:

  ```dotenv
  PDF_DETECT_TIMEOUT_MS=9000
  ```
* If 502s are common, bump:

  ```dotenv
  ERROR_REFRESH_RETRIES=10
  AUTO_RECOVER_LIMIT=12
  ```
* If the site behaves better by reloading from scratch every time:

  ```dotenv
  NAV_ON_FAIL=reopen
  ```

---

## Troubleshooting

* **No browser shows up**: ensure `--headless false` and your environment supports GUI (on WSL, run an X server).
* **ModuleNotFoundError: yaml**: `pip install pyyaml` (used only by optional `playbook.py`).
* **Stuck on CAPTCHA**: the agent will prompt you; solve it in the browser. If the DOI field changes after solving, press `p` to repick.
* **“Saved PDF but file is empty”**: some CDNs require a valid `User-Agent` (we set one). If needed, add cookies or auth to the Playwright context in `browser.py`.

---

## Security & ethics

* Respect each site’s terms of use and robots policies.
* Use your own credentials; the context keeps cookies **only in memory**.
* Do not hammer endpoints; adjust pacing if needed.

---

## Roadmap ideas (optional)

* Embedded PDF viewer detectors (e.g., `<embed>`, `<object>`, common viewers).
* Per-site recipes stored in `recipes/*.yaml` (already supported by `playbook.py`).
* Export a run report (success %, timing stats).
