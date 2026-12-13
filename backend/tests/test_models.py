from datetime import UTC, datetime
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.db.session import Base
from app.models import Booking, BookingStatus, Event, User, UserRole


@pytest.fixture()
def db_session() -> Session:
    """Provide an isolated in-memory database session with FK enforcement enabled."""
    engine = create_engine("sqlite:///:memory:")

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


def _make_user(email: str = "alice@example.com", role: UserRole = UserRole.USER) -> User:
    return User(
        email=email,
        hashed_password="$2b$12$fakehashedpasswordvalue1234567890",
        role=role,
    )


def _make_event(
    event_code: str = "EVT-2026-001",
    ticket_price: Decimal = Decimal("49.99"),
    available_seats: int = 100,
) -> Event:
    return Event(
        event_code=event_code,
        name="Tech Summit 2026",
        venue="Grand Arena",
        category="Technology",
        event_datetime=datetime(2026, 12, 20, 18, 0, tzinfo=UTC),
        ticket_price=ticket_price,
        available_seats=available_seats,
    )


def test_metadata_defines_expected_tables_keys_and_indexes() -> None:
    """Base.metadata must declare users, events, and bookings with PKs, FKs, and indexes."""
    tables = Base.metadata.tables
    assert {"users", "events", "bookings"}.issubset(tables.keys())

    users_cols = set(tables["users"].columns.keys())
    assert {"id", "email", "hashed_password", "role", "created_at", "updated_at"}.issubset(
        users_cols
    )

    events_cols = set(tables["events"].columns.keys())
    assert {
        "id",
        "event_code",
        "name",
        "venue",
        "category",
        "event_datetime",
        "ticket_price",
        "available_seats",
        "created_at",
        "updated_at",
    }.issubset(events_cols)

    bookings_cols = set(tables["bookings"].columns.keys())
    assert {
        "id",
        "user_id",
        "event_id",
        "tickets",
        "total_price",
        "booking_datetime",
        "status",
        "created_at",
        "updated_at",
    }.issubset(bookings_cols)

    fk_targets = {(fk.column.table.name, fk.column.name) for fk in tables["bookings"].foreign_keys}
    assert ("users", "id") in fk_targets
    assert ("events", "id") in fk_targets

    event_index_names = {idx.name for idx in tables["events"].indexes}
    assert "ix_events_category_datetime" in event_index_names

    booking_index_names = {idx.name for idx in tables["bookings"].indexes}
    assert "ix_bookings_user_event" in booking_index_names


def test_user_event_booking_relationships(db_session: Session) -> None:
    """Bookings link User and Event bidirectionally through SQLAlchemy relationships."""
    user = _make_user(email="bob@example.com", role=UserRole.ADMIN)
    evt = _make_event(event_code="EVT-CONF-101")
    db_session.add_all([user, evt])
    db_session.flush()

    booking = Booking(
        user_id=user.id,
        event_id=evt.id,
        tickets=2,
        total_price=Decimal("99.98"),
        booking_datetime=datetime(2026, 12, 12, 12, 0, tzinfo=UTC),
        status=BookingStatus.CONFIRMED,
    )
    db_session.add(booking)
    db_session.commit()
    db_session.refresh(user)
    db_session.refresh(evt)
    db_session.refresh(booking)

    assert booking.user.id == user.id
    assert booking.user.email == "bob@example.com"
    assert booking.event.id == evt.id
    assert booking.event.event_code == "EVT-CONF-101"
    assert len(user.bookings) == 1
    assert user.bookings[0].id == booking.id
    assert len(evt.bookings) == 1
    assert evt.bookings[0].id == booking.id


def test_user_email_must_be_unique(db_session: Session) -> None:
    """Inserting two users with the same email must raise IntegrityError."""
    db_session.add(_make_user(email="dup@example.com"))
    db_session.commit()

    db_session.add(_make_user(email="dup@example.com"))
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_event_code_must_be_unique(db_session: Session) -> None:
    """Inserting two events with the same event_code must raise IntegrityError."""
    db_session.add(_make_event(event_code="EVT-UNIQUE-1"))
    db_session.commit()

    db_session.add(_make_event(event_code="EVT-UNIQUE-1"))
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_user_role_defaults_and_rejects_invalid_value(db_session: Session) -> None:
    """User.role defaults to 'user' and DB check constraint rejects invalid roles."""
    user = User(email="default@example.com", hashed_password="hashed_value")
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    assert user.role == UserRole.USER

    with pytest.raises(IntegrityError):
        db_session.execute(
            text(
                "INSERT INTO users (email, hashed_password, role) "
                "VALUES ('bad@example.com', 'hash', 'superadmin')"
            )
        )
        db_session.commit()
    db_session.rollback()


