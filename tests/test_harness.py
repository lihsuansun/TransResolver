"""Tests for the accuracy harness (C-7). All OL calls mocked."""

import csv
from pathlib import Path

import httpx
import pytest

from app.services.harness import HarnessResult, _titles_match, run_harness

CSV_HEADER = ["中文書名", "中文作者", "中文ISBN", "原文書名", "原文作者", "原文ISBN", "原文語言"]


def _write_test_csv(path: Path, rows: list[dict]) -> str:
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CSV_HEADER, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    return str(path)


def _ol_resp(title: str, author: str, lang: str = "en") -> httpx.Response:
    return httpx.Response(200, json={"numFound": 1, "docs": [{
        "key": "/works/OL1W",
        "title": title,
        "author_name": [author],
        "language": [lang],
        "first_publish_year": 2000,
        "isbn": [],
    }]})


# ---------------------------------------------------------------------------
# _titles_match unit tests
# ---------------------------------------------------------------------------

def test_exact_titles_match():
    assert _titles_match("Where the Crawdads Sing", "Where the Crawdads Sing")


def test_casing_difference_matches():
    assert _titles_match("norwegian wood", "Norwegian Wood")


def test_subtitle_variation_matches():
    assert _titles_match(
        "The Checklist Manifesto: How to Get Things Right",
        "The Checklist Manifesto",
    )


def test_completely_different_titles_no_match():
    assert not _titles_match("Norwegian Wood", "The Checklist Manifesto")


# ---------------------------------------------------------------------------
# run_harness integration tests
# ---------------------------------------------------------------------------

def test_correct_match_counted(tmp_path, respx_mock):
    respx_mock.get("https://openlibrary.org/search.json").mock(
        return_value=_ol_resp("Where the Crawdads Sing", "Delia Owens", "en")
    )
    csv_file = _write_test_csv(tmp_path / "ts.csv", [{
        "中文書名": "沼澤女孩", "中文作者": "迪莉婭·歐文斯", "中文ISBN": "",
        "原文書名": "Where the Crawdads Sing", "原文作者": "Delia Owens",
        "原文ISBN": "", "原文語言": "en",
    }])

    # Author "迪莉婭·歐文斯" vs "Delia Owens" — cross-script, low similarity.
    # Language match (en==en) → 0.4. Author sim ≈ 0 → 0. Rank 0 → 0.1. Total ≈ 0.5.
    # Borderline — set a lower threshold for this test to guarantee it resolves.
    result = run_harness(csv_file, ol_base_url="https://openlibrary.org",
                         confidence_threshold=0.4)

    assert result.total == 1
    assert result.resolved == 1
    assert result.correct == 1
    assert result.wrong == 0
    assert result.no_match == 0


def test_wrong_title_counted(tmp_path, respx_mock):
    respx_mock.get("https://openlibrary.org/search.json").mock(
        return_value=_ol_resp("Some Completely Different Book", "Wrong Author", "en")
    )
    csv_file = _write_test_csv(tmp_path / "ts.csv", [{
        "中文書名": "沼澤女孩", "中文作者": "迪莉婭·歐文斯", "中文ISBN": "",
        "原文書名": "Where the Crawdads Sing", "原文作者": "Delia Owens",
        "原文ISBN": "", "原文語言": "en",
    }])

    result = run_harness(csv_file, ol_base_url="https://openlibrary.org",
                         confidence_threshold=0.3)

    assert result.resolved == 1
    assert result.wrong == 1
    assert result.correct == 0


def test_no_match_when_no_candidates(tmp_path, respx_mock):
    respx_mock.get("https://openlibrary.org/search.json").mock(
        return_value=httpx.Response(200, json={"numFound": 0, "docs": []})
    )
    csv_file = _write_test_csv(tmp_path / "ts.csv", [{
        "中文書名": "沼澤女孩", "中文作者": "某作者", "中文ISBN": "",
        "原文書名": "Where the Crawdads Sing", "原文作者": "Delia Owens",
        "原文ISBN": "", "原文語言": "en",
    }])

    result = run_harness(csv_file, ol_base_url="https://openlibrary.org")

    assert result.no_match == 1
    assert result.resolved == 0


def test_precision_coverage_accuracy_computed(tmp_path, respx_mock):
    # 2 rows: one correct (author match + lang match), one no_match (empty OL)
    respx_mock.get("https://openlibrary.org/search.json").mock(
        side_effect=[
            _ol_resp("Norwegian Wood", "村上春樹", "ja"),
            httpx.Response(200, json={"numFound": 0, "docs": []}),
        ]
    )
    csv_file = _write_test_csv(tmp_path / "ts.csv", [
        {"中文書名": "挪威的森林", "中文作者": "村上春樹", "中文ISBN": "",
         "原文書名": "Norwegian Wood", "原文作者": "村上春樹", "原文ISBN": "", "原文語言": "ja"},
        {"中文書名": "某書", "中文作者": "某人", "中文ISBN": "",
         "原文書名": "Some Book", "原文作者": "Someone", "原文ISBN": "", "原文語言": "en"},
    ])

    result = run_harness(csv_file, ol_base_url="https://openlibrary.org",
                         confidence_threshold=0.4)

    assert result.total == 2
    assert result.resolved == 1
    assert result.correct == 1
    assert result.no_match == 1
    assert result.precision == 1.0
    assert result.coverage == pytest.approx(0.5)
    assert result.accuracy == pytest.approx(0.5)


def test_summary_string_format(tmp_path, respx_mock):
    respx_mock.get("https://openlibrary.org/search.json").mock(
        return_value=httpx.Response(200, json={"numFound": 0, "docs": []})
    )
    csv_file = _write_test_csv(tmp_path / "ts.csv", [{
        "中文書名": "某書", "中文作者": "某人", "中文ISBN": "",
        "原文書名": "Some Book", "原文作者": "Someone", "原文ISBN": "", "原文語言": "en",
    }])

    result = run_harness(csv_file, ol_base_url="https://openlibrary.org")
    summary = result.summary()

    assert "total=1" in summary
    assert "precision=" in summary
    assert "coverage=" in summary


def test_row_results_populated(tmp_path, respx_mock):
    respx_mock.get("https://openlibrary.org/search.json").mock(
        return_value=_ol_resp("Norwegian Wood", "村上春樹", "ja")
    )
    csv_file = _write_test_csv(tmp_path / "ts.csv", [{
        "中文書名": "挪威的森林", "中文作者": "村上春樹", "中文ISBN": "",
        "原文書名": "Norwegian Wood", "原文作者": "村上春樹", "原文ISBN": "", "原文語言": "ja",
    }])

    result = run_harness(csv_file, ol_base_url="https://openlibrary.org",
                         confidence_threshold=0.4)

    assert len(result.rows) == 1
    row = result.rows[0]
    assert row.zh_title == "挪威的森林"
    assert row.best_title == "Norwegian Wood"
    assert row.best_confidence is not None
