import pytest
from sqlmodel import SQLModel, Session, create_engine
import app.models  # noqa: F401  -- registers tables


@pytest.fixture
def session():
    """Fresh in-memory SQLite DB per test. Isolated, fast."""
    engine = create_engine("sqlite:///:memory:")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as s:
        yield s
