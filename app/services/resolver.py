from sqlmodel import Session, select

from app.models import Edition, Work


def resolve(session: Session, title: str) -> Work | None:
    """Find the original Work for a typed edition title.

    Substring match (LIKE %title%) against Edition.title, then return the
    linked Work. Returns None when nothing matches.

        "沼澤女孩"  ──▶ Edition ──▶ Work("Where the Crawdads Sing")
        "檢查表"    ──┐
        "清單革命"  ──┴▶ two Editions ──▶ same Work("The Checklist Manifesto")
    """
    statement = select(Work).join(Edition).where(Edition.title.like(f"%{title}%"))
    return session.exec(statement).first()
