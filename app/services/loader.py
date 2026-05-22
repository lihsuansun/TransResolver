import csv
import re
import time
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


def load_test_set(session: Session, csv_path: str) -> None:
    """Ingest the hand-curated test set CSV into Work + Edition rows.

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


# ---------------------------------------------------------------------------
# 全國新書資訊網 ISBN CSV loader
# ---------------------------------------------------------------------------

# Maps 作品語文(其他) values seen in the data to ISO codes the scoring engine uses.
_LANG_MAP: dict[str, str] = {
    "英文": "en",
    "日文": "ja",
    "法文": "fr",
    "德文": "de",
    "西班牙文": "es",
    "韓文": "ko",
    "義大利文": "it",
    "葡萄牙文": "pt",
    "俄文": "ru",
}

_AUTHOR_STRIP = re.compile(r"(原作|著作|作|著)$")


def _extract_author(raw: str) -> str:
    """Pull the original author out of the 作者 field.

    Format is typically "原作者作; 譯者翻譯" or "原作者作".
    We take the first segment that ends with a 作/著 suffix and strip it.
    Fallback: return the first semicolon-segment stripped of whitespace.
    """
    parts = [p.strip() for p in raw.split(";")]
    for part in parts:
        if part.endswith("翻譯") or part.endswith("譯"):
            continue
        cleaned = _AUTHOR_STRIP.sub("", part).strip()
        if cleaned:
            return cleaned
    return parts[0].strip()


def load_isbn_csv(
    session: Session,
    csv_path: str,
    *,
    publishers: set[str] | None = None,
    categories: set[str] | None = None,
    resolve: bool = True,
    delay: float = 0.0,
    ol_base_url: str = "https://openlibrary.org",
) -> dict:
    """Ingest 全國新書資訊網 ISBN CSV, filtering to translated books only.

    Only rows where 是否為引進版權著作=是 are imported.
    Optional publisher and category filters narrow the set further:
        publishers  — 出版機構 must contain at least one entry (e.g. {"天下文化", "三采"})
        categories  — 建議上架分類 must contain at least one entry (e.g. {"商業理財", "心理勵志"})
    Each row becomes an unresolved Edition (work_id=None); when resolve=True
    the resolver pipeline runs immediately and may link it to a Work.

    Args:
        delay: seconds to sleep between resolver calls (polite rate-limiting
               for real OL requests; keep 0.0 in tests).

    Returns a summary dict: {loaded, resolved, no_match, skipped_dup, errors}.
    """
    from app.services.resolver import resolve_edition  # avoid circular at module level

    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(csv_path)

    counts = {"loaded": 0, "resolved": 0, "no_match": 0, "skipped_dup": 0, "errors": 0}

    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if row.get("是否為引進版權著作", "").strip() != "是":
                continue

            if publishers:
                pub = row.get("出版機構", "").strip()
                if not any(p in pub for p in publishers):
                    continue

            if categories:
                cat = row.get("建議上架分類", "").strip()
                if not any(c in cat for c in categories):
                    continue

            isbn = row.get("ISBN", "").strip() or None

            # dedup: skip if this ISBN is already in the DB
            if isbn:
                existing = session.exec(
                    select(Edition).where(Edition.isbn == isbn)
                ).first()
                if existing:
                    counts["skipped_dup"] += 1
                    continue

            raw_lang = row.get("作品語文(其他)", "").strip()
            source_language = _LANG_MAP.get(raw_lang) or None

            edition = Edition(
                language="zh-TW",
                title=row.get("申請書名", "").strip(),
                author=_extract_author(row.get("作者", "").strip()),
                isbn=isbn,
                source_language=source_language,
            )
            session.add(edition)
            session.flush()  # need edition.id for resolver
            counts["loaded"] += 1

            if resolve:
                try:
                    result = resolve_edition(
                        session, edition,
                        ol_base_url=ol_base_url,
                    )
                    if result is not None:
                        counts["resolved"] += 1
                    else:
                        counts["no_match"] += 1
                except Exception:
                    counts["errors"] += 1

                if delay > 0:
                    time.sleep(delay)

    session.commit()
    return counts
