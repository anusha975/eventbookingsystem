import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from alembic import command
from app.core.config import Settings, get_settings
from app.core.security import hash_password
from app.db.session import get_db
from app.main import create_app
from app.models import Event, User, UserRole

TEST_POSTGRES_URL = os.environ.get("TEST_POSTGRES_URL")
BACKEND_DIR = Path(__file__).resolve().parent.parent

pytestmark = pytest.mark.skipif(
    not TEST_POSTGRES_URL,
    reason="TEST_POSTGRES_URL not set; skipping live PostgreSQL integration test.",
)


def test_full_workflow_against_real_postgresql() -> None:
    """Run Alembic migrations, /health, auth, admin CRUD, search, booking, cancel, and concurrency on PostgreSQL."""
    assert TEST_POSTGRES_URL is not None
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", TEST_POSTGRES_URL)

    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")

    engine = create_engine(TEST_POSTGRES_URL, pool_pre_ping=True)
    SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    settings = Settings(
        _env_file=None,
        database_url=TEST_POSTGRES_URL,
        jwt_secret_key="pg-integration-test-secret-key-at-least-32-bytes",
    )

    def override_get_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app = create_app(settings)
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = lambda: settings

    try:
        with SessionLocal() as db:
            db.add(
                User(
                    email="pg.admin@example.com",
                    hashed_password=hash_password("PgAdminPass123!"),
                    role=UserRole.ADMIN,
                )
            )
            db.commit()

        with TestClient(app) as client:
            health = client.get("/health")
            assert health.status_code == 200
            assert health.json()["database"] == "connected"

            admin_token = client.post(
                "/api/auth/login",
                json={"email": "pg.admin@example.com", "password": "PgAdminPass123!"},
            ).json()["access_token"]
            admin_hdrs = {"Authorization": f"Bearer {admin_token}"}

            assert (
                client.post(
                    "/api/auth/register",
                    json={"email": "pg.user@example.com", "password": "PgUserPass123!"},
                ).status_code
                == 201
            )
            user_token = client.post(
                "/api/auth/login",
                json={"email": "pg.user@example.com", "password": "PgUserPass123!"},
            ).json()["access_token"]
            user_hdrs = {"Authorization": f"Bearer {user_token}"}

            future_dt = (datetime.now(UTC) + timedelta(days=10)).isoformat()
            event_payload = {
                "event_code": "PG-EVT-1",
                "name": "PostgreSQL Live Concert",
                "venue": "PG Arena",
                "category": "Music",
                "event_datetime": future_dt,
                "ticket_price": "50.00",
                "available_seats": 3,
            }

            # Unauthorized user cannot create events
            assert (
                client.post("/api/events", json=event_payload, headers=user_hdrs).status_code == 403
            )

            created = client.post("/api/events", json=event_payload, headers=admin_hdrs)
            assert created.status_code == 201
            event_id = created.json()["id"]

            # Duplicate event code rejected
            assert (
                client.post("/api/events", json=event_payload, headers=admin_hdrs).status_code
                == 409
            )

            # Search finds event
            assert (
                client.get("/api/events/search", params={"name": "postgresql"}).json()["total"] == 1
            )

            # Add seats
            added = client.post(
                f"/api/events/{event_id}/add-seats",
                json={"seats": 2},
                headers=admin_hdrs,
            )
            assert added.status_code == 200
            assert added.json()["available_seats"] == 5

            # Book & cancel & verify seat restoration
            booked = client.post(
                f"/api/events/{event_id}/book",
                json={"tickets": 2},
                headers=user_hdrs,
            )
            assert booked.status_code == 201
            booking_id = booked.json()["id"]
            assert len(client.get("/api/bookings/me", headers=user_hdrs).json()) == 1

            cancelled = client.post(f"/api/bookings/{booking_id}/cancel", headers=user_hdrs)
            assert cancelled.status_code == 200
            assert client.get(f"/api/events/{event_id}").json()["available_seats"] == 5

            # Past event cannot be booked
            with SessionLocal() as db:
                past = Event(
                    event_code="PG-PAST-1",
                    name="PG Past",
                    venue="Old PG",
                    category="Music",
                    event_datetime=datetime.now(UTC) - timedelta(hours=1),
                    ticket_price=Decimal("10.00"),
                    available_seats=5,
                )
                db.add(past)
                db.commit()
                db.refresh(past)
                past_id = past.id
            assert (
                client.post(
                    f"/api/events/{past_id}/book",
                    json={"tickets": 1},
                    headers=user_hdrs,
                ).status_code
                == 400
            )

            # Concurrent booking race test on PostgreSQL
            def attempt(_i: int) -> int:
                with TestClient(app) as c:
                    return c.post(
                        f"/api/events/{event_id}/book",
                        json={"tickets": 2},
                        headers=user_hdrs,
                    ).status_code

            with ThreadPoolExecutor(max_workers=6) as pool:
                codes = list(pool.map(attempt, range(6)))

            assert codes.count(201) == 2
            assert codes.count(409) == 4

            with engine.connect() as conn:
                remaining = conn.execute(
                    text("SELECT available_seats FROM events WHERE id = :id"),
                    {"id": event_id},
                ).scalar_one()
                assert remaining == 1
    finally:
        engine.dispose()
        command.downgrade(cfg, "base")