def test_event_constraints_reject_negative_price_or_seats(db_session: Session) -> None:
    """Event check constraints must reject negative ticket_price or available_seats."""
    db_session.add(_make_event(event_code="EVT-BAD-PRICE", ticket_price=Decimal("-1.00")))
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    db_session.add(_make_event(event_code="EVT-BAD-SEATS", available_seats=-5))
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_booking_constraints_and_defaults(db_session: Session) -> None:
    """Booking must enforce positive tickets, non-negative total_price, and valid status."""
    user = _make_user(email="buyer@example.com")
    evt = _make_event(event_code="EVT-BOOK-1")
    db_session.add_all([user, evt])
    db_session.commit()

    valid_booking = Booking(
        user_id=user.id,
        event_id=evt.id,
        tickets=1,
        total_price=Decimal("49.99"),
    )
    db_session.add(valid_booking)
    db_session.commit()
    db_session.refresh(valid_booking)
    assert valid_booking.status == BookingStatus.CONFIRMED
    assert valid_booking.booking_datetime is not None

    # Zero tickets invalid
    db_session.add(
        Booking(user_id=user.id, event_id=evt.id, tickets=0, total_price=Decimal("0.00"))
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # Negative total_price invalid
    db_session.add(
        Booking(user_id=user.id, event_id=evt.id, tickets=1, total_price=Decimal("-10.00"))
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # Invalid status rejected at DB level
    with pytest.raises(IntegrityError):
        db_session.execute(
            text(
                "INSERT INTO bookings (user_id, event_id, tickets, total_price, status) "
                f"VALUES ({user.id}, {evt.id}, 1, 49.99, 'pending')"
            )
        )
        db_session.commit()
    db_session.rollback()


def test_booking_foreign_keys_and_restrict_delete(db_session: Session) -> None:
    """Bookings must enforce valid user_id/event_id FKs and restrict deleting referenced rows."""
    # Non-existent FK target fails
    db_session.add(Booking(user_id=9999, event_id=9999, tickets=1, total_price=Decimal("10.00")))
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    user = _make_user(email="restrict@example.com")
    evt = _make_event(event_code="EVT-RESTRICT")
    db_session.add_all([user, evt])
    db_session.commit()

    booking = Booking(user_id=user.id, event_id=evt.id, tickets=2, total_price=Decimal("99.98"))
    db_session.add(booking)
    db_session.commit()

    # Deleting referenced user or event should fail under ON DELETE RESTRICT
    db_session.delete(user)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    db_session.delete(evt)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_sqlite_inspector_confirms_indexes_created(db_session: Session) -> None:
    """Schema creation produces expected indexes in database metadata."""
    inspector = inspect(db_session.bind)
    user_indexes = {idx["name"] for idx in inspector.get_indexes("users")}
    event_indexes = {idx["name"] for idx in inspector.get_indexes("events")}
    booking_indexes = {idx["name"] for idx in inspector.get_indexes("bookings")}

    assert any("email" in (name or "") for name in user_indexes)
    assert "ix_events_category_datetime" in event_indexes
    assert "ix_bookings_user_event" in booking_indexes


def test_empty_email_and_event_code_are_rejected(db_session: Session) -> None:
    """Check constraints must reject whitespace-only email and event_code values."""
    db_session.add(_make_user(email="   "))
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    db_session.add(_make_event(event_code="   "))
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_session_scope_commits_and_rolls_back(tmp_path) -> None:
    """session_scope should commit on success and roll back on unhandled errors."""
    from app.db.session import get_cached_engine, session_scope

    db_url = f"sqlite:///{(tmp_path / 'session_scope.db').as_posix()}"
    engine = get_cached_engine(db_url)
    Base.metadata.create_all(bind=engine)

    with session_scope(db_url) as session:
        session.add(_make_user(email="scoped@example.com"))

    with session_scope(db_url) as session:
        stored = session.query(User).filter_by(email="scoped@example.com").one()
        assert stored.email == "scoped@example.com"

    with pytest.raises(ValueError, match="boom"), session_scope(db_url) as session:
        session.add(_make_user(email="rolledback@example.com"))
        raise ValueError("boom")

    with session_scope(db_url) as session:
        assert session.query(User).filter_by(email="rolledback@example.com").first() is None

    engine.dispose()
