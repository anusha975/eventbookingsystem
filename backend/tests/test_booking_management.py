from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, get_settings
from app.core.security import create_access_token, hash_password
from app.db.session import Base, get_db
from app.main import create_app
from app.models import Booking, BookingStatus, Event, User, UserRole


@pytest.fixture()
def test_settings() -> Settings:
    return Settings(
        _env_file=None,
        jwt_secret_key="test-only-super-secret-key-at-least-32-bytes",
        jwt_algorithm="HS256",
        jwt_access_token_expire_minutes=30,
    )


@pytest.fixture()
def db_session() -> Session:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _enable_sqlite_fks(dbapi_conn, _connection_record) -> None:
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def client(db_session: Session, test_settings: Settings) -> TestClient:
    app = create_app(test_settings)
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_settings] = lambda: test_settings

    with TestClient(app) as test_client:
        yield test_client


def _create_user(db_session: Session, email: str, role: UserRole = UserRole.USER) -> User:
    user = User(
        email=email,
        hashed_password=hash_password("UserPass123!"),
        role=role,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


def _auth_headers(user: User, settings: Settings) -> dict[str, str]:
    token = create_access_token(subject=str(user.id), role=user.role, settings=settings)
    return {"Authorization": f"Bearer {token}"}


def _create_event(
    db_session: Session,
    *,
    event_code: str = "EVT-M7-001",
    offset_hours: int = 48,
    seats: int = 20,
) -> Event:
    evt = Event(
        event_code=event_code,
        name=f"Event {event_code}",
        venue="Central Hall",
        category="Music",
        event_datetime=datetime.now(UTC) + timedelta(hours=offset_hours),
        ticket_price=Decimal("40.00"),
        available_seats=seats,
    )
    db_session.add(evt)
    db_session.commit()
    db_session.refresh(evt)
    return evt


def test_list_my_bookings_requires_auth(client: TestClient) -> None:
    """GET /api/bookings/me requires authentication."""
    assert client.get("/api/bookings/me").status_code == 401


def test_list_my_bookings_returns_only_authenticated_users_bookings(
    client: TestClient, db_session: Session, test_settings: Settings
) -> None:
    """GET /api/bookings/me isolates bookings per user and includes event summaries."""
    alice = _create_user(db_session, "alice.m7@example.com")
    bob = _create_user(db_session, "bob.m7@example.com")
    evt1 = _create_event(db_session, event_code="EVT-M7-A", seats=10)
    evt2 = _create_event(db_session, event_code="EVT-M7-B", seats=10)

    alice_resp = client.post(
        f"/api/events/{evt1.id}/book",
        json={"tickets": 2},
        headers=_auth_headers(alice, test_settings),
    )
    assert alice_resp.status_code == 201

    bob_resp = client.post(
        f"/api/events/{evt2.id}/book",
        json={"tickets": 3},
        headers=_auth_headers(bob, test_settings),
    )
    assert bob_resp.status_code == 201

    my_bookings = client.get("/api/bookings/me", headers=_auth_headers(alice, test_settings))
    assert my_bookings.status_code == 200
    items = my_bookings.json()
    assert len(items) == 1
    assert items[0]["id"] == alice_resp.json()["id"]
    assert items[0]["user_id"] == alice.id
    assert items[0]["tickets"] == 2
    assert items[0]["status"] == "confirmed"
    assert items[0]["event"]["event_code"] == "EVT-M7-A"

    charlie = _create_user(db_session, "charlie.m7@example.com")
    empty_resp = client.get("/api/bookings/me", headers=_auth_headers(charlie, test_settings))
    assert empty_resp.status_code == 200
    assert empty_resp.json() == []


def test_cancel_booking_success_restores_seats_and_rejects_repeat(
    client: TestClient, db_session: Session, test_settings: Settings
) -> None:
    """Owner can cancel once before event start, restoring seats; repeat cancel returns 409."""
    alice = _create_user(db_session, "cancel.alice@example.com")
    headers = _auth_headers(alice, test_settings)
    evt = _create_event(db_session, event_code="EVT-CANCEL-1", seats=10)

    booking = client.post(f"/api/events/{evt.id}/book", json={"tickets": 3}, headers=headers).json()
    db_session.refresh(evt)
    assert evt.available_seats == 7

    cancel_resp = client.post(f"/api/bookings/{booking['id']}/cancel", headers=headers)
    assert cancel_resp.status_code == 200
    cancelled = cancel_resp.json()
    assert cancelled["id"] == booking["id"]
    assert cancelled["status"] == "cancelled"

    db_session.refresh(evt)
    assert evt.available_seats == 10

    # Repeat cancellation rejected without altering seats again
    repeat_resp = client.post(f"/api/bookings/{booking['id']}/cancel", headers=headers)
    assert repeat_resp.status_code == 409
    db_session.refresh(evt)
    assert evt.available_seats == 10


def test_cancel_booking_rejects_non_owner_including_admin(
    client: TestClient, db_session: Session, test_settings: Settings
) -> None:
    """Non-owners (including admins) cannot cancel another user's booking."""
    owner = _create_user(db_session, "owner@example.com")
    other_user = _create_user(db_session, "other@example.com")
    admin_user = _create_user(db_session, "admin.m7@example.com", role=UserRole.ADMIN)
    evt = _create_event(db_session, event_code="EVT-OWNERSHIP", seats=10)

    booking = client.post(
        f"/api/events/{evt.id}/book",
        json={"tickets": 2},
        headers=_auth_headers(owner, test_settings),
    ).json()

    # Unauthenticated -> 401
    assert client.post(f"/api/bookings/{booking['id']}/cancel").status_code == 401

    # Other regular user -> 403
    assert (
        client.post(
            f"/api/bookings/{booking['id']}/cancel",
            headers=_auth_headers(other_user, test_settings),
        ).status_code
        == 403
    )

    # Admin who is not the owner -> 403
    assert (
        client.post(
            f"/api/bookings/{booking['id']}/cancel",
            headers=_auth_headers(admin_user, test_settings),
        ).status_code
        == 403
    )

    db_session.refresh(evt)
    assert evt.available_seats == 8
    stored = db_session.query(Booking).filter_by(id=booking["id"]).one()
    assert stored.status == BookingStatus.CONFIRMED


def test_cancel_missing_booking_returns_404(
    client: TestClient, db_session: Session, test_settings: Settings
) -> None:
    """Cancelling a nonexistent booking returns 404 Not Found."""
    user = _create_user(db_session, "missing.m7@example.com")
    resp = client.post(
        "/api/bookings/999999/cancel",
        headers=_auth_headers(user, test_settings),
    )
    assert resp.status_code == 404


def test_cancel_after_event_start_is_rejected(
    client: TestClient, db_session: Session, test_settings: Settings
) -> None:
    """Cancellation after event start fails with 400 and leaves booking/seats unchanged."""
    owner = _create_user(db_session, "late.owner@example.com")
    started_evt = _create_event(
        db_session, event_code="EVT-STARTED-CANCEL", offset_hours=-1, seats=5
    )
    booking = Booking(
        user_id=owner.id,
        event_id=started_evt.id,
        tickets=2,
        total_price=Decimal("80.00"),
        status=BookingStatus.CONFIRMED,
    )
    db_session.add(booking)
    db_session.commit()
    db_session.refresh(booking)

    resp = client.post(
        f"/api/bookings/{booking.id}/cancel",
        headers=_auth_headers(owner, test_settings),
    )
    assert resp.status_code == 400

    db_session.refresh(booking)
    db_session.refresh(started_evt)
    assert booking.status == BookingStatus.CONFIRMED
    assert started_evt.available_seats == 5


def test_cancel_rolls_back_on_transaction_failure(
    client: TestClient, db_session: Session, test_settings: Settings, monkeypatch
) -> None:
    """If commit fails during cancellation, both booking status and seats roll back cleanly."""
    owner = _create_user(db_session, "tx.owner@example.com")
    headers = _auth_headers(owner, test_settings)
    evt = _create_event(db_session, event_code="EVT-CANCEL-TX", seats=10)

    booking = client.post(f"/api/events/{evt.id}/book", json={"tickets": 4}, headers=headers).json()

    original_commit = db_session.commit

    def failing_commit():
        raise IntegrityError("forced cancel failure", params=None, orig=Exception("forced"))

    monkeypatch.setattr(db_session, "commit", failing_commit)

    with pytest.raises(IntegrityError):
        client.post(f"/api/bookings/{booking['id']}/cancel", headers=headers)

    monkeypatch.setattr(db_session, "commit", original_commit)
    db_session.expire_all()
    stored_booking = db_session.query(Booking).filter_by(id=booking["id"]).one()
    stored_event = db_session.query(Event).filter_by(id=evt.id).one()
    assert stored_booking.status == BookingStatus.CONFIRMED
    assert stored_event.available_seats == 6


def test_concurrent_cancellations_restore_seats_exactly_once(
    tmp_path: Path, test_settings: Settings
) -> None:
    """Concurrent cancel requests for one booking succeed once and restore seats once."""
    db_file = tmp_path / "concurrent_cancel.db"
    engine = create_engine(
        f"sqlite:///{db_file.as_posix()}",
        connect_args={"check_same_thread": False, "timeout": 30},
    )

    @event.listens_for(engine, "connect")
    def _configure_sqlite(dbapi_conn, _connection_record) -> None:
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)

    with SessionLocal() as seed_db:
        owner = User(
            email="race.cancel@example.com",
            hashed_password=hash_password("RaceCancel123!"),
            role=UserRole.USER,
        )
        evt = Event(
            event_code="EVT-RACE-CANCEL",
            name="Race Cancel Show",
            venue="Arena",
            category="Music",
            event_datetime=datetime.now(UTC) + timedelta(days=5),
            ticket_price=Decimal("50.00"),
            available_seats=6,
        )
        seed_db.add_all([owner, evt])
        seed_db.flush()
        booking = Booking(
            user_id=owner.id,
            event_id=evt.id,
            tickets=4,
            total_price=Decimal("200.00"),
            status=BookingStatus.CONFIRMED,
        )
        seed_db.add(booking)
        seed_db.commit()
        seed_db.refresh(owner)
        seed_db.refresh(evt)
        seed_db.refresh(booking)
        owner_id, event_id, booking_id = owner.id, evt.id, booking.id

    headers = {
        "Authorization": f"Bearer {create_access_token(subject=str(owner_id), role=UserRole.USER, settings=test_settings)}"
    }
    app = create_app(test_settings)

    def override_get_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = lambda: test_settings

    def attempt_cancel(_idx: int) -> int:
        with TestClient(app) as local_client:
            return local_client.post(
                f"/api/bookings/{booking_id}/cancel",
                headers=headers,
            ).status_code

    try:
        with ThreadPoolExecutor(max_workers=5) as pool:
            statuses = list(pool.map(attempt_cancel, range(5)))

        assert statuses.count(200) == 1
        assert statuses.count(409) == 4

        with SessionLocal() as verify_db:
            final_event = verify_db.query(Event).filter_by(id=event_id).one()
            final_booking = verify_db.query(Booking).filter_by(id=booking_id).one()
            assert final_booking.status == BookingStatus.CANCELLED
            assert final_event.available_seats == 10
    finally:
        engine.dispose()


