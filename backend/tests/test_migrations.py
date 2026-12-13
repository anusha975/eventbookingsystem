from pathlib import Path

from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect

from alembic import command
from app.db.base import Base

BACKEND_DIR = Path(__file__).resolve().parent.parent


def _make_alembic_config(db_url: str) -> Config:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    config.set_main_option("sqlalchemy.url", db_url)
    return config


def test_alembic_upgrade_and_downgrade_roundtrip(tmp_path: Path, monkeypatch) -> None:
    """Alembic upgrade head creates users, events, bookings; downgrade base removes them."""
    db_file = tmp_path / "alembic_test.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", db_url)

    cfg = _make_alembic_config(db_url)
    command.upgrade(cfg, "head")

    engine = create_engine(db_url)
    try:
        tables = set(inspect(engine).get_table_names())
        assert {"users", "events", "bookings", "alembic_version"}.issubset(tables)
    finally:
        engine.dispose()

    command.downgrade(cfg, "base")

    engine = create_engine(db_url)
    try:
        tables = set(inspect(engine).get_table_names())
        assert "users" not in tables
        assert "events" not in tables
        assert "bookings" not in tables
    finally:
        engine.dispose()


def test_alembic_offline_postgresql_sql_generation(monkeypatch) -> None:
    """Alembic should compile valid PostgreSQL DDL offline without a live server."""
    pg_url = "postgresql+psycopg://user:pass@localhost:5432/eventhub"
    monkeypatch.setenv("DATABASE_URL", pg_url)

    cfg = _make_alembic_config(pg_url)
    # Runs offline SQL generation to verify PostgreSQL dialect compatibility
    command.upgrade(cfg, "head", sql=True)


def test_alembic_migration_matches_sqlalchemy_metadata(tmp_path: Path, monkeypatch) -> None:
    """Migrated schema should match ORM Base.metadata with zero autogenerate diffs."""
    db_file = tmp_path / "parity_test.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", db_url)

    cfg = _make_alembic_config(db_url)
    command.upgrade(cfg, "head")

    engine = create_engine(db_url)
    try:
        with engine.connect() as conn:
            mc = MigrationContext.configure(conn)
            diff = compare_metadata(mc, Base.metadata)
            assert diff == []
    finally:
        engine.dispose()
