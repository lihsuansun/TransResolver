"""博客來 (books.com.tw) per-query fallback for the /resolve pipeline.

Only called when OpenLibrary returns no candidates. Looks up a Chinese title
on 博客來, follows the first product link, and extracts 原文書名 / 原文作者 /
原文 ISBN from the product detail page.

NOT used in the batch resolver — per-query only.
"""

from urllib.parse import quote

import httpx
from bs4 import BeautifulSoup

from app.services.scoring import Candidate

_SEARCH_BASE = "https://search.books.com.tw"
_PRODUCT_BASE = "https://www.books.com.tw"
_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "zh-TW,zh;q=0.9,en;q=0.8",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}
_TIMEOUT = 10.0


def search(
    title: str,
    *,
    search_base: str = _SEARCH_BASE,
    product_base: str = _PRODUCT_BASE,
) -> Candidate | None:
    """Return the original work for a Chinese title, or None if not found."""
    try:
        product_url = _find_product_url(title, search_base, product_base)
        if not product_url:
            return None
        return _extract_candidate(product_url)
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Internals
# ---------------------------------------------------------------------------

def _find_product_url(title: str, search_base: str, product_base: str) -> str | None:
    url = f"{search_base}/search/query/key/{quote(title)}/cat/BOM"
    r = httpx.get(url, headers=_HEADERS, timeout=_TIMEOUT, follow_redirects=True)
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")

    # First <a> whose href contains /products/ is the top book result
    link = soup.select_one("a[href*='/products/']")
    if not link:
        return None
    href: str = link["href"]
    if href.startswith("/"):
        href = f"{product_base}{href}"
    return href


def _extract_candidate(url: str) -> Candidate | None:
    r = httpx.get(url, headers=_HEADERS, timeout=_TIMEOUT, follow_redirects=True)
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")

    details = _parse_details(soup)

    original_title = details.get("原文書名")
    if not original_title:
        return None

    return Candidate(
        title=original_title,
        author=details.get("作者") or "",
        language=None,
        isbn=details.get("ISBN") or None,
        rank=0,
    )


def _parse_details(soup: BeautifulSoup) -> dict[str, str]:
    """Extract key:value pairs from the product detail section.

    博客來 product pages render details as a list of items where each item
    contains a <b> label followed by the value text, e.g.:
        <li><b>原文書名：</b>Where the Crawdads Sing</li>

    Try a few selector patterns for resilience across page layout versions.
    """
    details: dict[str, str] = {}

    # Pattern 1: <li> with <b> label
    for li in soup.select("ul.details li, div.bookData li"):
        b = li.find("b")
        if not b:
            continue
        key = b.get_text(strip=True).rstrip("：: ")
        value = li.get_text(strip=True).removeprefix(b.get_text(strip=True)).strip().lstrip("：: ")
        if key and value:
            details[key] = value

    # Pattern 2: plain text with ：separator (fallback for different layouts)
    if not details:
        for tag in soup.select("p, li"):
            text = tag.get_text(strip=True)
            if "：" in text:
                key, _, value = text.partition("：")
                if key.strip() and value.strip():
                    details.setdefault(key.strip(), value.strip())

    return details
