from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, get_settings
from app.core.security import create_access_token, hash_password
from app.db.session import Base, get_db
from app.main import create_app
from app.models import Booking, Event, User, UserRole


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
        email="admin@eventhub.test",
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
        email="member@eventhub.test",
        hashed_password=hash_password("MemberPass123!"),
        role=UserRole.USER,
    )
    db_session.add(member)
    db_session.commit()
    db_session.refresh(member)
    token = create_access_token(subject=str(member.id), role=member.role, settings=test_settings)
    return {"Authorization": f"Bearer {token}"}


def _future_iso(days: int = 10) -> str:
    return (datetime.now(UTC) + timedelta(days=days)).isoformat()


def _valid_event_payload(**overrides) -> dict:
    base = {
        "event_code": "EVT-2026-100",
        "name": "Cloud Native Summit",
        "venue": "Convention Center Hall A",
        "category": "Technology",
        "event_datetime": _future_iso(14),
        "ticket_price": "79.50",
        "available_seats": 250,
    }
    base.update(overrides)
    return base


def test_create_event_admin_success(client: TestClient, admin_headers: dict[str, str]) -> None:
    """POST /api/events creates an event when requested by an admin."""
    response = client.post("/api/events", json=_valid_event_payload(), headers=admin_headers)

    assert response.status_code == 201
    data = response.json()
    assert data["event_code"] == "EVT-2026-100"
    assert data["name"] == "Cloud Native Summit"
    assert data["category"] == "Technology"
    assert Decimal(str(data["ticket_price"])) == Decimal("79.50")
    assert data["available_seats"] == 250
    assert "id" in data


def test_create_event_requires_admin_permissions(
    client: TestClient, user_headers: dict[str, str]
) -> None:
    """Regular users (403) and anonymous callers (401) cannot create events."""
    unauth = client.post("/api/events", json=_valid_event_payload())
    assert unauth.status_code == 401

    forbidden = client.post("/api/events", json=_valid_event_payload(), headers=user_headers)
    assert forbidden.status_code == 403


