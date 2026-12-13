from fastapi import APIRouter
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.core.config import Settings
from app.main import create_app


def test_postgres_scheme_normalized_to_psycopg(monkeypatch) -> None:
    """Render-style postgres:// and postgresql:// URLs normalize to postgresql+psycopg://."""
    monkeypatch.setenv("DATABASE_URL", "postgres://user:pass@pg.render.com:5432/eventhub")
    assert (
        Settings(_env_file=None).get_database_url()
        == "postgresql+psycopg://user:pass@pg.render.com:5432/eventhub"
    )

    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@pg.render.com:5432/eventhub")
    assert (
        Settings(_env_file=None).get_database_url()
        == "postgresql+psycopg://user:pass@pg.render.com:5432/eventhub"
    )


def test_cors_origins_accepts_comma_separated_and_strips_trailing_slash(monkeypatch) -> None:
    """CORS_ORIGINS accepts comma-separated strings from PaaS dashboards without crashing."""
    monkeypatch.setenv(
        "CORS_ORIGINS",
        "https://eventhub.vercel.app/, https://preview.vercel.app , http://localhost:5173/",
    )
    settings = Settings(_env_file=None)
    assert settings.cors_origins == [
        "https://eventhub.vercel.app",
        "https://preview.vercel.app",
        "http://localhost:5173",
    ]


def test_production_error_handlers_sanitize_unexpected_and_db_errors() -> None:
    """Production mode returns sanitized JSON 500 and 503 responses without stack traces."""
    prod_settings = Settings(_env_file=None, app_env="production", debug=False)
    app = create_app(prod_settings)

    fault_router = APIRouter(prefix="/_faults")

    @fault_router.get("/unhandled")
    def trigger_unhandled() -> None:
        raise RuntimeError("secret-internal-trace-detail")

    @fault_router.get("/db-down")
    def trigger_db_down() -> None:
        raise OperationalError(
            "SELECT 1", {}, Exception("connection to postgres://u:secret@host failed")
        )

    app.include_router(fault_router)

    with TestClient(app, raise_server_exceptions=False) as client:
        unhandled = client.get("/_faults/unhandled")
        assert unhandled.status_code == 500
        assert unhandled.json() == {"detail": "Internal server error."}
        assert "secret-internal-trace-detail" not in unhandled.text

        db_down = client.get("/_faults/db-down")
        assert db_down.status_code == 503
        assert db_down.json() == {"detail": "Database service temporarily unavailable."}
        assert "secret" not in db_down.text
