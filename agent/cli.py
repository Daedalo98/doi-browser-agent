"""
Interactive paste mode with:
- CAPTCHA awareness at three points:
    1) before each DOI via auto_recover_to_input (returns 'captcha' => ask human)
    2) during post-submit detection loop (returns 'captcha' => ask human)
    3) after 502 recovery if CAPTCHA appears
- fast PDF detection (network + URL change)
- strong 502 recovery (automatic)
- download on success
- update input JSONL so re-runs skip successes
- only involve human when we actually need you for CAPTCHA or repick after hitting limits
"""

import argparse
from typing import List, Dict, Any
from .config import load_settings
from .logger import info, ok, warn, err, console
from .io_utils import read_jsonl, ensure_dir, update_jsonl_record_inplace
from .models import article_from_dict
from .browser import BrowserSession
from .downloader import download_pdf

def _need_download(rec: Dict[str, Any]) -> bool:
    ok_flag = rec.get("ok")
    strategy = rec.get("strategy")
    save_path = rec.get("save_path")
    if not ok_flag:
        return True
    if ok_flag and strategy != "SKIPPED_EXISTING" and not save_path:
        return True
    return False

def collect_dois(input_path: str, max_n: int | None) -> List[str]:
    dois = []
    for rec in read_jsonl(input_path):
        art_dict = (rec.get("article") or {})
        art = article_from_dict(art_dict)
        if not _need_download(rec):
            continue
        if not art.doi:
            continue
        dois.append(art.doi)
        if max_n and len(dois) >= max_n:
            break
    return dois

def _human_solve_captcha(bs: BrowserSession, settings):
    console().print("[warn]Site is verifying you're human. Please solve the CAPTCHA in the browser window.[/warn]")
    bs.wait_captcha_clear(settings.captcha_wait_max_ms, settings.captcha_check_interval_ms)

