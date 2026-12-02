"""Explainable scoring for cross-lingual resolution.

Given a 中文 book (Query) and a candidate original (Candidate), blend a few
signals into a 0..1 confidence plus an evidence breakdown. Cross-lingual matching
has weak free signals (a 中文 author rarely string-matches the romanized original
author), so this stays honest: when nothing fires, confidence is low rather than
fabricated. Weights are tunable against the official book list.
"""

import difflib
from dataclasses import dataclass

# Signal weights (sum of max contributions = 1.0). Tune against data/books.csv.
W_LANGUAGE = 0.4
W_AUTHOR = 0.5
W_RANK = 0.1


@dataclass
class Query:
    """The 中文 book we are trying to resolve to an original."""

    title: str
    author: str
    isbn: str | None = None
    source_language: str | None = None  # hint from 作品語文(其他)


@dataclass
class Candidate:
    """A candidate original returned by an external source (OpenLibrary / Google Books)."""

    title: str
    author: str
    language: str | None = None
    year: int | None = None
    isbn: str | None = None
    rank: int | None = None  # search-result position; 0 = top hit


def _normalize(s: str) -> str:
    return " ".join(s.lower().split())


def _author_similarity(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    return difflib.SequenceMatcher(None, _normalize(a), _normalize(b)).ratio()


def score(query: Query, candidate: Candidate) -> tuple[float, dict]:
    """Return (confidence in 0..1, evidence dict of which signals fired)."""
    confidence = 0.0
    evidence: dict = {}

    if query.source_language and candidate.language:
        matched = query.source_language == candidate.language
        evidence["language_match"] = matched
        if matched:
            confidence += W_LANGUAGE

    sim = _author_similarity(query.author, candidate.author)
    evidence["author_similarity"] = round(sim, 2)
    confidence += W_AUTHOR * sim

    if candidate.rank is not None:
        rank_bonus = W_RANK * max(0.0, 1 - candidate.rank / 10)
        evidence["search_rank"] = candidate.rank
        confidence += rank_bonus

    return min(1.0, confidence), evidence
