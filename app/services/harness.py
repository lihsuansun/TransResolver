"""Accuracy harness: run the resolver against the official book list and report metrics.

Metrics:
  precision  = correct / resolved     (when we guess, how often we're right)
  coverage   = resolved / total       (how often we produce any answer)
  accuracy   = correct / total        (overall correct rate)

A result is "correct" when the best candidate's title matches the ground-truth
original title with SequenceMatcher similarity ≥ TITLE_MATCH_THRESHOLD (0.7).
This tolerates minor OL title variations (subtitle differences, casing) while
still catching wrong-book matches.
"""

from __future__ import annotations

import csv
import difflib
from dataclasses import dataclass, field
from pathlib import Path

from sqlmodel import Session

from app.models import Edition
from app.services import openlibrary
from app.services.scoring import Candidate, Query, score

TITLE_MATCH_THRESHOLD = 0.7
_CONFIDENCE_THRESHOLD = 0.5
_TOP_N = 5


@dataclass
class RowResult:
    zh_title: str
    zh_author: str
    expected_title: str
    expected_language: str
    best_title: str | None        # None = no_match
    best_confidence: float | None
    matched: bool                  # True = correct guess


@dataclass
class HarnessResult:
    total: int = 0
    resolved: int = 0   # best candidate ≥ confidence threshold
    correct: int = 0    # resolved AND title matches ground truth
    wrong: int = 0      # resolved BUT wrong title
    no_match: int = 0   # below threshold / no candidates
    rows: list[RowResult] = field(default_factory=list)

    @property
    def precision(self) -> float | None:
        return self.correct / self.resolved if self.resolved else None

    @property
    def coverage(self) -> float | None:
        return self.resolved / self.total if self.total else None

    @property
    def accuracy(self) -> float | None:
        return self.correct / self.total if self.total else None

    def summary(self) -> str:
        p = f"{self.precision:.0%}" if self.precision is not None else "n/a"
        c = f"{self.coverage:.0%}" if self.coverage is not None else "n/a"
        a = f"{self.accuracy:.0%}" if self.accuracy is not None else "n/a"
        return (
            f"total={self.total}  resolved={self.resolved}  correct={self.correct}  "
            f"wrong={self.wrong}  no_match={self.no_match}\n"
            f"precision={p}  coverage={c}  accuracy={a}"
        )


def _normalize_title(t: str) -> str:
    return " ".join(t.lower().split())


def _titles_match(a: str, b: str, threshold: float = TITLE_MATCH_THRESHOLD) -> bool:
    na, nb = _normalize_title(a), _normalize_title(b)
    # OL often appends subtitles; treat shorter-is-prefix-of-longer as a match.
    shorter, longer = (na, nb) if len(na) <= len(nb) else (nb, na)
    if shorter and longer.startswith(shorter):
        return True
    return difflib.SequenceMatcher(None, na, nb).ratio() >= threshold


def run_harness(
    csv_path: str,
    *,
    ol_base_url: str = "https://openlibrary.org",
    confidence_threshold: float = _CONFIDENCE_THRESHOLD,
    title_match_threshold: float = TITLE_MATCH_THRESHOLD,
) -> HarnessResult:
    """Evaluate resolver accuracy against the official book CSV (data/books.csv).

    Does NOT write to the database — runs OL + scoring in-memory so it can be
    called without a live session. Each row in the CSV is evaluated independently.

    CSV format (same as load_books):
        中文書名,中文作者,中文ISBN,原文書名,原文作者,原文ISBN,原文語言
    """
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(csv_path)

    result = HarnessResult()

    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            result.total += 1
            zh_title = row["中文書名"].strip()
            zh_author = row["中文作者"].strip()
            zh_isbn = row["中文ISBN"].strip() or None
            expected_title = row["原文書名"].strip()
            expected_lang = row["原文語言"].strip() or None

            query = Query(
                title=zh_title,
                author=zh_author,
                isbn=zh_isbn,
                source_language=expected_lang,
            )

            candidates: list[Candidate] = openlibrary.search(
                zh_title,
                zh_author,
                isbn=zh_isbn,
                base_url=ol_base_url,
            )

            best_cand: Candidate | None = None
            best_conf: float = 0.0

            if candidates:
                scored = sorted(
                    ((score(query, c)[0], c) for c in candidates[:_TOP_N]),
                    key=lambda t: t[0],
                    reverse=True,
                )
                best_conf, best_cand = scored[0]

            if best_cand and best_conf >= confidence_threshold:
                matched = _titles_match(
                    best_cand.title, expected_title, title_match_threshold
                )
                result.resolved += 1
                if matched:
                    result.correct += 1
                else:
                    result.wrong += 1
                result.rows.append(RowResult(
                    zh_title=zh_title,
                    zh_author=zh_author,
                    expected_title=expected_title,
                    expected_language=expected_lang or "",
                    best_title=best_cand.title,
                    best_confidence=best_conf,
                    matched=matched,
                ))
            else:
                result.no_match += 1
                result.rows.append(RowResult(
                    zh_title=zh_title,
                    zh_author=zh_author,
                    expected_title=expected_title,
                    expected_language=expected_lang or "",
                    best_title=None,
                    best_confidence=best_conf if best_cand else None,
                    matched=False,
                ))

    return result
