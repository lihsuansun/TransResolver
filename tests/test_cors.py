from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import app

client = TestClient(app)


def _preflight(origin: str):
    return client.options(
        "/resolve",
        headers={"Origin": origin, "Access-Control-Request-Method": "GET"},
    )


def test_allowed_origin_gets_cors_headers():
    r = _preflight("http://localhost:5173")
    assert r.status_code == 200
    assert r.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_unknown_origin_is_not_allowed():
    r = _preflight("https://evil.example")
    assert "access-control-allow-origin" not in r.headers


def test_cors_origins_parses_comma_list():
    s = Settings(CORS_ORIGINS=" https://a.com/ , https://b.com ,")
    assert s.cors_origin_list == ["https://a.com", "https://b.com"]
