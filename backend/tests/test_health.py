from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import Settings
from app.main import app


def test_health_endpoint_returns_ok_when_db_not_configured(monkeypatch) -> None:
    """GET /health should return 200 and report database as not_configured without env vars."""
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("POSTGRES_HOST", raising=False)
    monkeypatch.delenv("POSTGRES_DB", raising=False)
    monkeypatch.delenv("POSTGRES_USER", raising=False)
    monkeypatch.delenv("POSTGRES_PASSWORD", raising=False)

    client = TestClient(app)
    response = client.get("/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["service"] == "EventHub API"
    assert payload["database"] == "not_configured"
    assert "version" in payload
    assert "environment" in payload


def test_api_v1_health_endpoint_returns_same_contract(monkeypatch) -> None:
    """GET /api/v1/health should mirror the health payload contract."""
    monkeypatch.delenv("DATABASE_URL", raising=False)

    client = TestClient(app)
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["service"] == "EventHub API"


def test_settings_has_no_hardcoded_db_credentials(monkeypatch) -> None:
    """Settings must not ship hardcoded PostgreSQL credentials."""
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("POSTGRES_HOST", raising=False)
    monkeypatch.delenv("POSTGRES_DB", raising=False)
    monkeypatch.delenv("POSTGRES_USER", raising=False)
    monkeypatch.delenv("POSTGRES_PASSWORD", raising=False)

    settings = Settings(_env_file=None)

    assert settings.database_url is None
    assert settings.postgres_user is None
    assert settings.postgres_password is None
    assert settings.get_database_url() is None


def test_settings_builds_postgres_url_from_env_parts(monkeypatch) -> None:
    """Settings should assemble a PostgreSQL URL from POSTGRES_* env vars."""
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("POSTGRES_HOST", "localhost")
    monkeypatch.setenv("POSTGRES_PORT", "5432")
    monkeypatch.setenv("POSTGRES_DB", "eventhub")
    monkeypatch.setenv("POSTGRES_USER", "eventhub_user")
    monkeypatch.setenv("POSTGRES_PASSWORD", "secret_pass")

    settings = Settings(_env_file=None)
    url = settings.get_database_url()

    assert url is not None
    assert url.startswith("postgresql+psycopg://")
    assert "eventhub_user" in url
    assert "localhost:5432/eventhub" in url


def test_health_reports_connected_when_db_check_succeeds(monkeypatch) -> None:
    """GET /health should report database=connected when check_database_health returns connected."""
    from app.api.routes import health as health_route

    monkeypatch.setattr(health_route, "check_database_health", lambda _settings: "connected")

    client = TestClient(app)
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["database"] == "connected"


def test_health_reports_degraded_when_db_check_fails(monkeypatch) -> None:
    """GET /health should report status=degraded and database=disconnected on DB errors."""
    from app.db import session as db_session

    def raise_db_error(*_args, **_kwargs):
        raise SQLAlchemyError("Connection refused")

    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@localhost:5432/eventhub")
    monkeypatch.setattr(db_session, "create_db_engine", raise_db_error)

    client = TestClient(app)
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "degraded"
    assert response.json()["database"] == "disconnected"


def test_settings_prefers_database_url_over_individual_parts(monkeypatch) -> None:
    """Explicit DATABASE_URL should take precedence over POSTGRES_* settings."""
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://explicit:pw@db.internal:5432/eh")
    monkeypatch.setenv("POSTGRES_HOST", "ignored-host")
    monkeypatch.setenv("POSTGRES_DB", "ignored-db")
    monkeypatch.setenv("POSTGRES_USER", "ignored-user")
    monkeypatch.setenv("POSTGRES_PASSWORD", "ignored-pw")

    settings = Settings(_env_file=None)

    assert settings.get_database_url() == "postgresql+psycopg://explicit:pw@db.internal:5432/eh"


def test_get_db_raises_when_postgres_not_configured(monkeypatch) -> None:
    """get_db should fail loudly with RuntimeError when PostgreSQL env vars are missing."""
    import pytest

    from app.db.session import get_db

    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("POSTGRES_HOST", raising=False)
    monkeypatch.delenv("POSTGRES_DB", raising=False)
    monkeypatch.delenv("POSTGRES_USER", raising=False)
    monkeypatch.delenv("POSTGRES_PASSWORD", raising=False)

    gen = get_db()
    with pytest.raises(RuntimeError, match="not configured"):
        next(gen)
