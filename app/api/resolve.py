import json

from fastapi import APIRouter, Depends, Query
from sqlmodel import Session, select

from app.core.database import get_session
from app.models import CandidateLink, Edition, Work
from app.schemas.resolve import ResolveResponse
from app.services import openlibrary
from app.services.scoring import Query as ScoringQuery
from app.services.scoring import score

router = APIRouter()

_CONFIDENCE_THRESHOLD = 0.5
_TOP_N = 5


@router.get("/resolve", response_model=ResolveResponse)
def resolve_title(
    title: str = Query(..., description="中文書名，例如：沼澤女孩"),
    author: str = Query(default="", description="中文作者（選填，可提升準確度）"),
    session: Session = Depends(get_session),
) -> ResolveResponse:
    """Resolve a Chinese edition title to its original Work.

    Pipeline:
    1. DB look-up: if the edition is already resolved, return Work + stored evidence.
    2. Live OL search: query OpenLibrary, score candidates, return best result.
       Results from the live path are NOT persisted — use the loader for bulk ingest.
    """
    # --- 1. DB path ---
    edition = session.exec(
        select(Edition).where(Edition.title.like(f"%{title}%"))
    ).first()

    if edition and edition.work_id:
        work = session.get(Work, edition.work_id)
        best_link = session.exec(
            select(CandidateLink).where(
                CandidateLink.edition_id == edition.id,
                CandidateLink.is_best == True,  # noqa: E712
            )
        ).first()
        return ResolveResponse(
            status="resolved",
            original_title=work.original_title,
            original_author=work.original_author,
            original_language=work.original_language,
            original_isbn=work.original_isbn,
            confidence=best_link.confidence if best_link else None,
            evidence=json.loads(best_link.evidence_json) if best_link else None,
        )

    # --- 2. Live OL path ---
    candidates = openlibrary.search(title, author.strip() or title)
    if not candidates:
        return ResolveResponse(status="no_match")

    query = ScoringQuery(title=title, author=author or title, isbn=None, source_language=None)
    scored = sorted(
        ((score(query, c), c) for c in candidates[:_TOP_N]),
        key=lambda t: t[0][0],
        reverse=True,
    )
    (best_conf, best_ev), best_cand = scored[0]

    if best_conf >= _CONFIDENCE_THRESHOLD:
        return ResolveResponse(
            status="resolved",
            original_title=best_cand.title,
            original_author=best_cand.author,
            original_language=best_cand.language,
            original_isbn=best_cand.isbn,
            confidence=best_conf,
            evidence=best_ev,
        )

    return ResolveResponse(
        status="low_confidence",
        best_candidate=best_cand.title,
        confidence=best_conf,
        evidence=best_ev,
    )


@router.get("/health")
def health() -> dict:
    return {"status": "ok"}
