"""Health endpoints and CORS, using SQLite files and no network."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.engine import make_url

from api.main import create_app
from api.settings import Settings

ALLOWED = "http://localhost:5173"


def make_client(url: str, **overrides: str) -> TestClient:
    return TestClient(create_app(Settings(_env_file=None, database_url=url, **overrides)))


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    return make_client(f"sqlite:///{tmp_path / 'test.db'}", cors_origins=ALLOWED)


def test_health_shape_and_commit_from_settings(tmp_path: Path) -> None:
    client = make_client(f"sqlite:///{tmp_path / 't.db'}", GIT_COMMIT="abc123")
    body = client.get("/health").json()
    assert body == {"status": "ok", "version": body["version"], "git_commit": "abc123"}
    assert body["version"]


def test_health_commit_falls_back_to_unknown(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("GIT_COMMIT", raising=False)
    monkeypatch.delenv("RENDER_GIT_COMMIT", raising=False)
    client = make_client(f"sqlite:///{tmp_path / 't.db'}")
    assert client.get("/health").json()["git_commit"] == "unknown"


def test_git_commit_is_read_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GIT_COMMIT", "fromenv")
    assert Settings(_env_file=None).git_commit == "fromenv"


def test_git_commit_is_read_from_render_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GIT_COMMIT", raising=False)
    monkeypatch.setenv("RENDER_GIT_COMMIT", "fromrender")
    assert Settings(_env_file=None).git_commit == "fromrender"


def test_git_commit_wins_over_render_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GIT_COMMIT", "ours")
    monkeypatch.setenv("RENDER_GIT_COMMIT", "fromrender")
    assert Settings(_env_file=None).git_commit == "ours"


def test_render_postgres_url_scheme_uses_psycopg3() -> None:
    # Render gives DATABASE_URL as postgresql://...; SQLAlchemy 2.1 maps that scheme
    # to psycopg 3 (the driver we install), so no "+psycopg" rewrite is needed.
    url = make_url("postgresql://user:pw@host:5432/db")
    assert url.get_dialect().driver == "psycopg"


def test_health_db_ok(client: TestClient) -> None:
    response = client.get("/health/db")
    assert response.status_code == 200
    assert response.json() == {"db": "ok"}


def test_health_db_unreachable_returns_503_without_url(tmp_path: Path) -> None:
    # The Postgres-unreachable case was checked by hand in review.
    # SQLite cannot create a file inside a directory that does not exist.
    url = f"sqlite:///{tmp_path}/no_such_dir_xyz/secret.db"
    response = make_client(url).get("/health/db")
    assert response.status_code == 503
    assert "no_such_dir_xyz" not in response.text
    assert "secret.db" not in response.text
    assert "Traceback" not in response.text


def test_cors_header_for_allowed_origin(client: TestClient) -> None:
    response = client.get("/health", headers={"Origin": ALLOWED})
    assert response.headers["access-control-allow-origin"] == ALLOWED


def test_no_cors_header_for_other_origin(client: TestClient) -> None:
    response = client.get("/health", headers={"Origin": "http://evil.example"})
    assert "access-control-allow-origin" not in response.headers


def test_cors_origins_are_comma_separated() -> None:
    settings = Settings(_env_file=None, cors_origins="http://a.test, http://b.test,")
    assert settings.cors_origin_list == ["http://a.test", "http://b.test"]


def test_database_url_is_required(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(ValidationError, match="database_url"):
        Settings(_env_file=None)
