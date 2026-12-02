import csv
from pathlib import Path

from sqlmodel import Session, select

from app.models import Edition, Work


def _clean_booktw_url(raw: str) -> str | None:
    if not raw or "books.com.tw" not in raw:
        return None
    return raw.split("?")[0].rstrip("/") or None


def _clean_amazon_url(raw: str) -> str | None:
    """Strip tracking params from Amazon product URLs, keep /dp/ASIN or /gp/product/ASIN."""
    if not raw or "amazon.com" not in raw:
        return None
    # Cut at the first query-string or ref= segment
    for sep in ("?", "/ref="):
        if sep in raw:
            raw = raw[: raw.index(sep)]
    return raw.rstrip("/") or None


def _get_or_create_work(
    session: Session,
    *,
    title: str,
    author: str,
    language: str,
    isbn: str | None,
    amazon_url: str | None = None,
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
        if amazon_url and not existing.amazon_url:
            existing.amazon_url = amazon_url
            session.add(existing)
            session.flush()
        return existing

    work = Work(
        original_title=title,
        original_author=author,
        original_language=language,
        original_isbn=isbn,
        amazon_url=amazon_url,
    )
    session.add(work)
    session.flush()  # assign work.id and make it findable by the next row
    return work


def _get_or_create_edition(
    session: Session,
    *,
    title: str,
    author: str,
    isbn: str | None,
    language: str,
    work_id: int,
    booktw_url: str | None = None,
) -> Edition:
    """Reuse an existing Edition or create one.

    Dedup key: ISBN when present, otherwise (title, language).
    """
    if isbn:
        existing = session.exec(
            select(Edition).where(Edition.isbn == isbn)
        ).first()
    else:
        existing = session.exec(
            select(Edition).where(Edition.title == title, Edition.language == language)
        ).first()
    if existing is not None:
        if booktw_url and not existing.booktw_url:
            existing.booktw_url = booktw_url
            session.add(existing)
            session.flush()
        return existing

    edition = Edition(
        language=language, title=title, author=author,
        isbn=isbn, work_id=work_id, booktw_url=booktw_url,
    )
    session.add(edition)
    session.flush()
    return edition


def load_books(session: Session, csv_path: str) -> None:
    """Ingest the official book CSV (data/books.csv) into Work + Edition rows.

    CSV header (minimum required columns):
        中文書名, 中文作者, 中文ISBN, 原文書名, 原文作者, 原文ISBN, 原文語言
    Optional extra columns (silently used when present):
        來源網址(Amazon)

    Rows sharing an original collapse onto one Work; each row adds a zh-TW
    Edition. utf-8-sig strips the BOM that 博客來 / Excel exports often prepend.
    Idempotent: re-running does not create duplicates.
    """
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(csv_path)

    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            amazon_raw = row.get("來源網址(Amazon)", "").strip()
            booktw_raw = row.get("來源網址(博客來)", "").strip()
            work = _get_or_create_work(
                session,
                title=row["原文書名"],
                author=row["原文作者"],
                language=row["原文語言"],
                isbn=row["原文ISBN"] or None,
                amazon_url=_clean_amazon_url(amazon_raw),
            )
            _get_or_create_edition(
                session,
                title=row["中文書名"],
                author=row["中文作者"],
                isbn=row["中文ISBN"] or None,
                language="zh-TW",
                work_id=work.id,
                booktw_url=_clean_booktw_url(booktw_raw),
            )
        session.commit()
