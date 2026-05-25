"""Embed all Edition.title and Work.original_title into title_vector columns.

Usage:
    uv run python scripts/embed_titles.py          # local DB
    DATABASE_URL=<url> uv run python scripts/embed_titles.py   # remote DB

Safe to re-run: skips rows that already have a vector.
"""

from sqlalchemy import text

from app.core.database import engine
from app.services.embedder import embed_passage


def _embed_table(table: str, text_col: str) -> int:
    with engine.begin() as conn:
        rows = conn.execute(
            text(f"SELECT id, {text_col} FROM {table} WHERE title_vector IS NULL AND {text_col} IS NOT NULL")
        ).fetchall()
        for row_id, title in rows:
            vec = embed_passage(title)
            conn.execute(
                text(f"UPDATE {table} SET title_vector = :v WHERE id = :id"),
                {"v": str(vec), "id": row_id},
            )
    return len(rows)


def main() -> None:
    print("Loading model (first run downloads ~118MB)...")
    n_ed = _embed_table("edition", "title")
    print(f"Embedded {n_ed} editions")
    n_w = _embed_table("work", "original_title")
    print(f"Embedded {n_w} works")
    print("Done.")


if __name__ == "__main__":
    main()
