import json

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session, select

from app.core.database import get_session
from app.models import CandidateLink, Edition, Work
from app.schemas.resolve import ResolveResponse
from app.services import amazon_finder, booktw, googlebooks, openlibrary
from app.services.scoring import Query as ScoringQuery
from app.services.scoring import score

router = APIRouter()

_CONFIDENCE_THRESHOLD = 0.5
_TOP_N = 5


def _persist_live_result(
    session: Session,
    edition: Edition | None,
    *,
    original_title: str,
    original_author: str,
    original_language: str,
    original_isbn: str | None,
    confidence: float,
    evidence: dict,
    source: str,
    candidate_title: str = "",
    candidate_author: str = "",
    candidate_isbn: str | None = None,
) -> CandidateLink | None:
    """Persist a live resolution result to DB.

    Only runs when we have an Edition in DB to anchor the link.
    Idempotent: if a best CandidateLink already exists for this edition, returns it.
    """
    if not edition:
        return None

    existing = session.exec(
        select(CandidateLink).where(
            CandidateLink.edition_id == edition.id,
            CandidateLink.is_best == True,  # noqa: E712
        )
    ).first()
    if existing:
        return existing

    work = session.exec(
        select(Work).where(Work.original_title == original_title)
    ).first()
    if not work:
        work = Work(
            original_title=original_title,
            original_author=original_author,
            original_language=original_language,
            original_isbn=original_isbn,
        )
        session.add(work)
        session.flush()

    if not edition.work_id:
        edition.work_id = work.id
        session.add(edition)
        session.flush()

    link = CandidateLink(
        edition_id=edition.id,
        confidence=confidence,
        evidence_json=json.dumps(evidence),
        source=source,
        candidate_title=candidate_title or original_title,
        candidate_author=candidate_author or original_author,
        candidate_isbn=candidate_isbn or original_isbn,
        is_best=True,
    )
    session.add(link)
    session.flush()
    return link


@router.get("/resolve", response_model=ResolveResponse)
def resolve_title(
    title: str = Query(..., description="中文書名，例如：沼澤女孩"),
    author: str = Query(default="", description="中文作者（選填，可提升準確度）"),
    session: Session = Depends(get_session),
) -> ResolveResponse:
    """Resolve a Chinese edition title to its original Work.

    Pipeline:
    1. DB look-up: if the edition is already resolved, return Work + stored evidence.
    2. Live OL search → Google Books → Google/Amazon → 博客來.
       Live results are persisted to DB when the edition exists, so repeat queries
       skip the external API call.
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
            candidate_link_id=best_link.id if best_link else None,
        )

    # --- 2. Live OL path ---
    candidates = openlibrary.search(title, author.strip() or title)

    # --- 3. Google Books fallback ---
    if not candidates:
        candidates = googlebooks.search(title, author.strip())

    # --- 4. Google → Amazon → OL pipeline ---
    if not candidates:
        amazon = amazon_finder.find(title)
        if amazon:
            link = _persist_live_result(
                session,
                edition,
                original_title=amazon.original_title,
                original_author="",
                original_language="",
                original_isbn=amazon.isbn,
                confidence=0.80 if (amazon.isbn and amazon.cover_url) else 0.50,
                evidence={
                    "source": "amazon_google",
                    "isbn_verified": amazon.isbn is not None,
                    "ol_verified": amazon.cover_url is not None,
                },
                source="amazon_google",
                candidate_isbn=amazon.isbn,
            )
            session.commit()
            return ResolveResponse(
                status="resolved",
                original_title=amazon.original_title,
                original_isbn=amazon.isbn,
                confidence=0.80 if (amazon.isbn and amazon.cover_url) else 0.50,
                evidence={
                    "source": "amazon_google",
                    "isbn_verified": amazon.isbn is not None,
                    "ol_verified": amazon.cover_url is not None,
                },
                cover_url=amazon.cover_url,
                amazon_url=amazon.amazon_url,
                candidate_link_id=link.id if link else None,
            )

    # --- 5. 博客來 fallback (per-query only, not persisted) ---
    if not candidates:
        bt = booktw.search(title)
        if bt:
            return ResolveResponse(
                status="resolved",
                original_title=bt.title,
                original_author=bt.author or None,
                original_language=bt.language or None,
                original_isbn=bt.isbn,
                confidence=0.85,
                evidence={"source": "booktw"},
            )
        return ResolveResponse(status="no_match")

    query = ScoringQuery(title=title, author=author or title, isbn=None, source_language=None)
    scored = sorted(
        ((score(query, c), c) for c in candidates[:_TOP_N]),
        key=lambda t: t[0][0],
        reverse=True,
    )
    (best_conf, best_ev), best_cand = scored[0]

    if best_conf >= _CONFIDENCE_THRESHOLD:
        link = _persist_live_result(
            session,
            edition,
            original_title=best_cand.title,
            original_author=best_cand.author or "",
            original_language=best_cand.language or "",
            original_isbn=best_cand.isbn,
            confidence=best_conf,
            evidence=best_ev,
            source="google_books",
            candidate_title=best_cand.title,
            candidate_author=best_cand.author or "",
            candidate_isbn=best_cand.isbn,
        )
        session.commit()
        return ResolveResponse(
            status="resolved",
            original_title=best_cand.title,
            original_author=best_cand.author,
            original_language=best_cand.language,
            original_isbn=best_cand.isbn,
            confidence=best_conf,
            evidence=best_ev,
            candidate_link_id=link.id if link else None,
        )

    return ResolveResponse(
        status="low_confidence",
        best_candidate=best_cand.title,
        confidence=best_conf,
        evidence=best_ev,
    )


@router.post("/rate")
def rate_result(
    candidate_link_id: int = Query(..., description="candidate_link_id from /resolve response"),
    rating: int = Query(..., ge=-1, le=1, description="1 = correct, -1 = wrong"),
    session: Session = Depends(get_session),
) -> dict:
    """Record user feedback on a resolved result."""
    link = session.get(CandidateLink, candidate_link_id)
    if not link:
        raise HTTPException(status_code=404, detail="CandidateLink not found")
    link.user_rating = rating
    session.add(link)
    session.commit()
    return {"ok": True, "candidate_link_id": candidate_link_id, "rating": rating}


@router.get("/health")
def health() -> dict:
    return {"status": "ok"}
