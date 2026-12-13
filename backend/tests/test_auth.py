from datetime import timedelta

import pytest
from fastapi import APIRouter, Depends
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.deps.auth import require_admin, require_roles, require_user
from app.core.config import Settings, get_settings
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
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

    rbac_router = APIRouter(prefix="/api/_test-rbac")

    @rbac_router.get("/admin-only")
    def admin_only_route(current_user: User = Depends(require_admin)) -> dict[str, str]:
        return {"email": current_user.email, "role": current_user.role.value}

    @rbac_router.get("/user-or-admin")
    def user_or_admin_route(current_user: User = Depends(require_user)) -> dict[str, str]:
        return {"email": current_user.email, "role": current_user.role.value}

    @rbac_router.get("/custom-admin")
    def custom_admin_route(
        current_user: User = Depends(require_roles(UserRole.ADMIN)),
    ) -> dict[str, str]:
        return {"email": current_user.email, "role": current_user.role.value}

    app.include_router(rbac_router)
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_settings] = lambda: test_settings

    with TestClient(app) as test_client:
        yield test_client


def test_settings_has_no_hardcoded_jwt_secret(monkeypatch) -> None:
    """JWT_SECRET_KEY must not be hardcoded in Settings."""
    monkeypatch.delenv("JWT_SECRET_KEY", raising=False)
    settings = Settings(_env_file=None)
    assert settings.jwt_secret_key is None


def test_password_hashing_uses_bcrypt_and_verifies() -> None:
    """hash_password must never return plaintext and must verify with bcrypt."""
    plaintext = "StrongPass123!"
    hashed = hash_password(plaintext)

    assert hashed != plaintext
    assert hashed.startswith("$2")
    assert verify_password(plaintext, hashed) is True
    assert verify_password("WrongPass123!", hashed) is False


def test_jwt_creation_and_decoding_and_expiry(test_settings: Settings) -> None:
    """JWT helpers must encode/decode claims and reject expired or missing-secret tokens."""
    token = create_access_token(
        subject="42",
        role=UserRole.USER,
        settings=test_settings,
    )
    payload = decode_access_token(token, settings=test_settings)
    assert payload["sub"] == "42"
    assert payload["role"] == "user"
    assert "exp" in payload

    expired = create_access_token(
        subject="42",
        role=UserRole.USER,
        settings=test_settings,
        expires_delta=timedelta(seconds=-10),
    )
    with pytest.raises(ValueError, match="expired"):
        decode_access_token(expired, settings=test_settings)

    no_secret_settings = Settings(_env_file=None, jwt_secret_key=None)
    with pytest.raises(RuntimeError, match="JWT_SECRET_KEY"):
        create_access_token(subject="42", role=UserRole.USER, settings=no_secret_settings)


def test_register_user_success_hashes_password(client: TestClient, db_session: Session) -> None:
    """POST /api/auth/register creates user with hashed password and returns safe profile."""
    response = client.post(
        "/api/auth/register",
        json={"email": "Alice@Example.com", "password": "StrongPassword123!"},
    )

    assert response.status_code == 201
    data = response.json()
    assert data["email"] == "alice@example.com"
    assert data["role"] == "user"
    assert "id" in data
    assert "password" not in data
    assert "hashed_password" not in data

    user_in_db = db_session.query(User).filter_by(email="alice@example.com").one()
    assert user_in_db.hashed_password != "StrongPassword123!"
    assert verify_password("StrongPassword123!", user_in_db.hashed_password) is True


def test_register_duplicate_email_returns_conflict(client: TestClient) -> None:
    """Registering a duplicate email (even with different casing) returns 409 Conflict."""
    payload = {"email": "dup@example.com", "password": "StrongPassword123!"}
    first = client.post("/api/auth/register", json=payload)
    assert first.status_code == 201

    duplicate = client.post(
        "/api/auth/register",
        json={"email": "DUP@example.com", "password": "AnotherPassword123!"},
    )
    assert duplicate.status_code == 409


def test_register_validates_email_and_password(client: TestClient) -> None:
    """Invalid email or weak/oversized password returns 422 validation error."""
    bad_email = client.post(
        "/api/auth/register",
        json={"email": "not-an-email", "password": "StrongPassword123!"},
    )
    assert bad_email.status_code == 422

    short_pw = client.post(
        "/api/auth/register",
        json={"email": "valid@example.com", "password": "short"},
    )
    assert short_pw.status_code == 422

    too_long_pw = client.post(
        "/api/auth/register",
        json={"email": "valid2@example.com", "password": "a" * 73},
    )
    assert too_long_pw.status_code == 422


