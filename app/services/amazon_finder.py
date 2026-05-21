"""Google Custom Search → Amazon URL → OL cross-validate.

Per-query only. Requires settings.GOOGLE_SEARCH_API_KEY and GOOGLE_SEARCH_CX.
Returns None (silently) when keys are not configured.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import httpx

from app.core.config import settings

_GOOGLE_SEARCH_URL = "https://www.googleapis.com/customsearch/v1"
_OL_SEARCH_URL = "https://openlibrary.org/search.json"
_TIMEOUT = 10.0
_TITLE_MATCH_THRESHOLD = 0.55


@dataclass
class AmazonResult:
    original_title: str
    amazon_url: str
    isbn: str | None
    cover_url: str | None


def find(title: str) -> AmazonResult | None:
    """Full pipeline: Google → Amazon → OL verify → return enriched result."""
    if not settings.GOOGLE_SEARCH_API_KEY or not settings.GOOGLE_SEARCH_CX:
        return None
    try:
        entry = _google_search(title)
        if not entry:
            return None
        cover = _ol_verify(entry)
        return AmazonResult(
            original_title=entry["title"],
            amazon_url=entry["url"],
            isbn=entry["isbn"],
            cover_url=cover,
        )
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Step 1: Google search → first Amazon hit
# ---------------------------------------------------------------------------

def _google_search(title: str) -> dict | None:
    query = f"{title} 原文書 amazon.com book isbn"
    r = httpx.get(
        _GOOGLE_SEARCH_URL,
        params={
            "key": settings.GOOGLE_SEARCH_API_KEY,
            "cx": settings.GOOGLE_SEARCH_CX,
            "q": query,
            "num": 5,
        },
        timeout=_TIMEOUT,
    )
    r.raise_for_status()

    for item in r.json().get("items", []):
        link: str = item.get("link", "")
        if "amazon.com" not in link:
            continue

        snippet = item.get("snippet", "") + " " + item.get("title", "")
        isbn = _extract_isbn(snippet)
        raw_title = item.get("title", "")
        clean_title = _clean_amazon_title(raw_title)

        return {"title": clean_title, "url": link, "isbn": isbn}

    return None


# ---------------------------------------------------------------------------
# Step 2: OL lookup by ISBN → fuzzy title match → cover URL
# ---------------------------------------------------------------------------

def _ol_verify(entry: dict) -> str | None:
    """Return OL cover URL when OL confirms the Amazon title via ISBN lookup."""
    isbn = entry.get("isbn")
    if not isbn:
        return None

    try:
        r = httpx.get(
            _OL_SEARCH_URL,
            params={"q": f"isbn:{isbn}", "limit": 1, "fields": "title,isbn"},
            timeout=_TIMEOUT,
        )
        r.raise_for_status()
        docs = r.json().get("docs", [])
    except Exception:
        return None

    if not docs:
        return None

    ol_title = docs[0].get("title", "")
    if _titles_match(ol_title, entry["title"]):
        return f"https://covers.openlibrary.org/b/isbn/{isbn}-M.jpg"

    return None


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _extract_isbn(text: str) -> str | None:
    """Prefer ISBN-13, fall back to ISBN-10."""
    m = re.search(r"\b97[89]\d{10}\b", text)
    if m:
        return m.group()
    m = re.search(r"\b\d{9}[\dX]\b", text)
    return m.group() if m else None


def _clean_amazon_title(raw: str) -> str:
    """Strip Amazon noise: '... : A Novel', '...  Hardcover', author suffix."""
    cleaned = re.split(r"\s*[-–|]\s*", raw)[0]
    for suffix in (" Hardcover", " Paperback", " Kindle", " Audio"):
        cleaned = cleaned.removesuffix(suffix)
    return cleaned.strip()


def _titles_match(a: str, b: str) -> bool:
    import difflib
    ratio = difflib.SequenceMatcher(
        None, a.lower().strip(), b.lower().strip()
    ).ratio()
    return ratio >= _TITLE_MATCH_THRESHOLD
