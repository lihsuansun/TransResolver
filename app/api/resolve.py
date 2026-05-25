import json

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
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
_VECTOR_THRESHOLD = 0.75


def _is_cjk(text: str) -> bool:
    """True when text contains CJK unified ideographs (Chinese/Japanese kanji)."""
    return any("一" <= c <= "鿿" for c in text)


def _ol_cover(isbn: str | None) -> str | None:
    if not isbn:
        return None
    clean = isbn.replace("-", "").replace(" ", "")
    return f"https://covers.openlibrary.org/b/isbn/{clean}-L.jpg"


def _vec_search_edition(session: Session, query: str) -> Edition | None:
    """Return the closest Edition by cosine similarity, or None if below threshold."""
    from app.services.embedder import embed_query  # lazy: avoids loading model at import
    vec = embed_query(query)
    row = session.execute(
        text("""
            SELECT id, 1 - (title_vector <=> :v::vector) AS sim
            FROM edition
            WHERE title_vector IS NOT NULL
            ORDER BY title_vector <=> :v::vector
            LIMIT 1
        """),
        {"v": str(vec)},
    ).first()
    if row and row.sim >= _VECTOR_THRESHOLD:
        return session.get(Edition, row.id)
    return None


def _vec_search_work(session: Session, query: str) -> Work | None:
    """Return the closest Work by cosine similarity, or None if below threshold."""
    from app.services.embedder import embed_query
    vec = embed_query(query)
    row = session.execute(
        text("""
            SELECT id, 1 - (title_vector <=> :v::vector) AS sim
            FROM work
            WHERE title_vector IS NOT NULL
            ORDER BY title_vector <=> :v::vector
            LIMIT 1
        """),
        {"v": str(vec)},
    ).first()
    if row and row.sim >= _VECTOR_THRESHOLD:
        return session.get(Work, row.id)
    return None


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
    title: str = Query(default="", description="書名（中文或原文皆可）"),
    author: str = Query(default="", description="作者（選填，中英文皆可）"),
    session: Session = Depends(get_session),
) -> ResolveResponse:
    """Resolve between a zh-TW edition and its original Work — bidirectionally.

    Forward  (CJK title):   zh-TW title → original Work
    Reverse  (Latin title): original title / author name → zh-TW editions
    Author-only:            author name alone → all zh-TW editions by that author

    DB hits are returned immediately; the live fallback chain only runs for
    forward lookups that miss the DB.
    """
    title = title.strip()
    author_q = author.strip()

    if not title and not author_q:
        return ResolveResponse(status="no_match")

    # --- Reverse / author-only path (non-CJK or empty title) ---
    if not title or not _is_cjk(title):
        stmt = select(Work)
        if title:
            stmt = stmt.where(Work.original_title.ilike(f"%{title}%"))
        if author_q:
            stmt = stmt.where(Work.original_author.ilike(f"%{author_q}%"))
        works = session.exec(stmt).all()

        # Fallback: treat title as author name (e.g. "James Clear" typed in title box)
        if not works and title and not author_q:
            works = session.exec(
                select(Work).where(Work.original_author.ilike(f"%{title}%"))
            ).all()

        used_vector = False
        if not works and title:
            vec_work = _vec_search_work(session, title)
            if vec_work:
                works = [vec_work]
                used_vector = True

        if works:
            zh_eds: list[dict] = []
            for w in works:
                eds = session.exec(
                    select(Edition).where(
                        Edition.work_id == w.id,
                        Edition.language == "zh-TW",
                    )
                ).all()
                zh_eds.extend(
                    {"title": e.title, "author": e.author, "isbn": e.isbn, "booktw_url": e.booktw_url}
                    for e in eds
                )
            primary = works[0]
            return ResolveResponse(
                status="resolved",
                original_title=primary.original_title,
                original_author=primary.original_author,
                original_language=primary.original_language,
                original_isbn=primary.original_isbn,
                cover_url=_ol_cover(primary.original_isbn),
                amazon_url=primary.amazon_url,
                zh_editions=zh_eds or None,
                result_source="pgvector" if used_vector else "db",
            )
        return ResolveResponse(status="no_match")

    # --- Forward path: CJK title → find Edition → return original Work ---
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
            cover_url=_ol_cover(work.original_isbn),
            amazon_url=work.amazon_url,
            confidence=best_link.confidence if best_link else None,
            evidence=json.loads(best_link.evidence_json) if best_link else None,
            candidate_link_id=best_link.id if best_link else None,
            result_source=best_link.source if best_link else "db",
        )

    # --- pgvector fallback for forward path ---
    vec_edition = _vec_search_edition(session, title)
    if vec_edition and vec_edition.work_id:
        work = session.get(Work, vec_edition.work_id)
        return ResolveResponse(
            status="resolved",
            original_title=work.original_title,
            original_author=work.original_author,
            original_language=work.original_language,
            original_isbn=work.original_isbn,
            cover_url=_ol_cover(work.original_isbn),
            amazon_url=work.amazon_url,
            result_source="pgvector",
        )

    # --- Live OL path ---
    candidates = openlibrary.search(title, author.strip() or title)
    live_source = "openlibrary"

    # --- 3. Google Books fallback ---
    if not candidates:
        candidates = googlebooks.search(title, author.strip())
        live_source = "google_books"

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
                result_source="amazon_google",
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
                result_source="booktw",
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
            result_source=live_source,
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