def test_login_success_and_invalid_credentials(client: TestClient) -> None:
    """POST /api/auth/login issues JWT on valid credentials and 401 on bad credentials."""
    client.post(
        "/api/auth/register",
        json={"email": "bob@example.com", "password": "BobPassword123!"},
    )

    ok_resp = client.post(
        "/api/auth/login",
        json={"email": "Bob@Example.com", "password": "BobPassword123!"},
    )
    assert ok_resp.status_code == 200
    body = ok_resp.json()
    assert body["token_type"] == "bearer"
    assert isinstance(body["access_token"], str) and len(body["access_token"]) > 20

    wrong_pw = client.post(
        "/api/auth/login",
        json={"email": "bob@example.com", "password": "WrongPassword123!"},
    )
    assert wrong_pw.status_code == 401

    unknown_user = client.post(
        "/api/auth/login",
        json={"email": "nobody@example.com", "password": "BobPassword123!"},
    )
    assert unknown_user.status_code == 401


def test_token_validation_and_expired_or_missing_tokens(
    client: TestClient, test_settings: Settings
) -> None:
    """Protected routes accept valid JWTs and reject missing, invalid, or expired JWTs."""
    reg = client.post(
        "/api/auth/register",
        json={"email": "carol@example.com", "password": "CarolPassword123!"},
    )
    user_id = reg.json()["id"]

    login = client.post(
        "/api/auth/login",
        json={"email": "carol@example.com", "password": "CarolPassword123!"},
    )
    token = login.json()["access_token"]

    # Missing token -> 401
    assert client.get("/api/auth/me").status_code == 401

    # Invalid token -> 401
    assert (
        client.get(
            "/api/auth/me", headers={"Authorization": "Bearer invalid.jwt.token"}
        ).status_code
        == 401
    )

    # Expired token -> 401
    expired_token = create_access_token(
        subject=str(user_id),
        role=UserRole.USER,
        settings=test_settings,
        expires_delta=timedelta(minutes=-5),
    )
    assert (
        client.get("/api/auth/me", headers={"Authorization": f"Bearer {expired_token}"}).status_code
        == 401
    )

    # Valid token -> 200
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "carol@example.com"
    assert me.json()["role"] == "user"


def test_role_based_authorization_enforces_user_and_admin(
    client: TestClient, db_session: Session, test_settings: Settings
) -> None:
    """require_admin blocks regular users with 403 and permits admin users."""
    client.post(
        "/api/auth/register",
        json={"email": "member@example.com", "password": "MemberPassword123!"},
    )
    member_login = client.post(
        "/api/auth/login",
        json={"email": "member@example.com", "password": "MemberPassword123!"},
    )
    member_token = member_login.json()["access_token"]

    admin_user = User(
        email="admin@example.com",
        hashed_password=hash_password("AdminPassword123!"),
        role=UserRole.ADMIN,
    )
    db_session.add(admin_user)
    db_session.commit()

    admin_login = client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "AdminPassword123!"},
    )
    admin_token = admin_login.json()["access_token"]

    # Regular user allowed on user-or-admin, forbidden on admin-only
    assert (
        client.get(
            "/api/_test-rbac/user-or-admin",
            headers={"Authorization": f"Bearer {member_token}"},
        ).status_code
        == 200
    )
    assert (
        client.get(
            "/api/_test-rbac/admin-only",
            headers={"Authorization": f"Bearer {member_token}"},
        ).status_code
        == 403
    )

    # Admin allowed on both
    assert (
        client.get(
            "/api/_test-rbac/user-or-admin",
            headers={"Authorization": f"Bearer {admin_token}"},
        ).status_code
        == 200
    )
    admin_resp = client.get(
        "/api/_test-rbac/admin-only",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert admin_resp.status_code == 200
    assert admin_resp.json()["role"] == "admin"
    assert (
        client.get(
            "/api/_test-rbac/custom-admin",
            headers={"Authorization": f"Bearer {admin_token}"},
        ).status_code
        == 200
    )

    # Token referencing nonexistent user -> 401
    ghost_token = create_access_token(subject="999999", role=UserRole.ADMIN, settings=test_settings)
    assert (
        client.get(
            "/api/_test-rbac/admin-only",
            headers={"Authorization": f"Bearer {ghost_token}"},
        ).status_code
        == 401
    )


def test_register_cannot_self_escalate_to_admin(client: TestClient) -> None:
    """Public registration must always assign role='user' even if role='admin' is sent."""
    response = client.post(
        "/api/auth/register",
        json={
            "email": "attacker@example.com",
            "password": "StrongPassword123!",
            "role": "admin",
        },
    )
    assert response.status_code == 201
    assert response.json()["role"] == "user"


def test_token_with_non_integer_subject_is_rejected(
    client: TestClient, test_settings: Settings
) -> None:
    """JWTs with malformed non-numeric subject claims must return 401."""
    bad_sub_token = create_access_token(
        subject="not-an-integer", role=UserRole.USER, settings=test_settings
    )
    response = client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {bad_sub_token}"},
    )
    assert response.status_code == 401
