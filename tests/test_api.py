import httpx
import pytest
import respx
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel, Session, create_engine
from unittest.mock import patch

from app.core.database import get_session
from app.main import app
from app.models import CandidateLink, Edition, Work


@pytest.fixture
def client_with_data():
    """TestClient backed by an in-memory DB with one pre-resolved Edition."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        work = Work(
            original_title="Where the Crawdads Sing",
            original_author="Delia Owens",
            original_language="en",
            original_isbn="9780735219090",
        )
        session.add(work)
        session.flush()
        edition = Edition(
            language="zh-TW", title="沼澤女孩", author="迪莉婭·歐文斯",
            isbn="9789861363926", work_id=work.id,
        )
        session.add(edition)
        session.flush()
        # store a CandidateLink so evidence is returned
        import json
        session.add(CandidateLink(
            edition_id=edition.id,
            confidence=0.72,
            evidence_json=json.dumps({"language_match": True, "author_similarity": 0.12}),
            source="openlibrary",
            candidate_title="Where the Crawdads Sing",
            candidate_author="Delia Owens",
            candidate_language="en",
            is_best=True,
        ))
        session.commit()

        def _override():
            yield session

        app.dependency_overrides[get_session] = _override
        yield TestClient(app)
        app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# DB path tests (pre-resolved edition)
# ---------------------------------------------------------------------------

def test_resolve_db_hit_returns_resolved(client_with_data):
    r = client_with_data.get("/resolve?title=沼澤女孩")
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "resolved"
    assert data["original_title"] == "Where the Crawdads Sing"
    assert data["confidence"] == pytest.approx(0.72)
    assert data["evidence"]["language_match"] is True


def test_resolve_empty_query_returns_no_match(client_with_data):
    r = client_with_data.get("/resolve")
    assert r.status_code == 200
    assert r.json()["status"] == "no_match"


def test_health_endpoint(client_with_data):
    r = client_with_data.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


# ---------------------------------------------------------------------------
# Live OL path tests (no DB match)
# ---------------------------------------------------------------------------

def test_resolve_live_no_candidates_returns_no_match(client_with_data, respx_mock):
    respx_mock.get("https://openlibrary.org/search.json").mock(
        return_value=httpx.Response(200, json={"numFound": 0, "docs": []})
    )
    with patch("app.api.resolve._vec_search_edition", return_value=None):
        r = client_with_data.get("/resolve?title=某本不存在的書")
    assert r.status_code == 200
    assert r.json()["status"] == "no_match"


def test_resolve_live_high_confidence_returns_resolved(client_with_data, respx_mock):
    respx_mock.get("https://openlibrary.org/search.json").mock(
        return_value=httpx.Response(200, json={"numFound": 1, "docs": [{
            "key": "/works/OL1W",
            "title": "Norwegian Wood",
            "author_name": ["村上春樹"],
            "language": ["ja"],
            "first_publish_year": 1987,
            "isbn": [],
        }]})
    )
    with patch("app.api.resolve._vec_search_edition", return_value=None):
        r = client_with_data.get("/resolve?title=挪威的森林&author=村上春樹")
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "resolved"
    assert data["original_title"] == "Norwegian Wood"
    assert data["confidence"] is not None
    assert "author_similarity" in data["evidence"]
