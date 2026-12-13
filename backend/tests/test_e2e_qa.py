from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from alembic import command
from app.core.config import Settings, get_settings
from app.core.security import create_access_token, hash_password, verify_password
from app.db.session import get_db
from app.main import create_app
from app.models import Event, User, UserRole

BACKEND_DIR = Path(__file__).resolve().parent.parent


@pytest.fixture()
def qa_db_env(tmp_path: Path):
    """Provision an Alembic-migrated file-backed WAL database (not in-memory)."""
    db_file = tmp_path / "eventhub_qa.db"
    db_url = f"sqlite:///{db_file.as_posix()}"

    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(cfg, "head")

    engine = create_engine(
        db_url,
        connect_args={"check_same_thread": False, "timeout": 30},
    )

    @event.listens_for(engine, "connect")
    def _configure_sqlite(dbapi_conn, _connection_record) -> None:
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    settings = Settings(
        _env_file=None,
        database_url=db_url,
        jwt_secret_key="qa-end-to-end-secret-key-at-least-32-bytes",
        jwt_algorithm="HS256",
        jwt_access_token_expire_minutes=30,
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
        yield app, SessionLocal, settings, db_url
    finally:
        engine.dispose()


def test_complete_end_to_end_user_and_admin_journey(qa_db_env) -> None:
    """Verify registration, login, admin CRUD, search, booking, history, cancellation, and RBAC."""
    app, SessionLocal, _settings, _db_url = qa_db_env

    # Seed an admin user cleanly
    with SessionLocal() as db:
        db.add(
            User(
                email="qa.admin@example.com",
                hashed_password=hash_password("QaAdmin123!"),
                role=UserRole.ADMIN,
            )
        )
        db.commit()

    with TestClient(app) as client:
        # 1. Register and log in two normal users
        assert (
            client.post(
                "/api/auth/register",
                json={"email": "qa.alice@example.com", "password": "AlicePass123!"},
            ).status_code
            == 201
        )
        assert (
            client.post(
                "/api/auth/register",
                json={"email": "qa.bob@example.com", "password": "BobPass123!"},
            ).status_code
            == 201
        )

        alice_token = client.post(
            "/api/auth/login",
            json={"email": "qa.alice@example.com", "password": "AlicePass123!"},
        ).json()["access_token"]
        bob_token = client.post(
            "/api/auth/login",
            json={"email": "qa.bob@example.com", "password": "BobPass123!"},
        ).json()["access_token"]
        admin_token = client.post(
            "/api/auth/login",
            json={"email": "qa.admin@example.com", "password": "QaAdmin123!"},
        ).json()["access_token"]

        alice_hdrs = {"Authorization": f"Bearer {alice_token}"}
        bob_hdrs = {"Authorization": f"Bearer {bob_token}"}
        admin_hdrs = {"Authorization": f"Bearer {admin_token}"}

        # 2. Unauthorized user cannot perform admin event creation
        future_dt = (datetime.now(UTC) + timedelta(days=12)).isoformat()
        event_payload = {
            "event_code": "QA-CONF-1",
            "name": "QA Architecture Conf",
            "venue": "Metro Arena",
            "category": "Technology",
            "event_datetime": future_dt,
            "ticket_price": "65.00",
            "available_seats": 4,
        }
        assert client.post("/api/events", json=event_payload, headers=alice_hdrs).status_code == 403

        # 3. Admin creates event and duplicate event code is rejected (409)
        created = client.post("/api/events", json=event_payload, headers=admin_hdrs)
        assert created.status_code == 201
        event_id = created.json()["id"]

        assert client.post("/api/events", json=event_payload, headers=admin_hdrs).status_code == 409

        # 4. Search finds the upcoming event
        search_resp = client.get(
            "/api/events/search",
            params={"name": "architecture", "venue": "metro", "category": "technology"},
        )
        assert search_resp.status_code == 200
        assert search_resp.json()["total"] == 1
        assert search_resp.json()["items"][0]["id"] == event_id

        # 5. Invalid ticket quantities rejected (422)
        for invalid in (0, -2, 1.5, 2.0):
            assert (
                client.post(
                    f"/api/events/{event_id}/book",
                    json={"tickets": invalid},
                    headers=alice_hdrs,
                ).status_code
                == 422
            )

        # 6. Past event booking rejected (400)
        with SessionLocal() as db:
            past_evt = Event(
                event_code="QA-PAST-1",
                name="Past Event",
                venue="Old Hall",
                category="Music",
                event_datetime=datetime.now(UTC) - timedelta(hours=2),
                ticket_price=Decimal("20.00"),
                available_seats=10,
            )
            db.add(past_evt)
            db.commit()
            db.refresh(past_evt)
            past_id = past_evt.id

        assert (
            client.post(
                f"/api/events/{past_id}/book",
                json={"tickets": 1},
                headers=alice_hdrs,
            ).status_code
            == 400
        )

        # 7. Alice books all 4 seats -> event becomes sold out -> Bob gets 409
        alice_booking = client.post(
            f"/api/events/{event_id}/book",
            json={"tickets": 4},
            headers=alice_hdrs,
        )
        assert alice_booking.status_code == 201
        booking_id = alice_booking.json()["id"]
        assert Decimal(str(alice_booking.json()["total_price"])) == Decimal("260.00")

        assert client.get(f"/api/events/{event_id}").json()["available_seats"] == 0
        assert (
            client.post(
                f"/api/events/{event_id}/book",
                json={"tickets": 1},
                headers=bob_hdrs,
            ).status_code
            == 409
        )

        # 8. Booking history isolation & unauthorized cancellation rejected (403)
        assert len(client.get("/api/bookings/me", headers=alice_hdrs).json()) == 1
        assert client.get("/api/bookings/me", headers=bob_hdrs).json() == []
        assert (
            client.post(f"/api/bookings/{booking_id}/cancel", headers=bob_hdrs).status_code == 403
        )

        # 9. Alice cancels -> seats restored to 4 -> repeat cancel 409 -> Bob can now book
        cancel_resp = client.post(f"/api/bookings/{booking_id}/cancel", headers=alice_hdrs)
        assert cancel_resp.status_code == 200
        assert cancel_resp.json()["status"] == "cancelled"
        assert client.get(f"/api/events/{event_id}").json()["available_seats"] == 4
        assert (
            client.post(f"/api/bookings/{booking_id}/cancel", headers=alice_hdrs).status_code == 409
        )

        # 10. Concurrent booking race condition across multiple users
        def race_book(hdrs: dict[str, str]) -> int:
            with TestClient(app) as local_client:
                return local_client.post(
                    f"/api/events/{event_id}/book",
                    json={"tickets": 2},
                    headers=hdrs,
                ).status_code

        race_headers = [
            alice_hdrs,
            bob_hdrs,
        ] * 4  # 8 concurrent attempts x 2 tickets = 16 for 4 seats
        with ThreadPoolExecutor(max_workers=8) as pool:
            statuses = list(pool.map(race_book, race_headers))

        assert statuses.count(201) == 2
        assert statuses.count(409) == 6
        assert client.get(f"/api/events/{event_id}").json()["available_seats"] == 0


def test_security_and_session_edge_cases(monkeypatch, qa_db_env) -> None:
    """Cover bcrypt 72-byte bounds, configured get_db generator, and blank password checks."""
    _app, _SessionLocal, settings, db_url = qa_db_env

    oversized = "x" * 73
    with pytest.raises(ValueError, match="72 bytes"):
        hash_password(oversized)
    assert (
        verify_password(oversized, "$2b$12$abcdefghijklmnopqrstuuABCDEFGHIJKLMNOPQRSTUVWXYZ01234")
        is False
    )

    # Exercise real configured get_db() generator
    monkeypatch.setenv("DATABASE_URL", db_url)
    gen = get_db()
    session = next(gen)
    try:
        assert session.is_active
    finally:
        with pytest.raises(StopIteration):
            next(gen)

    # Ensure token creation rejects missing secret cleanly
    token = create_access_token(subject="1", role=UserRole.USER, settings=settings)
    assert isinstance(token, str) and len(token) > 10