def main():
    parser = argparse.ArgumentParser(description="Visible DOI->Paste agent (CAPTCHA-aware mid-flow, auto-restore, persistent success).")
    parser.add_argument("--input", required=True, help="Path to found_urls.jsonl (will be updated on success)")
    parser.add_argument("--max", type=int, default=None, help="Max DOIs to process")
    parser.add_argument("--headless", type=str, default="false", help="true/false (default: false)")
    parser.add_argument("--interactive-paste", action="store_true", help="Enable pick mode and paste+enter loop")
    args = parser.parse_args()

    settings = load_settings()
    ensure_dir(settings.download_dir)
    headless = str(args.headless).strip().lower() in {"1","true","yes","y"}

    input_path = args.input
    dois = collect_dois(input_path, args.max)
    info(f"Loaded {len(dois)} DOIs to process")

    if not args.interactive_paste:
        err("This run is intended for --interactive-paste. Re-run with that flag.")
        return

    successes = 0
    failures = 0
    saved_paths: List[str] = []

    with BrowserSession(headless=headless, downloads_dir=settings.download_dir) as bs:
        # 0) Human prepares baseline state once
        bs.goto(settings.target_site_url)
        console().print(
            "\n[info]Step 0[/info]: Solve initial CAPTCHA/login/consents as needed.\n"
            "When ready, [bold]type 'p' and press ENTER here[/bold] to pick the DOI field…"
        )
        while True:
            cmd = input(">> Type 'p' + ENTER to pick the field (or 'q' to quit): ").strip().lower()
            if cmd == "q":
                warn("Aborting by user request.")
                return
            if cmd == "p":
                break

        selector = bs.pick_selector()
        if not selector:
            warn("No selector was chosen; exiting.")
            return

        for i, doi in enumerate(dois, 1):
            info(f"[{i}/{len(dois)}] DOI: {doi}")

            # NON-INTERACTIVE: ensure input is restorable; if CAPTCHA appears, ask human (no refresh)
            restored, event = bs.auto_recover_to_input(
                selector=selector,
                start_url=settings.target_site_url,
                limit=settings.auto_recover_limit,
                wait_ms=settings.error_refresh_wait_ms
            )
            if not restored:
                if event == "captcha":
                    _human_solve_captcha(bs, settings)
                elif event == "limit":
                    console().print("[warn]Could not auto-restore the input after multiple attempts.\n"
                                    "Press 'p' to repick the DOI input or 's' to skip this DOI.")
                    cmd = input(">> 'p' to repick, 's' to skip: ").strip().lower()
                    if cmd == "p":
                        new_sel = bs.pick_selector()
                        if new_sel and bs.selector_ready(new_sel):
                            selector = new_sel
                        else:
                            warn("Repick failed; skipping DOI.")
                            failures += 1
                            continue
                    else:
                        warn("User skipped DOI.")
                        failures += 1
                        continue
                # After human CAPTCHA or repick, ensure selector is ready
                if not bs.selector_ready(selector):
                    warn("Input still not ready after human step; skipping DOI.")
                    failures += 1
                    continue

            # Paste & submit
            bs.paste_and_enter(selector, doi)

            # Fast detection with mid-flow CAPTCHA awareness
            pdf_url, event = bs.wait_for_pdf_or_error(settings.pdf_detect_timeout_ms)

            if pdf_url:
                ok(f"PDF detected: {pdf_url}")
                path = download_pdf(pdf_url, settings.download_dir, name_hint=doi)
                if path:
                    successes += 1
                    saved_paths.append(path)
                    update_jsonl_record_inplace(
                        input_path,
                        doi=doi,
                        update={
                            "ok": True,
                            "strategy": "INTERACTIVE_PASTE",
                            "pdf_url": pdf_url,
                            "save_path": path
                        }
                    )
                else:
                    failures += 1
            else:
                if event == "captcha":
                    # No refresh; ask human right away.
                    _human_solve_captcha(bs, settings)
                    # After solving, re-check selector, re-submit once
                    if bs.selector_ready(selector):
                        bs.paste_and_enter(selector, doi)
                        pdf_url2, event2 = bs.wait_for_pdf_or_error(settings.pdf_detect_timeout_ms)
                        if pdf_url2:
                            ok(f"PDF detected (after CAPTCHA): {pdf_url2}")
                            path = download_pdf(pdf_url2, settings.download_dir, name_hint=doi)
                            if path:
                                successes += 1
                                saved_paths.append(path)
                                update_jsonl_record_inplace(
                                    input_path,
                                    doi=doi,
                                    update={
                                        "ok": True,
                                        "strategy": "INTERACTIVE_PASTE",
                                        "pdf_url": pdf_url2,
                                        "save_path": path
                                    }
                                )
                            else:
                                failures += 1
                        else:
                            failures += 1
                            warn("No PDF after solving CAPTCHA.")
                    else:
                        # input may have changed; offer repick once
                        console().print("[warn]Input not ready after CAPTCHA. Press 'p' to repick or 's' to skip.")
                        cmd = input(">> 'p' to repick, 's' to skip: ").strip().lower()
                        if cmd == "p":
                            new_sel = bs.pick_selector()
                            if new_sel and bs.selector_ready(new_sel):
                                selector = new_sel
                                bs.paste_and_enter(selector, doi)
                                pdf_url3, event3 = bs.wait_for_pdf_or_error(settings.pdf_detect_timeout_ms)
                                if pdf_url3:
                                    ok(f"PDF detected (after CAPTCHA+repick): {pdf_url3}")
                                    path = download_pdf(pdf_url3, settings.download_dir, name_hint=doi)
                                    if path:
                                        successes += 1
                                        saved_paths.append(path)
                                        update_jsonl_record_inplace(
                                            input_path,
                                            doi=doi,
                                            update={
                                                "ok": True,
                                                "strategy": "INTERACTIVE_PASTE",
                                                "pdf_url": pdf_url3,
                                                "save_path": path
                                            }
                                        )
                                    else:
                                        failures += 1
                                else:
                                    failures += 1
                            else:
                                warn("Repick failed; skipping DOI.")
                                failures += 1
                        else:
                            warn("User skipped DOI.")
                            failures += 1

                elif event == "502":
                    # 502 already solved robustly elsewhere; keep current behaviour
                    warn("Encountered 502 after submit; trying auto-restore and re-submit once…")
                    restored2, event2 = bs.auto_recover_to_input(
                        selector=selector,
                        start_url=settings.target_site_url,
                        limit=settings.auto_recover_limit,
                        wait_ms=settings.error_refresh_wait_ms
                    )
                    if not restored2 and event2 == "captcha":
                        _human_solve_captcha(bs, settings)
                        restored2 = bs.selector_ready(selector)
                    if restored2:
                        bs.paste_and_enter(selector, doi)
                        pdf_url2, event2b = bs.wait_for_pdf_or_error(settings.pdf_detect_timeout_ms)
                        if pdf_url2:
                            ok(f"PDF detected (after recovery): {pdf_url2}")
                            path = download_pdf(pdf_url2, settings.download_dir, name_hint=doi)
                            if path:
                                successes += 1
                                saved_paths.append(path)
                                update_jsonl_record_inplace(
                                    input_path,
                                    doi=doi,
                                    update={
                                        "ok": True,
                                        "strategy": "INTERACTIVE_PASTE",
                                        "pdf_url": pdf_url2,
                                        "save_path": path
                                    }
                                )
                            else:
                                failures += 1
                        else:
                            failures += 1
                            warn("Still no PDF after auto-recovery.")
                    else:
                        failures += 1
                        warn("Auto-recovery failed; skipping DOI.")

                else:
                    failures += 1
                    warn("No PDF within time budget; moving on.")

            # Prep for next DOI (your previous NAV_ON_FAIL behaviour)
            try:
                if settings.nav_on_fail == "back":
                    resp = bs.page.go_back(wait_until="load")
                    if resp is None:
                        bs.goto(settings.target_site_url)
                elif settings.nav_on_fail == "reopen":
                    bs.goto(settings.target_site_url)
            except Exception as e:
                warn(f"Navigation after attempt raised: {e}; reopening start URL.")
                bs.goto(settings.target_site_url)

            if settings.between_doi_ms > 0:
                bs.page.wait_for_timeout(settings.between_doi_ms)

    ok(f"Done. PDFs saved: {successes}/{len(dois)}")
    if saved_paths:
        info("Saved files:")
        for p in saved_paths:
            info(f" - {p}")
    if failures:
        warn(f"DOIs without a detected/saved PDF: {failures}")

if __name__ == "__main__":
    main()
