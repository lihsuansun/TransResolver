from collections.abc import Generator

from sqlmodel import Session, create_engine

from app.core.config import settings

# Sync engine (psycopg2). create_engine does not open a connection here — it
# only validates the URL — so importing this module never hits the DB.
engine = create_engine(settings.DATABASE_URL, echo=True)


def get_session() -> Generator[Session, None, None]:
    with Session(engine) as session:
        yield session
