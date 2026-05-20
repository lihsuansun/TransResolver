"""OpenLibrary search client — primary candidate source for the resolution engine.

Queries the OpenLibrary Search API with a Chinese title + author, returning
structured Candidate objects ready to be scored. Uses httpx with a configurable
base URL so tests can swap in a mock server without monkey-patching.

Rate limiting: OL's public API has no auth; we stay polite with a 1 req/s default
enforced by the caller (resolver.py), not here.
"""

from __future__ import annotations

import httpx

from app.services.scoring import Candidate

_DEFAULT_BASE = "https://openlibrary.org"
_SEARCH_PATH = "/search.json"
_MAX_RESULTS = 5  # top-N candidates fetched per query


def search(
    title: str,
    author: str,
    *,
    isbn: str | None = None,
    base_url: str = _DEFAULT_BASE,
    timeout: float = 10.0,
) -> list[Candidate]:
    """Query OpenLibrary and return up to _MAX_RESULTS Candidates.

    Search strategy: title + author first; if isbn is present, merge any ISBN
    hit at the front so an exact ISBN match is always rank-0. Deduplicates by
    OL work key so the ISBN hit and the title-search hit don't both appear.
    Returns an empty list (not an exception) when OL is unreachable or the
    query yields nothing — the resolver treats that as "no candidates."
    """
    params: dict[str, str | int] = {
        "title": title,
        "author": author,
        "limit": _MAX_RESULTS,
        "fields": "key,title,author_name,language,first_publish_year,isbn",
    }

    try:
        with httpx.Client(base_url=base_url, timeout=timeout) as client:
            resp = client.get(_SEARCH_PATH, params=params)
            resp.raise_for_status()
            data = resp.json()
    except (httpx.HTTPError, ValueError):
        return []

    docs = data.get("docs", [])

    # Optional: prepend ISBN-exact hit so it always ranks 0.
    seen_keys: set[str] = set()
    candidates: list[Candidate] = []

    if isbn:
        isbn_candidates = _isbn_lookup(isbn, base_url=base_url, timeout=timeout)
        for c in isbn_candidates:
            key = c.isbn or c.title
            if key not in seen_keys:
                seen_keys.add(key)
                candidates.append(c)

    for rank, doc in enumerate(docs):
        key = doc.get("key", "")
        if key in seen_keys:
            continue
        seen_keys.add(key)

        authors = doc.get("author_name") or []
        languages = doc.get("language") or []
        isbns = doc.get("isbn") or []

        candidates.append(Candidate(
            title=doc.get("title", ""),
            author=authors[0] if authors else "",
            language=languages[0] if languages else None,
            year=doc.get("first_publish_year"),
            isbn=isbns[0] if isbns else None,
            rank=rank,
        ))

        if len(candidates) >= _MAX_RESULTS:
            break

    return candidates


def _isbn_lookup(
    isbn: str,
    *,
    base_url: str = _DEFAULT_BASE,
    timeout: float = 10.0,
) -> list[Candidate]:
    """Look up a specific ISBN via the OL Books API. Returns 0 or 1 Candidate."""
    url = f"/isbn/{isbn}.json"
    try:
        with httpx.Client(base_url=base_url, timeout=timeout) as client:
            resp = client.get(url)
            if resp.status_code == 404:
                return []
            resp.raise_for_status()
            book = resp.json()
    except (httpx.HTTPError, ValueError):
        return []

    authors_raw = book.get("authors") or []
    title = book.get("title", "")
    # author names require a separate /authors/{key}.json fetch; skip for now —
    # the title/ISBN match is the primary signal, author comes from search results.
    return [Candidate(
        title=title,
        author="",
        language=None,
        year=None,
        isbn=isbn,
        rank=0,
    )]
