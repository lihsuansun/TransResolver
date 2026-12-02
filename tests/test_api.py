import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from app.core.database import get_session
from app.main import app
from app.models import Edition, Work


@pytest.fixture
def client():
    """TestClient backed by an in-memory DB with linked and unlinked editions."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        crawdads = Work(
            original_title="Where the Crawdads Sing", original_author="Delia Owens",
            original_language="en", original_isbn="9780735219090",
        )
        checklist = Work(
            original_title="The Checklist Manifesto", original_author="Atul Gawande",
            original_language="en", original_isbn="9781429953382",
        )
        session.add_all([crawdads, checklist])
        session.flush()
        session.add_all([
            # Unlinked rows first: they must never hide a linked match.
            Edition(language="zh-TW", title="沼澤女孩（未核對）", author="某作者"),
            Edition(language="zh-TW", title="只有中文的書", author="某作者"),
            Edition(language="zh-TW", title="沼澤女孩", author="迪莉婭·歐文斯",
                    isbn="9789861363926", work_id=crawdads.id),
            Edition(language="zh-TW", title="檢查表:不犯錯的祕密武器", author="葛文德",
                    isbn="9789862165195", work_id=checklist.id),
            Edition(language="zh-TW", title="清單革命:不犯錯的祕密武器", author="葛文德",
                    isbn="9789864795529", work_id=checklist.id),
        ])
        session.commit()
        app.dependency_overrides[get_session] = lambda: session
        yield TestClient(app)
        app.dependency_overrides.clear()


def _get(client, **params):
    r = client.get("/resolve", params=params)
    assert r.status_code == 200
    return r.json()


@pytest.mark.parametrize("title, original", [
    ("沼澤女孩", "Where the Crawdads Sing"),
    ("沼澤", "Where the Crawdads Sing"),
    ("檢查表", "The Checklist Manifesto"),
    ("清單革命", "The Checklist Manifesto"),  # two zh editions, one original
])
def test_chinese_title_finds_original(client, title, original):
    data = _get(client, title=title)
    assert data["status"] == "resolved"
    assert data["original_title"] == original


@pytest.mark.parametrize("params", [
    {"title": "Checklist Manifesto"}, {"title": "Atul Gawande"}, {"author": "Atul Gawande"},
])
def test_original_title_or_author_finds_all_editions(client, params):
    data = _get(client, **params)
    assert data["status"] == "resolved"
    assert len(data["zh_editions"]) == 2


@pytest.mark.parametrize("title", ["某本不存在的書", "只有中文的書", "No Such Book"])
def test_unlisted_book_is_no_match(client, title):
    assert _get(client, title=title)["status"] == "no_match"


def test_empty_query_returns_no_match(client):
    assert _get(client)["status"] == "no_match"


def test_response_has_no_unused_fields(client):
    assert set(_get(client, title="沼澤女孩")) == {
        "status", "original_title", "original_author", "original_language",
        "original_isbn", "cover_url", "amazon_url", "zh_editions",
    }


def test_health_endpoint(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
