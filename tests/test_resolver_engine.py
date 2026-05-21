"""Tests for the real resolver pipeline (C-5).

All OpenLibrary HTTP calls are mocked via respx so tests run offline.
"""

import json

import httpx
import pytest

from app.models import CandidateLink, Edition, Work
from app.services.resolver import _CONFIDENCE_THRESHOLD, resolve_edition


# ---------------------------------------------------------------------------
# Shared mock helpers
# ---------------------------------------------------------------------------

def _search_resp(docs: list[dict]) -> httpx.Response:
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

def test_high_confidence_links_edition_to_work(session, respx_mock):
    """When the best candidate clears the threshold, Edition.work_id is set."""
    ed = Edition(language="zh-TW", title="挪威的森林", author="村上春樹")
    session.add(ed)
    session.flush()

    # Author matches exactly → high author_similarity → clears 0.5 threshold
    respx_mock.get("https://openlibrary.org/search.json").mock(
        return_value=_search_resp([_ol_doc(authors=["村上春樹"], languages=["ja"])])
    )

    result = resolve_edition(session, ed, ol_base_url="https://openlibrary.org")

    assert result is not None
    assert result.is_best is True
    assert result.confidence >= _CONFIDENCE_THRESHOLD
    session.refresh(ed)
    assert ed.work_id is not None


def test_high_confidence_creates_work(session, respx_mock):
    respx_mock.get("https://openlibrary.org/search.json").mock(
        return_value=_search_resp([_ol_doc(authors=["村上春樹"], languages=["ja"])])
    )
    ed = Edition(language="zh-TW", title="挪威的森林", author="村上春樹")
    session.add(ed)
    session.flush()

    resolve_edition(session, ed, ol_base_url="https://openlibrary.org")

    session.refresh(ed)
    work = session.get(Work, ed.work_id)
    assert work is not None
    assert work.original_title == "Norwegian Wood"
    assert work.original_language == "ja"


def test_low_confidence_leaves_edition_unlinked(session, respx_mock):
    """Cross-script mismatch → low score → Edition.work_id stays None."""
    respx_mock.get("https://openlibrary.org/search.json").mock(
        return_value=_search_resp([_ol_doc(authors=["Atul Gawande"], languages=["en"])])
    )
    ed = Edition(language="zh-TW", title="檢查表", author="葛文德")
    session.add(ed)
    session.flush()

    result = resolve_edition(session, ed, ol_base_url="https://openlibrary.org")

    assert result is None
    session.refresh(ed)
    assert ed.work_id is None


def test_no_candidates_returns_none(session, respx_mock):
    respx_mock.get("https://openlibrary.org/search.json").mock(
        return_value=_search_resp([])
    )
    ed = Edition(language="zh-TW", title="某書", author="某人")
    session.add(ed)
    session.flush()

    result = resolve_edition(session, ed, ol_base_url="https://openlibrary.org")
    assert result is None
    session.refresh(ed)
    assert ed.work_id is None


def test_candidate_links_stored_in_db(session, respx_mock):
    """All top-N candidates should be persisted, not just the best."""
    docs = [
        _ol_doc(key=f"/works/OL{i}W", title=f"Book {i}", authors=["村上春樹"])
        for i in range(3)
    ]
    respx_mock.get("https://openlibrary.org/search.json").mock(
        return_value=_search_resp(docs)
    )
    ed = Edition(language="zh-TW", title="挪威的森林", author="村上春樹")
    session.add(ed)
    session.flush()

    resolve_edition(session, ed, ol_base_url="https://openlibrary.org")

    from sqlmodel import select as sel
    links = session.exec(sel(CandidateLink).where(CandidateLink.edition_id == ed.id)).all()
    assert len(links) == 3


def test_evidence_json_is_valid(session, respx_mock):
    respx_mock.get("https://openlibrary.org/search.json").mock(
        return_value=_search_resp([_ol_doc(authors=["村上春樹"], languages=["ja"])])
    )
    ed = Edition(language="zh-TW", title="挪威的森林", author="村上春樹")
    session.add(ed)
    session.flush()

    result = resolve_edition(session, ed, ol_base_url="https://openlibrary.org")

    assert result is not None
    ev = json.loads(result.evidence_json)
    assert "author_similarity" in ev


def test_rerun_replaces_old_candidates(session, respx_mock):
    """Running resolve_edition twice should replace, not accumulate, CandidateLinks."""
    respx_mock.get("https://openlibrary.org/search.json").mock(
        return_value=_search_resp([_ol_doc(authors=["村上春樹"])])
    )
    ed = Edition(language="zh-TW", title="挪威的森林", author="村上春樹")
    session.add(ed)
    session.flush()

    resolve_edition(session, ed, ol_base_url="https://openlibrary.org")
    resolve_edition(session, ed, ol_base_url="https://openlibrary.org")

    from sqlmodel import select as sel
    links = session.exec(sel(CandidateLink).where(CandidateLink.edition_id == ed.id)).all()
    assert len(links) == 1


def test_dedup_work_not_created_twice(session, respx_mock):
    """Two editions resolving to the same original should share one Work."""
    respx_mock.get("https://openlibrary.org/search.json").mock(
        return_value=_search_resp([_ol_doc(authors=["村上春樹"], languages=["ja"])])
    )
    ed1 = Edition(language="zh-TW", title="挪威的森林 (第一版)", author="村上春樹")
    ed2 = Edition(language="zh-TW", title="挪威的森林 (第二版)", author="村上春樹")
    session.add_all([ed1, ed2])
    session.flush()

    resolve_edition(session, ed1, ol_base_url="https://openlibrary.org")
    resolve_edition(session, ed2, ol_base_url="https://openlibrary.org")

    session.refresh(ed1)
    session.refresh(ed2)
    assert ed1.work_id == ed2.work_id
