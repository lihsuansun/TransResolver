from fastapi import APIRouter, Depends, Query
from sqlmodel import Session, select

from app.core.database import get_session
from app.models import Edition, Work
from app.schemas.resolve import ResolveResponse

router = APIRouter()


def _is_cjk(text: str) -> bool:
    """True when text contains CJK unified ideographs (Chinese/Japanese kanji)."""
    return any("一" <= c <= "鿿" for c in text)


def _ol_cover(isbn: str | None) -> str | None:
    if not isbn:
        return None
    clean = isbn.replace("-", "").replace(" ", "")
    return f"https://covers.openlibrary.org/b/isbn/{clean}-L.jpg"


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

    Only books in the database are returned; anything else is no_match.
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
            )
        return ResolveResponse(status="no_match")

    # --- Forward path: CJK title → linked Edition → original Work ---
    work = session.exec(
        select(Work).join(Edition).where(Edition.title.like(f"%{title}%"))
    ).first()
    if work is None:
        return ResolveResponse(status="no_match")

    return ResolveResponse(
        status="resolved",
        original_title=work.original_title,
        original_author=work.original_author,
        original_language=work.original_language,
        original_isbn=work.original_isbn,
        cover_url=_ol_cover(work.original_isbn),
        amazon_url=work.amazon_url,
    )


@router.get("/health")
def health(session: Session = Depends(get_session)) -> dict:
    session.execute(text("SELECT 1"))
    return {"status": "ok"}
