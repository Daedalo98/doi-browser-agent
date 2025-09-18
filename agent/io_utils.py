import os, json, tempfile, shutil
from typing import Iterator, Dict, Any, Iterable
from .logger import warn, info

def read_jsonl(path: str) -> Iterator[Dict[str, Any]]:
    if not os.path.exists(path):
        warn(f"Input not found: {path}")
        return
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line: continue
            try:
                yield json.loads(line)
            except Exception as e:
                warn(f"Bad JSONL line skipped: {e}")

def ensure_dir(path: str):
    os.makedirs(path, exist_ok=True)

def update_jsonl_record_inplace(path: str, doi: str, update: Dict[str, Any]) -> bool:
    """
    Safely rewrite JSONL: find record whose article.doi == doi and merge 'update' into it.
    Atomic replace to avoid corruption. Returns True if a record was updated.
    """
    if not os.path.exists(path):
        warn(f"Cannot update: file not found {path}")
        return False

    updated = False
    fd, tmp_path = tempfile.mkstemp(prefix="jsonl_", suffix=".tmp", dir=os.path.dirname(path) or ".")
    os.close(fd)
    try:
        with open(tmp_path, "w", encoding="utf-8") as out:
            for rec in read_jsonl(path):
                art = (rec.get("article") or {})
                rec_doi = art.get("doi")
                if rec_doi and rec_doi.strip().lower() == (doi or "").strip().lower() and not updated:
                    # merge shallowly
                    rec.update(update)
                    updated = True
                out.write(json.dumps(rec, ensure_ascii=False) + "\n")
        shutil.move(tmp_path, path)
        if updated:
            info(f"Input updated for DOI {doi}")
        else:
            warn(f"DOI {doi} not found in input; nothing updated.")
        return updated
    except Exception as e:
        warn(f"Failed to update input for DOI {doi}: {e}")
        try:
            os.remove(tmp_path)
        except Exception:
            pass
        return False
