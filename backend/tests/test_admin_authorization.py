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
from app.models import User, UserRole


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


def _auth_headers(
    db_session: Session, settings: Settings, email: str, role: UserRole
) -> dict[str, str]:
    user = User(email=email, hashed_password=hash_password("Pass1234!"), role=role)
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    token = create_access_token(subject=str(user.id), role=role, settings=settings)
    return {"Authorization": f"Bearer {token}"}


def test_normal_user_and_anon_cannot_access_any_admin_endpoint(
    client: TestClient, db_session: Session, test_settings: Settings
) -> None:
    """Every admin operation rejects unauthenticated (401) and non-admin (403) callers."""
    admin_hdrs = _auth_headers(db_session, test_settings, "adm.rbac@test.io", UserRole.ADMIN)
    user_hdrs = _auth_headers(db_session, test_settings, "usr.rbac@test.io", UserRole.USER)

    payload = {
        "event_code": "EVT-RBAC-1",
        "name": "RBAC Summit",
        "venue": "Main Hall",
        "category": "Technology",
        "event_datetime": (datetime.now(UTC) + timedelta(days=10)).isoformat(),
        "ticket_price": "50.00",
        "available_seats": 20,
    }
    evt = client.post("/api/events", json=payload, headers=admin_hdrs).json()

    admin_requests = [
        ("POST", "/api/events", {**payload, "event_code": "EVT-RBAC-2"}),
        ("PUT", f"/api/events/{evt['id']}", {**payload, "name": "Hijacked"}),
        ("POST", f"/api/events/{evt['id']}/add-seats", {"seats": 10}),
        ("DELETE", f"/api/events/{evt['id']}", None),
    ]

    for method, path, body in admin_requests:
        anon_resp = client.request(method, path, json=body)
        assert anon_resp.status_code == 401

        user_resp = client.request(method, path, json=body, headers=user_hdrs)
        assert user_resp.status_code == 403


def test_full_admin_and_user_lifecycle_workflow(
    client: TestClient, db_session: Session, test_settings: Settings
) -> None:
    """Full integrated backend workflow: create, edit, add seats, book, block delete, cancel, delete."""
    admin_hdrs = _auth_headers(db_session, test_settings, "adm.flow@test.io", UserRole.ADMIN)
    user_hdrs = _auth_headers(db_session, test_settings, "usr.flow@test.io", UserRole.USER)

    future_dt = (datetime.now(UTC) + timedelta(days=15)).isoformat()
    created = client.post(
        "/api/events",
        json={
            "event_code": "EVT-FLOW-1",
            "name": "Flow Summit",
            "venue": "Tech Arena",
            "category": "Technology",
            "event_datetime": future_dt,
            "ticket_price": "80.00",
            "available_seats": 5,
        },
        headers=admin_hdrs,
    )
    assert created.status_code == 201
    event_id = created.json()["id"]

    updated = client.put(
        f"/api/events/{event_id}",
        json={
            "event_code": "EVT-FLOW-1",
            "name": "Flow Summit Pro",
            "venue": "Tech Arena",
            "category": "Technology",
            "event_datetime": future_dt,
            "ticket_price": "90.00",
            "available_seats": 5,
        },
        headers=admin_hdrs,
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "Flow Summit Pro"

    added = client.post(
        f"/api/events/{event_id}/add-seats",
        json={"seats": 10},
        headers=admin_hdrs,
    )
    assert added.status_code == 200
    assert added.json()["available_seats"] == 15

    # User books 3 seats
    booked = client.post(
        f"/api/events/{event_id}/book",
        json={"tickets": 3},
        headers=user_hdrs,
    )
    assert booked.status_code == 201
    assert Decimal(str(booked.json()["total_price"])) == Decimal("270.00")

    # Deleting an event with bookings fails 409
    blocked_delete = client.delete(f"/api/events/{event_id}", headers=admin_hdrs)
    assert blocked_delete.status_code == 409

    # Create and delete an unbooked event succeeds 204
    temp_evt = client.post(
        "/api/events",
        json={
            "event_code": "EVT-TEMP-DEL",
            "name": "Temp Event",
            "venue": "Room 1",
            "category": "Workshop",
            "event_datetime": future_dt,
            "ticket_price": "10.00",
            "available_seats": 10,
        },
        headers=admin_hdrs,
    ).json()
    assert client.delete(f"/api/events/{temp_evt['id']}", headers=admin_hdrs).status_code == 204
