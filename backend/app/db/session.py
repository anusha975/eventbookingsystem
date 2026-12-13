from collections.abc import Generator
from contextlib import contextmanager
from functools import lru_cache
from typing import Literal

from sqlalchemy import Engine, MetaData, create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import Settings, get_settings

DatabaseStatus = Literal["connected", "disconnected", "not_configured"]

NAMING_CONVENTION: dict[str, str] = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Base class for SQLAlchemy ORM models with deterministic constraint names."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)


def create_db_engine(database_url: str) -> Engine:
    """Create a SQLAlchemy engine configured for PostgreSQL connectivity."""
    return create_engine(database_url, pool_pre_ping=True)


@lru_cache(maxsize=4)
def get_cached_engine(database_url: str) -> Engine:
    """Return a cached SQLAlchemy engine per database URL for request sessions."""
    return create_db_engine(database_url)


def get_session_factory(database_url: str) -> sessionmaker[Session]:
    """Build a SQLAlchemy session factory bound to a cached engine."""
    engine = get_cached_engine(database_url)
    return sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> Generator[Session, None, None]:
    """Yield a FastAPI-managed database session if PostgreSQL is configured."""
    settings = get_settings()
    database_url = settings.get_database_url()
    if not database_url:
        raise RuntimeError("PostgreSQL connection is not configured in environment variables.")

    session_factory = get_session_factory(database_url)
    db = session_factory()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def session_scope(database_url: str) -> Generator[Session, None, None]:
    """Provide a transactional database session scope for scripts and background tasks."""
    session_factory = get_session_factory(database_url)
    session = session_factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def release_read_transaction(db: Session) -> None:
    """Close any implicit read transaction before starting an atomic write."""
    if db.in_transaction():
        db.rollback()


def check_database_health(settings: Settings) -> DatabaseStatus:
    """Verify PostgreSQL connectivity using a lightweight SELECT 1 query."""
    database_url = settings.get_database_url()
    if not database_url:
        return "not_configured"

    engine: Engine | None = None
    try:
        engine = create_db_engine(database_url)
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return "connected"
    except SQLAlchemyError:
        return "disconnected"
    finally:
        if engine is not None:
            engine.dispose()
