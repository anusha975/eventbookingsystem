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


@pytest.fixture()
def regular_user(db_session: Session) -> User:
    user = User(
        email="booker@eventhub.test",
        hashed_password=hash_password("BookerPass123!"),
        role=UserRole.USER,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture()
def user_headers(regular_user: User, test_settings: Settings) -> dict[str, str]:
    token = create_access_token(
        subject=str(regular_user.id), role=regular_user.role, settings=test_settings
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def upcoming_event(db_session: Session) -> Event:
    evt = Event(
        event_code="EVT-BOOK-100",
        name="Symphony Gala",
        venue="Symphony Hall",
        category="Music",
        event_datetime=datetime.now(UTC) + timedelta(days=7),
        ticket_price=Decimal("45.50"),
        available_seats=10,
    )
    db_session.add(evt)
    db_session.commit()
    db_session.refresh(evt)
    return evt


def test_book_requires_authentication(
    client: TestClient, upcoming_event: Event, db_session: Session
) -> None:
    """POST /api/events/{id}/book must reject unauthenticated requests with 401."""
    resp = client.post(f"/api/events/{upcoming_event.id}/book", json={"tickets": 2})
    assert resp.status_code == 401

    db_session.refresh(upcoming_event)
    assert upcoming_event.available_seats == 10


def test_book_tickets_success_calculates_price_and_decrements_seats(
    client: TestClient,
    db_session: Session,
    regular_user: User,
    user_headers: dict[str, str],
    upcoming_event: Event,
) -> None:
    """Valid booking creates confirmed booking, snapshots total_price, and decrements seats."""
    resp = client.post(
        f"/api/events/{upcoming_event.id}/book",
        json={"tickets": 2},
        headers=user_headers,
    )

    assert resp.status_code == 201
    data = resp.json()
    assert data["user_id"] == regular_user.id
    assert data["event_id"] == upcoming_event.id
    assert data["tickets"] == 2
    assert Decimal(str(data["total_price"])) == Decimal("91.00")
    assert data["status"] == "confirmed"
    assert "booking_datetime" in data

    db_session.refresh(upcoming_event)
    assert upcoming_event.available_seats == 8

    # Updating event price later must not alter historical booking total_price
    upcoming_event.ticket_price = Decimal("99.00")
    db_session.commit()
    stored = db_session.query(Booking).filter_by(id=data["id"]).one()
    assert stored.total_price == Decimal("91.00")
    assert stored.status == BookingStatus.CONFIRMED


@pytest.mark.parametrize(
    "payload",
    [
        {"tickets": 0},
        {"tickets": -2},
        {"tickets": 2.5},
        {"tickets": 2.0},
        {"tickets": True},
        {"tickets": "two"},
        {"tickets": 2_147_483_648},
    ],
)
def test_book_rejects_invalid_ticket_counts(
    client: TestClient,
    db_session: Session,
    user_headers: dict[str, str],
    upcoming_event: Event,
    payload: dict,
) -> None:
    """Zero, negative, decimal, boolean, non-numeric, or overflowing tickets return 422."""
    resp = client.post(
        f"/api/events/{upcoming_event.id}/book",
        json=payload,
        headers=user_headers,
    )
    assert resp.status_code == 422

    db_session.refresh(upcoming_event)
    assert upcoming_event.available_seats == 10


def test_book_missing_event_returns_404(client: TestClient, user_headers: dict[str, str]) -> None:
    """Booking a nonexistent event returns 404 Not Found."""
    resp = client.post(
        "/api/events/999999/book",
        json={"tickets": 1},
        headers=user_headers,
    )
    assert resp.status_code == 404


def test_book_past_event_rejected_and_seats_unchanged(
    client: TestClient,
    db_session: Session,
    user_headers: dict[str, str],
) -> None:
    """Booking an event that has already started fails with 400 without reducing seats."""
    past_event = Event(
        event_code="EVT-STARTED-1",
        name="Already Started Show",
        venue="Main Stage",
        category="Theater",
        event_datetime=datetime.now(UTC) - timedelta(minutes=5),
        ticket_price=Decimal("30.00"),
        available_seats=20,
    )
    db_session.add(past_event)
    db_session.commit()
    db_session.refresh(past_event)

    resp = client.post(
        f"/api/events/{past_event.id}/book",
        json={"tickets": 2},
        headers=user_headers,
    )
    assert resp.status_code == 400

    db_session.refresh(past_event)
    assert past_event.available_seats == 20


def test_book_insufficient_or_excessive_seats_returns_409(
    client: TestClient,
    db_session: Session,
    user_headers: dict[str, str],
    upcoming_event: Event,
) -> None:
    """Requesting more tickets than available_seats returns 409 and leaves seats intact."""
    resp = client.post(
        f"/api/events/{upcoming_event.id}/book",
        json={"tickets": 11},
        headers=user_headers,
    )
    assert resp.status_code == 409

    excessive = client.post(
        f"/api/events/{upcoming_event.id}/book",
        json={"tickets": 50000},
        headers=user_headers,
    )
    assert excessive.status_code == 409

    db_session.refresh(upcoming_event)
    assert upcoming_event.available_seats == 10
    assert db_session.query(Booking).count() == 0


def test_book_rolls_back_seats_if_booking_insert_fails(
    client: TestClient,
    db_session: Session,
    user_headers: dict[str, str],
    upcoming_event: Event,
    monkeypatch,
) -> None:
    """If persisting the Booking fails inside the transaction, available_seats is rolled back."""
    original_commit = db_session.commit

    def failing_commit():
        raise IntegrityError("forced commit failure", params=None, orig=Exception("forced"))

    monkeypatch.setattr(db_session, "commit", failing_commit)

    with pytest.raises(IntegrityError):
        client.post(
            f"/api/events/{upcoming_event.id}/book",
            json={"tickets": 4},
            headers=user_headers,
        )

    monkeypatch.setattr(db_session, "commit", original_commit)
    db_session.expire_all()
    refreshed = db_session.query(Event).filter_by(id=upcoming_event.id).one()
    assert refreshed.available_seats == 10
    assert db_session.query(Booking).count() == 0


def test_concurrent_bookings_prevent_overselling(tmp_path: Path, test_settings: Settings) -> None:
    """Concurrent booking requests never oversell available seats."""
    db_file = tmp_path / "concurrent_bookings.db"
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
        user = User(
            email="concurrent@eventhub.test",
            hashed_password=hash_password("Concurrent123!"),
            role=UserRole.USER,
        )
        evt = Event(
            event_code="EVT-RACE-1",
            name="Limited VIP Show",
            venue="Intimate Club",
            category="Music",
            event_datetime=datetime.now(UTC) + timedelta(days=5),
            ticket_price=Decimal("50.00"),
            available_seats=5,
        )
        seed_db.add_all([user, evt])
        seed_db.commit()
        seed_db.refresh(user)
        seed_db.refresh(evt)
        user_id = user.id
        event_id = evt.id

    token = create_access_token(subject=str(user_id), role=UserRole.USER, settings=test_settings)
    headers = {"Authorization": f"Bearer {token}"}

    app = create_app(test_settings)

    def override_get_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = lambda: test_settings

    def attempt_booking(_idx: int) -> int:
        with TestClient(app) as local_client:
            resp = local_client.post(
                f"/api/events/{event_id}/book",
                json={"tickets": 2},
                headers=headers,
            )
            return resp.status_code

    try:
        with ThreadPoolExecutor(max_workers=10) as pool:
            statuses = list(pool.map(attempt_booking, range(10)))

        assert statuses.count(201) == 2
        assert statuses.count(409) == 8

        with SessionLocal() as verify_db:
            final_event = verify_db.query(Event).filter_by(id=event_id).one()
            bookings = verify_db.query(Booking).filter_by(event_id=event_id).all()
            assert final_event.available_seats == 1
            assert len(bookings) == 2
            assert sum(b.tickets for b in bookings) == 4
    finally:
        engine.dispose()


def test_concurrent_single_ticket_bookings_sell_out_to_zero_without_overselling(
    tmp_path: Path, test_settings: Settings
) -> None:
    """Concurrent 1-ticket requests sell out exact remaining seats to 0 with zero oversell."""
    db_file = tmp_path / "sellout.db"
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
        user = User(
            email="sellout@eventhub.test",
            hashed_password=hash_password("Sellout123!"),
            role=UserRole.USER,
        )
        evt = Event(
            event_code="EVT-SELLOUT-1",
            name="Exact Sellout Gig",
            venue="Jazz Room",
            category="Music",
            event_datetime=datetime.now(UTC) + timedelta(days=3),
            ticket_price=Decimal("0.00"),
            available_seats=3,
        )
        seed_db.add_all([user, evt])
        seed_db.commit()
        seed_db.refresh(user)
        seed_db.refresh(evt)
        user_id, event_id = user.id, evt.id

    token = create_access_token(subject=str(user_id), role=UserRole.USER, settings=test_settings)
    headers = {"Authorization": f"Bearer {token}"}
    app = create_app(test_settings)

    def override_get_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = lambda: test_settings

    def attempt(_idx: int) -> int:
        with TestClient(app) as local_client:
            return local_client.post(
                f"/api/events/{event_id}/book",
                json={"tickets": 1},
                headers=headers,
            ).status_code

    try:
        with ThreadPoolExecutor(max_workers=6) as pool:
            statuses = list(pool.map(attempt, range(6)))

        assert statuses.count(201) == 3
        assert statuses.count(409) == 3

        with SessionLocal() as verify_db:
            final_event = verify_db.query(Event).filter_by(id=event_id).one()
            bookings = verify_db.query(Booking).filter_by(event_id=event_id).all()
            assert final_event.available_seats == 0
            assert len(bookings) == 3
            assert all(b.total_price == Decimal("0.00") for b in bookings)
    finally:
        engine.dispose()
