"""Tests for the OpenLibrary search client. All HTTP calls are mocked."""

import json

import pytest
import httpx

from app.services.openlibrary import search
from app.services.scoring import Candidate


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _mock_search_response(docs: list[dict]) -> httpx.Response:
    return httpx.Response(200, json={"numFound": len(docs), "docs": docs})


def _ol_doc(
    key="/works/OL1W",
    title="Norwegian Wood",
    authors=None,
    languages=None,
    year=1987,
    isbns=None,
) -> dict:
    return {
        "key": key,
        "title": title,
        "author_name": authors or ["Haruki Murakami"],
        "language": languages or ["jpn"],
        "first_publish_year": year,
        "isbn": isbns or ["9780375704024"],
    }


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

def test_search_returns_candidates(respx_mock):
    respx_mock.get("https://openlibrary.org/search.json").mock(
        return_value=_mock_search_response([_ol_doc()])
    )

    results = search("挪威的森林", "村上春樹")
    assert len(results) == 1
    c = results[0]
    assert isinstance(c, Candidate)
    assert c.title == "Norwegian Wood"
    assert c.author == "Haruki Murakami"
    assert c.language == "jpn"
    assert c.year == 1987
    assert c.rank == 0


def test_search_returns_up_to_five(respx_mock):
    docs = [_ol_doc(key=f"/works/OL{i}W", title=f"Book {i}") for i in range(8)]
    respx_mock.get("https://openlibrary.org/search.json").mock(
        return_value=_mock_search_response(docs)
    )

    results = search("某書", "某作者")
    assert len(results) <= 5


def test_search_empty_docs_returns_empty_list(respx_mock):
    respx_mock.get("https://openlibrary.org/search.json").mock(
        return_value=_mock_search_response([])
    )

    results = search("不存在的書", "無名作者")
    assert results == []


def test_search_network_error_returns_empty_list(respx_mock):
    respx_mock.get("https://openlibrary.org/search.json").mock(
        side_effect=httpx.ConnectError("connection refused")
    )

    results = search("某書", "某作者")
    assert results == []


def test_search_missing_fields_handled_gracefully(respx_mock):
    # doc with no author, no language, no year, no isbn
    doc = {"key": "/works/OL99W", "title": "Sparse Book"}
    respx_mock.get("https://openlibrary.org/search.json").mock(
        return_value=_mock_search_response([doc])
    )

    results = search("某書", "某作者")
    assert len(results) == 1
    c = results[0]
    assert c.author == ""
    assert c.language is None
    assert c.year is None
    assert c.isbn is None


def test_search_isbn_hit_prepended(respx_mock):
    """ISBN lookup should rank ahead of title-search results."""
    respx_mock.get("https://openlibrary.org/search.json").mock(
        return_value=_mock_search_response([_ol_doc(key="/works/OL1W", title="From Search")])
    )
    respx_mock.get("https://openlibrary.org/isbn/9780375704024.json").mock(
        return_value=httpx.Response(200, json={"title": "Norwegian Wood (ISBN hit)", "authors": []})
    )

    results = search("挪威的森林", "村上春樹", isbn="9780375704024")
    assert results[0].title == "Norwegian Wood (ISBN hit)"
    assert results[0].rank == 0


def test_search_uses_custom_base_url(respx_mock):
    respx_mock.get("https://mock.ol.test/search.json").mock(
        return_value=_mock_search_response([_ol_doc()])
    )

    results = search("某書", "某作者", base_url="https://mock.ol.test")
    assert len(results) == 1
