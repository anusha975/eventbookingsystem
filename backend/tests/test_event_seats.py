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
from app.models import Event, User, UserRole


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
def admin_headers(db_session: Session, test_settings: Settings) -> dict[str, str]:
    admin = User(
        email="seats.admin@eventhub.test",
        hashed_password=hash_password("AdminPass123!"),
        role=UserRole.ADMIN,
    )
    db_session.add(admin)
    db_session.commit()
    db_session.refresh(admin)
    token = create_access_token(subject=str(admin.id), role=admin.role, settings=test_settings)
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def user_headers(db_session: Session, test_settings: Settings) -> dict[str, str]:
    member = User(
        email="seats.user@eventhub.test",
        hashed_password=hash_password("UserPass123!"),
        role=UserRole.USER,
    )
    db_session.add(member)
    db_session.commit()
    db_session.refresh(member)
    token = create_access_token(subject=str(member.id), role=member.role, settings=test_settings)
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def target_event(db_session: Session) -> Event:
    evt = Event(
        event_code="EVT-SEATS-1",
        name="Arena Rock Night",
        venue="National Arena",
        category="Music",
        event_datetime=datetime.now(UTC) + timedelta(days=10),
        ticket_price=Decimal("60.00"),
        available_seats=25,
    )
    db_session.add(evt)
    db_session.commit()
    db_session.refresh(evt)
    return evt


def test_add_seats_admin_success_returns_updated_event(
    client: TestClient,
    db_session: Session,
    admin_headers: dict[str, str],
    target_event: Event,
) -> None:
    """POST /api/events/{id}/add-seats increments seats atomically and returns updated event."""
    resp = client.post(
        f"/api/events/{target_event.id}/add-seats",
        json={"seats": 50},
        headers=admin_headers,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["id"] == target_event.id
    assert data["event_code"] == "EVT-SEATS-1"
    assert data["available_seats"] == 75

    db_session.refresh(target_event)
    assert target_event.available_seats == 75


def test_add_seats_requires_admin_permissions(
    client: TestClient,
    db_session: Session,
    user_headers: dict[str, str],
    target_event: Event,
) -> None:
    """Unauthenticated callers (401) and non-admin users (403) cannot add seats."""
    unauth = client.post(
        f"/api/events/{target_event.id}/add-seats",
        json={"seats": 10},
    )
    assert unauth.status_code == 401

    forbidden = client.post(
        f"/api/events/{target_event.id}/add-seats",
        json={"seats": 10},
        headers=user_headers,
    )
    assert forbidden.status_code == 403

    db_session.refresh(target_event)
    assert target_event.available_seats == 25


@pytest.mark.parametrize(
    "payload",
    [
        {"seats": 0},
        {"seats": -10},
        {"seats": 12.5},
        {"seats": 10.0},
        {"seats": True},
        {"seats": "fifty"},
        {"seats": 2_147_483_648},
        {},
    ],
)
def test_add_seats_rejects_invalid_seat_values(
    client: TestClient,
    db_session: Session,
    admin_headers: dict[str, str],
    target_event: Event,
    payload: dict,
) -> None:
    """Zero, negative, decimal, boolean, non-numeric, missing, or overflow seats fail 422."""
    resp = client.post(
        f"/api/events/{target_event.id}/add-seats",
        json=payload,
        headers=admin_headers,
    )
    assert resp.status_code == 422

    db_session.refresh(target_event)
    assert target_event.available_seats == 25


def test_add_seats_nonexistent_event_returns_404(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    """Adding seats to a missing event returns 404 Not Found."""
    resp = client.post(
        "/api/events/999999/add-seats",
        json={"seats": 50},
        headers=admin_headers,
    )
    assert resp.status_code == 404


def test_add_seats_rolls_back_on_commit_failure(
    client: TestClient,
    db_session: Session,
    admin_headers: dict[str, str],
    target_event: Event,
    monkeypatch,
) -> None:
    """If commit fails, seat addition is rolled back cleanly."""
    original_commit = db_session.commit

    def failing_commit():
        raise IntegrityError("forced failure", params=None, orig=Exception("forced"))

    monkeypatch.setattr(db_session, "commit", failing_commit)

    with pytest.raises(IntegrityError):
        client.post(
            f"/api/events/{target_event.id}/add-seats",
            json={"seats": 20},
            headers=admin_headers,
        )

    monkeypatch.setattr(db_session, "commit", original_commit)
    db_session.expire_all()
    stored = db_session.query(Event).filter_by(id=target_event.id).one()
    assert stored.available_seats == 25


def test_concurrent_add_seats_has_no_lost_updates(tmp_path: Path, test_settings: Settings) -> None:
    """Concurrent add-seats requests sum accurately with zero lost updates."""
    db_file = tmp_path / "concurrent_add_seats.db"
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
        admin = User(
            email="race.admin@eventhub.test",
            hashed_password=hash_password("RaceAdmin123!"),
            role=UserRole.ADMIN,
        )
        evt = Event(
            event_code="EVT-ADD-RACE",
            name="Concurrent Seats Show",
            venue="Hall B",
            category="Music",
            event_datetime=datetime.now(UTC) + timedelta(days=5),
            ticket_price=Decimal("50.00"),
            available_seats=10,
        )
        seed_db.add_all([admin, evt])
        seed_db.commit()
        seed_db.refresh(admin)
        seed_db.refresh(evt)
        admin_id, event_id = admin.id, evt.id

    headers = {
        "Authorization": f"Bearer {create_access_token(subject=str(admin_id), role=UserRole.ADMIN, settings=test_settings)}"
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

    def add_batch(_idx: int) -> int:
        with TestClient(app) as local_client:
            return local_client.post(
                f"/api/events/{event_id}/add-seats",
                json={"seats": 10},
                headers=headers,
            ).status_code

    try:
        with ThreadPoolExecutor(max_workers=5) as pool:
            statuses = list(pool.map(add_batch, range(5)))

        assert all(code == 200 for code in statuses)

        with SessionLocal() as verify_db:
            final_event = verify_db.query(Event).filter_by(id=event_id).one()
            assert final_event.available_seats == 60
    finally:
        engine.dispose()


def test_adding_seats_to_sold_out_event_allows_booking(
    client: TestClient,
    db_session: Session,
    admin_headers: dict[str, str],
    user_headers: dict[str, str],
) -> None:
    """Sold-out event replenished by admin becomes bookable again."""
    sold_out = Event(
        event_code="EVT-SOLDOUT-ADD",
        name="Sold Out Show",
        venue="Main Hall",
        category="Music",
        event_datetime=datetime.now(UTC) + timedelta(days=6),
        ticket_price=Decimal("40.00"),
        available_seats=0,
    )
    db_session.add(sold_out)
    db_session.commit()
    db_session.refresh(sold_out)

    assert (
        client.post(
            f"/api/events/{sold_out.id}/book",
            json={"tickets": 2},
            headers=user_headers,
        ).status_code
        == 409
    )

    add_resp = client.post(
        f"/api/events/{sold_out.id}/add-seats",
        json={"seats": 5},
        headers=admin_headers,
    )
    assert add_resp.status_code == 200
    assert add_resp.json()["available_seats"] == 5

    book_resp = client.post(
        f"/api/events/{sold_out.id}/book",
        json={"tickets": 2},
        headers=user_headers,
    )
    assert book_resp.status_code == 201
    db_session.refresh(sold_out)
    assert sold_out.available_seats == 3