def test_create_event_duplicate_code_returns_conflict(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    """Duplicate event_code (even with different case/whitespace) returns 409 Conflict."""
    first = client.post(
        "/api/events",
        json=_valid_event_payload(event_code="EVT-DUP-01"),
        headers=admin_headers,
    )
    assert first.status_code == 201

    dup = client.post(
        "/api/events",
        json=_valid_event_payload(event_code=" evt-dup-01 "),
        headers=admin_headers,
    )
    assert dup.status_code == 409
    assert "event code" in dup.json()["detail"].lower()


@pytest.mark.parametrize(
    "bad_fields",
    [
        {"event_code": "   "},
        {"category": "   "},
        {"name": ""},
        {"venue": "  "},
        {"event_datetime": (datetime.now(UTC) - timedelta(days=1)).isoformat()},
        {"ticket_price": "-5.00"},
        {"available_seats": -1},
    ],
)
def test_create_event_rejects_invalid_inputs(
    client: TestClient, admin_headers: dict[str, str], bad_fields: dict
) -> None:
    """Invalid event_code, category, past date, price, or seats return 422."""
    response = client.post(
        "/api/events",
        json=_valid_event_payload(**bad_fields),
        headers=admin_headers,
    )
    assert response.status_code == 422


def test_get_upcoming_events_excludes_past_and_orders_chronologically(
    client: TestClient, db_session: Session
) -> None:
    """GET /api/events returns only upcoming events sorted ascending by event_datetime."""
    now = datetime.now(UTC)
    past_evt = Event(
        event_code="EVT-PAST-1",
        name="Past Concert",
        venue="Old Hall",
        category="Music",
        event_datetime=now - timedelta(days=2),
        ticket_price=Decimal("30.00"),
        available_seats=50,
    )
    later_evt = Event(
        event_code="EVT-LATER-2",
        name="Later Tech Expo",
        venue="Expo Center",
        category="Technology",
        event_datetime=now + timedelta(days=20),
        ticket_price=Decimal("100.00"),
        available_seats=200,
    )
    sooner_evt = Event(
        event_code="EVT-SOON-1",
        name="Sooner Jazz Night",
        venue="Blue Note",
        category="Music",
        event_datetime=now + timedelta(days=3),
        ticket_price=Decimal("45.00"),
        available_seats=80,
    )
    db_session.add_all([past_evt, later_evt, sooner_evt])
    db_session.commit()

    response = client.get("/api/events")
    assert response.status_code == 200
    items = response.json()
    assert [item["event_code"] for item in items] == ["EVT-SOON-1", "EVT-LATER-2"]

    music_only = client.get("/api/events", params={"category": "music"})
    assert music_only.status_code == 200
    assert [item["event_code"] for item in music_only.json()] == ["EVT-SOON-1"]


def test_update_event_admin_success_and_same_code_allowed(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    """PUT /api/events/{id} updates fields and allows keeping the same event_code."""
    created = client.post(
        "/api/events",
        json=_valid_event_payload(event_code="EVT-UPD-1"),
        headers=admin_headers,
    ).json()

    updated_payload = _valid_event_payload(
        event_code="EVT-UPD-1",
        name="Updated Cloud Summit",
        venue="Main Stadium",
        category="Conference",
        event_datetime=_future_iso(30),
        ticket_price="120.00",
        available_seats=500,
    )
    response = client.put(
        f"/api/events/{created['id']}",
        json=updated_payload,
        headers=admin_headers,
    )
    assert response.status_code == 200
    data = response.json()
    assert data["name"] == "Updated Cloud Summit"
    assert data["venue"] == "Main Stadium"
    assert data["category"] == "Conference"
    assert data["available_seats"] == 500


def test_update_event_validates_uniqueness_missing_inputs_and_permissions(
    client: TestClient, admin_headers: dict[str, str], user_headers: dict[str, str]
) -> None:
    """PUT /api/events/{id} enforces admin role, 404, unique event_code, and field checks."""
    evt1 = client.post(
        "/api/events",
        json=_valid_event_payload(event_code="EVT-A"),
        headers=admin_headers,
    ).json()
    evt2 = client.post(
        "/api/events",
        json=_valid_event_payload(event_code="EVT-B"),
        headers=admin_headers,
    ).json()

    # Permissions
    assert client.put(f"/api/events/{evt1['id']}", json=_valid_event_payload()).status_code == 401
    assert (
        client.put(
            f"/api/events/{evt1['id']}",
            json=_valid_event_payload(),
            headers=user_headers,
        ).status_code
        == 403
    )

    # Missing event -> 404
    assert (
        client.put(
            "/api/events/999999",
            json=_valid_event_payload(event_code="EVT-MISSING"),
            headers=admin_headers,
        ).status_code
        == 404
    )

    # Duplicate event_code against another event -> 409
    dup = client.put(
        f"/api/events/{evt2['id']}",
        json=_valid_event_payload(event_code="evt-a"),
        headers=admin_headers,
    )
    assert dup.status_code == 409

    # Invalid past date -> 422
    invalid = client.put(
        f"/api/events/{evt2['id']}",
        json=_valid_event_payload(
            event_code="EVT-B",
            event_datetime=(datetime.now(UTC) - timedelta(hours=2)).isoformat(),
        ),
        headers=admin_headers,
    )
    assert invalid.status_code == 422


def test_delete_event_admin_success_permissions_missing_and_conflict(
    client: TestClient,
    db_session: Session,
    admin_headers: dict[str, str],
    user_headers: dict[str, str],
) -> None:
    """DELETE /api/events/{id} requires admin, returns 404 if missing, 409 if booked, 204 if deleted."""
    evt = client.post(
        "/api/events",
        json=_valid_event_payload(event_code="EVT-DEL-1"),
        headers=admin_headers,
    ).json()

    # Unauthenticated & regular user blocked
    assert client.delete(f"/api/events/{evt['id']}").status_code == 401
    assert client.delete(f"/api/events/{evt['id']}", headers=user_headers).status_code == 403

    # Missing event -> 404
    assert client.delete("/api/events/999999", headers=admin_headers).status_code == 404

    # Delete succeeds -> 204 and no longer listed
    deleted = client.delete(f"/api/events/{evt['id']}", headers=admin_headers)
    assert deleted.status_code == 204
    assert client.get("/api/events").json() == []

    # Event with an existing booking cannot be deleted -> 409
    booked_evt = client.post(
        "/api/events",
        json=_valid_event_payload(event_code="EVT-BOOKED-1"),
        headers=admin_headers,
    ).json()
    member = db_session.query(User).filter_by(email="member@eventhub.test").one()
    db_session.add(
        Booking(
            user_id=member.id,
            event_id=booked_evt["id"],
            tickets=1,
            total_price=Decimal("79.50"),
        )
    )
    db_session.commit()

    conflict = client.delete(f"/api/events/{booked_evt['id']}", headers=admin_headers)
    assert conflict.status_code == 409


def test_event_edge_cases_free_event_naive_datetime_and_decimal_precision(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    """Free events (0.00 price) and naive future ISO datetimes work; >2 decimal prices fail 422."""
    naive_future = (datetime.now(UTC) + timedelta(days=5)).replace(tzinfo=None).isoformat()
    free_evt = client.post(
        "/api/events",
        json=_valid_event_payload(
            event_code="evt-free-1",
            event_datetime=naive_future,
            ticket_price="0.00",
            available_seats=0,
        ),
        headers=admin_headers,
    )
    assert free_evt.status_code == 201
    assert free_evt.json()["event_code"] == "EVT-FREE-1"

    bad_precision = client.post(
        "/api/events",
        json=_valid_event_payload(event_code="EVT-BAD-DEC", ticket_price="12.345"),
        headers=admin_headers,
    )
    assert bad_precision.status_code == 422


def test_get_event_by_id_returns_event_or_404(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    """GET /api/events/{id} returns event details or 404 for nonexistent IDs."""
    created = client.post(
        "/api/events",
        json=_valid_event_payload(event_code="EVT-DETAIL-1"),
        headers=admin_headers,
    ).json()

    detail = client.get(f"/api/events/{created['id']}")
    assert detail.status_code == 200
    assert detail.json()["event_code"] == "EVT-DETAIL-1"

    assert client.get("/api/events/999999").status_code == 404
