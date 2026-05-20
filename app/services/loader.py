import csv
from pathlib import Path

from sqlmodel import Session, select

from app.models import Edition, Work


def _get_or_create_work(
    session: Session, *, title: str, author: str, language: str, isbn: str | None
) -> Work:
    """Reuse an existing original Work or create one.

    Dedup key is (original_title, original_author) — ISBN is too often missing
    or inconsistent in real data to key on. This is what keeps the signature
    invariant true on ingested data: many zh editions, one original Work.
    """
    existing = session.exec(
        select(Work).where(
            Work.original_title == title,
            Work.original_author == author,
        )
    ).first()
    if existing is not None:
        return existing

    work = Work(
        original_title=title,
        original_author=author,
        original_language=language,
        original_isbn=isbn,
    )
    session.add(work)
    session.flush()  # assign work.id and make it findable by the next row
    return work


def load_test_set(session: Session, csv_path: str) -> None:
    """Ingest the hand-curated test set CSV into Work + Edition rows.

    CSV header (Chinese-side + original-side per row):
        中文書名,中文作者,中文ISBN,原文書名,原文作者,原文ISBN,原文語言

    Rows sharing an original collapse onto one Work; each row adds a zh-TW
    Edition. utf-8-sig strips the BOM that 博客來 / Excel exports often prepend.
    """
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(csv_path)

    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            work = _get_or_create_work(
                session,
                title=row["原文書名"],
                author=row["原文作者"],
                language=row["原文語言"],
                isbn=row["原文ISBN"] or None,
            )
            session.add(
                Edition(
                    language="zh-TW",
                    title=row["中文書名"],
                    author=row["中文作者"],
                    isbn=row["中文ISBN"] or None,
                    work_id=work.id,
                )
            )
        session.commit()
