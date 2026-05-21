"""Tests for the 全國新書資訊網 ISBN CSV loader (C-6).

OL HTTP calls mocked via respx; CSV written to tmp_path so tests are self-contained.
"""

import csv
import textwrap
from pathlib import Path

import httpx
import pytest

from app.models import CandidateLink, Edition, Work
from app.services.loader import _extract_author, load_isbn_csv
from sqlmodel import select


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _write_csv(path: Path, rows: list[dict]) -> str:
    fieldnames = [
        "申請書名", "作者", "ISBN", "作品語文(其他)", "是否為引進版權著作",
    ]
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    return str(path)


def _ol_search_resp(title="Norwegian Wood", author="Haruki Murakami", lang="en") -> httpx.Response:
    return httpx.Response(200, json={"numFound": 1, "docs": [{
        "key": "/works/OL1W",
        "title": title,
        "author_name": [author],
        "language": [lang],
        "first_publish_year": 2000,
        "isbn": [],
    }]})


# ---------------------------------------------------------------------------
# _extract_author unit tests
# ---------------------------------------------------------------------------

def test_extract_author_strips_saku():
    assert _extract_author("河野史代作") == "河野史代"


def test_extract_author_keeps_original_ignores_translator():
    assert _extract_author("河野史代作; 陳盈岑翻譯") == "河野史代"


def test_extract_author_strips_gensakku():
    assert _extract_author("新田次郎原作; 坂本真一作; 蔣雁茹翻譯") == "新田次郎"


def test_extract_author_no_suffix_fallback():
    assert _extract_author("Atul Gawande") == "Atul Gawande"


# ---------------------------------------------------------------------------
# load_isbn_csv integration tests
# ---------------------------------------------------------------------------

def test_only_translated_rows_loaded(session, tmp_path, respx_mock):
    respx_mock.get("https://openlibrary.org/search.json").mock(
        return_value=_ol_search_resp()
    )
    csv_file = _write_csv(tmp_path / "test.csv", [
        {"申請書名": "某翻譯書", "作者": "作者A作", "ISBN": "",
         "作品語文(其他)": "", "是否為引進版權著作": "是"},
        {"申請書名": "本地書", "作者": "本地作者", "ISBN": "",
         "作品語文(其他)": "", "是否為引進版權著作": "否"},
    ])

    counts = load_isbn_csv(session, csv_file, resolve=False)

    assert counts["loaded"] == 1
    editions = session.exec(select(Edition)).all()
    assert len(editions) == 1
    assert editions[0].title == "某翻譯書"


def test_author_cleaned_on_load(session, tmp_path, respx_mock):
    respx_mock.get("https://openlibrary.org/search.json").mock(
        return_value=_ol_search_resp()
    )
    csv_file = _write_csv(tmp_path / "test.csv", [
        {"申請書名": "某書", "作者": "村上春樹作; 林少華翻譯", "ISBN": "",
         "作品語文(其他)": "", "是否為引進版權著作": "是"},
    ])

    load_isbn_csv(session, csv_file, resolve=False)

    ed = session.exec(select(Edition)).first()
    assert ed.author == "村上春樹"


def test_source_language_mapped(session, tmp_path, respx_mock):
    respx_mock.get("https://openlibrary.org/search.json").mock(
        return_value=_ol_search_resp()
    )
    csv_file = _write_csv(tmp_path / "test.csv", [
        {"申請書名": "某書", "作者": "某人作", "ISBN": "",
         "作品語文(其他)": "日文", "是否為引進版權著作": "是"},
    ])

    load_isbn_csv(session, csv_file, resolve=False)

    ed = session.exec(select(Edition)).first()
    assert ed.source_language == "ja"


def test_duplicate_isbn_skipped(session, tmp_path, respx_mock):
    respx_mock.get("https://openlibrary.org/search.json").mock(
        return_value=_ol_search_resp()
    )
    csv_file = _write_csv(tmp_path / "test.csv", [
        {"申請書名": "某書", "作者": "某人作", "ISBN": "9999999999999",
         "作品語文(其他)": "", "是否為引進版權著作": "是"},
    ])

    load_isbn_csv(session, csv_file, resolve=False)
    counts = load_isbn_csv(session, csv_file, resolve=False)

    assert counts["skipped_dup"] == 1
    assert len(session.exec(select(Edition)).all()) == 1


def test_resolve_true_runs_pipeline(session, tmp_path, respx_mock):
    """With resolve=True, the resolver should fire and link to a Work when confident."""
    # Author exact match → high confidence → work created
    respx_mock.get("https://openlibrary.org/search.json").mock(
        return_value=_ol_search_resp(author="村上春樹", lang="ja")
    )
    csv_file = _write_csv(tmp_path / "test.csv", [
        {"申請書名": "挪威的森林", "作者": "村上春樹作; 林少華翻譯", "ISBN": "",
         "作品語文(其他)": "日文", "是否為引進版權著作": "是"},
    ])

    counts = load_isbn_csv(session, csv_file, resolve=True)

    ed = session.exec(select(Edition)).first()
    session.refresh(ed)
    assert ed.work_id is not None
    assert counts["resolved"] == 1


def test_resolve_false_skips_pipeline(session, tmp_path, respx_mock):
    csv_file = _write_csv(tmp_path / "test.csv", [
        {"申請書名": "某書", "作者": "某人作", "ISBN": "",
         "作品語文(其他)": "", "是否為引進版權著作": "是"},
    ])

    load_isbn_csv(session, csv_file, resolve=False)

    ed = session.exec(select(Edition)).first()
    assert ed.work_id is None
    assert len(session.exec(select(CandidateLink)).all()) == 0


def test_counts_returned(session, tmp_path, respx_mock):
    respx_mock.get("https://openlibrary.org/search.json").mock(
        return_value=httpx.Response(200, json={"numFound": 0, "docs": []})
    )
    csv_file = _write_csv(tmp_path / "test.csv", [
        {"申請書名": "某書", "作者": "某人作", "ISBN": "",
         "作品語文(其他)": "", "是否為引進版權著作": "是"},
        {"申請書名": "另一本", "作者": "另作者", "ISBN": "",
         "作品語文(其他)": "", "是否為引進版權著作": "否"},
    ])

    counts = load_isbn_csv(session, csv_file, resolve=True)

    assert counts["loaded"] == 1
    assert counts["no_match"] == 1
    assert counts["resolved"] == 0
