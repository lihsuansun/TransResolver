"""Google Books API fallback for the /resolve pipeline.

Per-query only — not used in the batch resolver.
No API key required for basic queries (up to ~1000/day per IP).
"""

import httpx

from app.services.scoring import Candidate

_BASE = "https://www.googleapis.com"
_TIMEOUT = 10.0


def search(
    title: str,
    author: str = "",
    *,
    base_url: str = _BASE,
) -> list[Candidate]:
    """Search Google Books by Chinese title; return up to 5 Candidates."""
    q = title
    if author:
        q += f" inauthor:{author}"

    try:
        r = httpx.get(
            f"{base_url}/books/v1/volumes",
            params={"q": q, "maxResults": 5, "projection": "lite"},
            timeout=_TIMEOUT,
        )
        r.raise_for_status()
        items = r.json().get("items") or []
    except Exception:
        return []

    candidates: list[Candidate] = []
    for i, item in enumerate(items):
        info = item.get("volumeInfo", {})
        isbn = next(
            (x["identifier"] for x in info.get("industryIdentifiers", [])
             if x.get("type") == "ISBN_13"),
            None,
        )
        pub = info.get("publishedDate", "")
        year = int(pub[:4]) if pub[:4].isdigit() else None

        candidates.append(Candidate(
            title=info.get("title", ""),
            author=", ".join(info.get("authors") or []),
            language=info.get("language"),
            year=year,
            isbn=isbn,
            rank=i,
        ))

    return candidates
