"""Smoke test cho app thật; mỗi feature kiểm contract route của mình."""

from fastapi.testclient import TestClient

from src.common import database
from src.main import app


def test_health() -> None:
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readiness_tracks_database_without_affecting_liveness(
    db_engine, monkeypatch, tmp_path
) -> None:
    monkeypatch.setattr(database, "engine", db_engine)
    with TestClient(app) as client:
        response = client.get("/ready")
        assert response.status_code == 200
        assert response.json() == {"status": "ready"}

        unavailable = database.create_db_engine(f"sqlite:///{tmp_path / 'missing' / 'db.sqlite'}")
        try:
            monkeypatch.setattr(database, "engine", unavailable)
            response = client.get("/ready")
            assert response.status_code == 503
            assert response.json()["error"]["code"] == "DATABASE_UNAVAILABLE"
            assert client.get("/health").status_code == 200
        finally:
            unavailable.dispose()


def test_documentation_available() -> None:
    with TestClient(app) as client:
        for path in ("/docs", "/redoc"):
            response = client.get(path)
            assert response.status_code == 200
            assert "text/html" in response.headers["content-type"]


def test_openapi_includes_implemented_routes() -> None:
    with TestClient(app) as client:
        response = client.get("/openapi.json")
    assert response.status_code == 200
    schema = response.json()
    # Feature mới được thêm route mà không làm hỏng smoke test nền tảng.
    assert {"/health", "/auth/register", "/auth/login", "/sessions"} <= set(schema["paths"])
    assert "get" in schema["paths"]["/health"]
    assert "post" in schema["paths"]["/auth/register"]