def test_cancelled_seats_become_available_for_new_bookings_and_history_reflects_status(
    client: TestClient, db_session: Session, test_settings: Settings
) -> None:
    """Restored seats can be booked by another user and /api/bookings/me reflects cancellation."""
    alice = _create_user(db_session, "e2e.alice@example.com")
    bob = _create_user(db_session, "e2e.bob@example.com")
    evt = _create_event(db_session, event_code="EVT-REBOOK-1", seats=2)

    alice_booking = client.post(
        f"/api/events/{evt.id}/book",
        json={"tickets": 2},
        headers=_auth_headers(alice, test_settings),
    ).json()

    # Sold out before cancellation
    assert (
        client.post(
            f"/api/events/{evt.id}/book",
            json={"tickets": 1},
            headers=_auth_headers(bob, test_settings),
        ).status_code
        == 409
    )

    # Alice cancels -> Bob can now book the restored 2 seats
    assert (
        client.post(
            f"/api/bookings/{alice_booking['id']}/cancel",
            headers=_auth_headers(alice, test_settings),
        ).status_code
        == 200
    )
    bob_resp = client.post(
        f"/api/events/{evt.id}/book",
        json={"tickets": 2},
        headers=_auth_headers(bob, test_settings),
    )
    assert bob_resp.status_code == 201

    alice_history = client.get(
        "/api/bookings/me", headers=_auth_headers(alice, test_settings)
    ).json()
    assert len(alice_history) == 1
    assert alice_history[0]["status"] == "cancelled"
