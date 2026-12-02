"""Seed the configured database with the official book list.

    uv run python -m app.seed [path/to/books.csv]

Creates the tables on the configured DATABASE_URL, then ingests the CSV via
the loader (which dedups originals). Defaults to data/books.csv.

Dev-only: refused when settings.is_production is True.
"""

import sys
from pathlib import Path

from sqlmodel import Session, SQLModel

from app.core.config import settings
from app.core.database import engine
from app.services import loader

DEFAULT_CSV = Path(__file__).resolve().parent.parent / "data" / "books.csv"


def main() -> None:
    if settings.is_production:
        print("Seed is dev-only. Set APP_ENV != production to run.")
        sys.exit(1)

    csv_path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_CSV
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        loader.load_books(session, str(csv_path))
    print(f"Seeded database from {csv_path}")


if __name__ == "__main__":
    main()
