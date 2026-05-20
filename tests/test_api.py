import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel, Session, create_engine
from app.main import app
from app.core.database import get_session
from app.models import Work, Edition


@pytest.fixture
def client_with_data():
    """Override DB dependency with in-memory + seed data.

    StaticPool + check_same_thread=False keep one shared :memory: connection
    so the tables seeded here are visible to the request, which TestClient
    runs in a worker thread.
    """
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        crawdads = Work(
            original_title="Where the Crawdads Sing",
            original_author="Delia Owens",
            original_language="en",
            original_isbn="9780735219090",
        )
        session.add(crawdads)
        session.flush()
        session.add(Edition(
            language="zh-TW", title="沼澤女孩", author="迪莉婭·歐文斯",
            isbn="9789861363926", work_id=crawdads.id,
        ))
        session.commit()

        def _get_session_override():
            yield session

        app.dependency_overrides[get_session] = _get_session_override
        yield TestClient(app)
        app.dependency_overrides.clear()


def test_resolve_endpoint_match(client_with_data):
    r = client_with_data.get("/resolve?title=沼澤女孩")
    assert r.status_code == 200
    data = r.json()
    assert data is not None
    assert data["original_title"] == "Where the Crawdads Sing"


def test_resolve_endpoint_no_match(client_with_data):
    r = client_with_data.get("/resolve?title=不存在")
    assert r.status_code == 200
    assert r.json() is None


def test_resolve_endpoint_missing_param(client_with_data):
    r = client_with_data.get("/resolve")
    assert r.status_code == 422  # FastAPI auto-validates required query params