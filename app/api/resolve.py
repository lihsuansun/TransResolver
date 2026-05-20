from fastapi import APIRouter, Depends, Query
from sqlmodel import Session

from app.core.database import get_session
from app.models import Work
from app.services import resolver

router = APIRouter()


@router.get("/resolve", response_model=Work | None)
def resolve_title(
    title: str = Query(..., description="A translated edition title, e.g. 沼澤女孩"),
    session: Session = Depends(get_session),
) -> Work | None:
    """Resolve a typed edition title to its original Work (or null)."""
    return resolver.resolve(session, title)
