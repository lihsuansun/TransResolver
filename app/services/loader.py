import csv
from pathlib import Path

from sqlmodel import Session

from app.models import Edition, Work


def load_test_set(session: Session, csv_path: str) -> None:
    """Ingest the hand-curated test set CSV into Work + Edition rows.

    CSV header (Chinese-side + original-side per row):
        中文書名,中文作者,中文ISBN,原文書名,原文作者,原文ISBN,原文語言

    Each row becomes one original Work plus one zh-TW Edition linked to it.
    utf-8-sig strips the BOM that 博客來 / Excel exports often prepend.
    """
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(csv_path)

    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            work = Work(
                original_title=row["原文書名"],
                original_author=row["原文作者"],
                original_language=row["原文語言"],
                original_isbn=row["原文ISBN"] or None,
            )
            session.add(work)
            session.flush()  # assign work.id before linking the edition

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
