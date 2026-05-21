"""Resolution pipeline: Edition → CandidateLink rows → optional Work link.

Two entry points:
- resolve_edition(session, edition)  — full pipeline for one Edition object
- resolve(session, title)            — legacy LIKE lookup (used by /resolve API)

The pipeline:
  Edition → OpenLibrary search → score each candidate → store top-N CandidateLinks
  → if best ≥ threshold: get-or-create Work, link Edition.work_id
  → return best CandidateLink (or None when no candidates / all below threshold)
"""

from __future__ import annotations

import json

from sqlmodel import Session, select

from app.models import CandidateLink, Edition, Work
from app.services import openlibrary
from app.services.scoring import Candidate, Query, score

_TOP_N = 5
_CONFIDENCE_THRESHOLD = 0.5
_OL_BASE = "https://openlibrary.org"


# ---------------------------------------------------------------------------
# Public: full pipeline
# ---------------------------------------------------------------------------

def resolve_edition(
    session: Session,
    edition: Edition,
    *,
    threshold: float = _CONFIDENCE_THRESHOLD,
    ol_base_url: str = _OL_BASE,
) -> CandidateLink | None:
    """Run the resolution pipeline for one Edition.

    Idempotent: clears existing CandidateLinks for this edition before writing
    new ones, so re-running after a data update is safe.
    Returns the best CandidateLink (is_best=True) or None.
    """
    # --- 1. candidate generation ---
    candidates: list[Candidate] = openlibrary.search(
        edition.title,
        edition.author,
        isbn=edition.isbn,
        base_url=ol_base_url,
    )
    if not candidates:
        return None

    # --- 2. score ---
    query = Query(
        title=edition.title,
        author=edition.author,
        isbn=edition.isbn,
        source_language=None,  # populated by loader in C-6 from 作品語文(其他)
    )
    scored: list[tuple[float, dict, Candidate]] = []
    for candidate in candidates:
        conf, evidence = score(query, candidate)
        scored.append((conf, evidence, candidate))

    scored.sort(key=lambda t: t[0], reverse=True)
    top = scored[:_TOP_N]

    # --- 3. clear old candidates, store new top-N ---
    old = session.exec(
        select(CandidateLink).where(CandidateLink.edition_id == edition.id)
    ).all()
    for row in old:
        session.delete(row)
    session.flush()

    best_conf, best_ev, best_cand = top[0]
    link_rows: list[CandidateLink] = []
    for rank_i, (conf, evidence, cand) in enumerate(top):
        link_rows.append(CandidateLink(
            edition_id=edition.id,
            confidence=conf,
            evidence_json=json.dumps(evidence),
            source="openlibrary",
            external_id=None,
            candidate_title=cand.title,
            candidate_author=cand.author,
            candidate_language=cand.language,
            candidate_year=cand.year,
            candidate_isbn=cand.isbn,
            rank=cand.rank,
            is_best=(rank_i == 0 and conf >= threshold),
        ))
    session.add_all(link_rows)
    session.flush()

    best_link = link_rows[0]

    # --- 4. promote to Work when confidence clears the threshold ---
    if best_conf >= threshold:
        work = _get_or_create_work(session, best_cand)
        edition.work_id = work.id
        session.add(edition)

    session.commit()
    session.refresh(best_link)
    return best_link if best_link.is_best else None


# ---------------------------------------------------------------------------
# Legacy: simple LIKE lookup (used by existing /resolve API)
# ---------------------------------------------------------------------------

def resolve(session: Session, title: str) -> Work | None:
    """Find the original Work for a typed edition title via substring match.

    Only finds editions that are already linked to a Work (work_id IS NOT NULL).
    Returns None when nothing matches.
    """
    statement = select(Work).join(Edition).where(Edition.title.like(f"%{title}%"))
    return session.exec(statement).first()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _normalize(s: str) -> str:
    return " ".join(s.lower().split())


def _get_or_create_work(session: Session, candidate: Candidate) -> Work:
    """Return existing Work matching title+author, or create a new one."""
    existing = session.exec(
        select(Work).where(Work.original_title == candidate.title)
    ).first()
    if existing:
        return existing

    work = Work(
        original_title=candidate.title,
        original_author=candidate.author,
        original_language=candidate.language or "und",
        original_isbn=candidate.isbn,
    )
    session.add(work)
    session.flush()
    return work
