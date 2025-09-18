from dataclasses import dataclass, field, asdict
from typing import Optional, List, Dict, Any

@dataclass
class Article:
    title: Optional[str] = None
    authors: Optional[List[str]] = None
    year: Optional[int] = None
    doi: Optional[str] = None
    arxiv_id: Optional[str] = None
    url: Optional[str] = None
    extra: Dict[str, Any] = field(default_factory=dict)

@dataclass
class FoundRecord:
    ok: bool
    strategy: Optional[str] = None
    pdf_url: Optional[str] = None
    reason: Optional[str] = None
    save_path: Optional[str] = None
    article: Optional[Article] = None

def article_from_dict(d: Dict[str, Any]) -> Article:
    return Article(
        title=d.get("title"),
        authors=d.get("authors"),
        year=d.get("year"),
        doi=d.get("doi"),
        arxiv_id=d.get("arxiv_id"),
        url=d.get("url"),
        extra=d.get("extra") or {}
    )
