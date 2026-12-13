from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, get_settings
from app.db.session import Base, get_db
from app.main import create_app
from app.models import Event


@pytest.fixture()
def test_settings() -> Settings:
    return Settings(
        _env_file=None,
        jwt_secret_key="test-only-super-secret-key-at-least-32-bytes",
    )


@pytest.fixture()
def db_engine():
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
    try:
        yield engine
    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def db_session(db_engine) -> Session:
    TestingSessionLocal = sessionmaker(bind=db_engine, autocommit=False, autoflush=False)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(db_session: Session, test_settings: Settings) -> TestClient:
    app = create_app(test_settings)
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_settings] = lambda: test_settings

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def seeded_events(db_session: Session) -> dict[str, Event]:
    now = datetime.now(UTC)
    records = [
        Event(
            event_code="EVT-PAST",
            name="Past Rock Summit",
            venue="Grand Arena",
            category="Music",
            event_datetime=now - timedelta(days=3),
            ticket_price=Decimal("40.00"),
            available_seats=100,
        ),
        Event(
            event_code="EVT-TECH-1",
            name="Cloud Native Summit",
            venue="Grand Tech Arena",
            category="Technology",
            event_datetime=now + timedelta(days=5),
            ticket_price=Decimal("120.00"),
            available_seats=300,
        ),
        Event(
            event_code="EVT-TECH-2",
            name="AI Builders Summit",
            venue="Downtown Convention Hall",
            category="Technology",
            event_datetime=now + timedelta(days=12),
            ticket_price=Decimal("75.00"),
            available_seats=150,
        ),
        Event(
            event_code="EVT-MUSIC-1",
            name="Indie Jazz Night",
            venue="Blue Note Arena",
            category="Music",
            event_datetime=now + timedelta(days=2),
            ticket_price=Decimal("35.00"),
            available_seats=80,
        ),
        Event(
            event_code="EVT-ART-1",
            name="100% Modern Art Expo",
            venue="City Gallery",
            category="Art",
            event_datetime=now + timedelta(days=20),
            ticket_price=Decimal("0.00"),
            available_seats=500,
        ),
    ]
    db_session.add_all(records)
    db_session.commit()
    return {evt.event_code: evt for evt in records}


def test_search_defaults_returns_only_upcoming_events_sorted_asc(
    client: TestClient, seeded_events: dict[str, Event]
) -> None:
    """GET /api/events/search excludes past events and returns paginated metadata."""
    response = client.get("/api/events/search")
    assert response.status_code == 200
    body = response.json()

    assert body["total"] == 4
    assert body["page"] == 1
    assert body["page_size"] == 20
    assert body["total_pages"] == 1
    assert [item["event_code"] for item in body["items"]] == [
        "EVT-MUSIC-1",
        "EVT-TECH-1",
        "EVT-TECH-2",
        "EVT-ART-1",
    ]


def test_search_partial_case_insensitive_name_and_venue_and_category(
    client: TestClient, seeded_events: dict[str, Event]
) -> None:
    """Name and venue support case-insensitive partial matching; category filters case-insensitively."""
    by_name = client.get("/api/events/search", params={"name": "sUmMiT"})
    assert by_name.status_code == 200
    assert [i["event_code"] for i in by_name.json()["items"]] == [
        "EVT-TECH-1",
        "EVT-TECH-2",
    ]

    by_venue = client.get("/api/events/search", params={"venue": "arena"})
    assert by_venue.status_code == 200
    assert [i["event_code"] for i in by_venue.json()["items"]] == [
        "EVT-MUSIC-1",
        "EVT-TECH-1",
    ]

    by_category = client.get("/api/events/search", params={"category": "technology"})
    assert by_category.status_code == 200
    assert [i["event_code"] for i in by_category.json()["items"]] == [
        "EVT-TECH-1",
        "EVT-TECH-2",
    ]

    # Literal '%' character in search query must not act as a wildcard matching everything
    by_literal_percent = client.get("/api/events/search", params={"name": "100%"})
    assert by_literal_percent.status_code == 200
    assert [i["event_code"] for i in by_literal_percent.json()["items"]] == ["EVT-ART-1"]


def test_search_date_range_and_price_range_filters(
    client: TestClient, seeded_events: dict[str, Event]
) -> None:
    """Date range and price range filter accurately and always exclude past events."""
    now = datetime.now(UTC)

    # Past start_date still must NOT expose EVT-PAST
    date_filtered = client.get(
        "/api/events/search",
        params={
            "start_date": (now - timedelta(days=10)).isoformat(),
            "end_date": (now + timedelta(days=10)).isoformat(),
        },
    )
    assert date_filtered.status_code == 200
    assert [i["event_code"] for i in date_filtered.json()["items"]] == [
        "EVT-MUSIC-1",
        "EVT-TECH-1",
    ]

    price_filtered = client.get(
        "/api/events/search",
        params={"min_price": "35.00", "max_price": "100.00"},
    )
    assert price_filtered.status_code == 200
    assert [i["event_code"] for i in price_filtered.json()["items"]] == [
        "EVT-MUSIC-1",
        "EVT-TECH-2",
    ]


def test_search_combined_filters_and_empty_results(
    client: TestClient, seeded_events: dict[str, Event]
) -> None:
    """Multiple filters combine with AND semantics; unmatched queries return empty envelope."""
    now = datetime.now(UTC)
    combined = client.get(
        "/api/events/search",
        params={
            "name": "summit",
            "venue": "grand",
            "category": "Technology",
            "start_date": (now + timedelta(days=1)).isoformat(),
            "end_date": (now + timedelta(days=10)).isoformat(),
            "min_price": "100",
            "max_price": "150",
        },
    )
    assert combined.status_code == 200
    body = combined.json()
    assert body["total"] == 1
    assert [i["event_code"] for i in body["items"]] == ["EVT-TECH-1"]

    empty = client.get(
        "/api/events/search",
        params={"name": "nonexistent", "min_price": "10"},
    )
    assert empty.status_code == 200
    assert empty.json() == {
        "items": [],
        "total": 0,
        "page": 1,
        "page_size": 20,
        "total_pages": 0,
    }


def test_search_sorting_and_pagination(client: TestClient, seeded_events: dict[str, Event]) -> None:
    """Supports sorting by price/name/seats/date in asc/desc order and SQL pagination."""
    by_price_desc = client.get(
        "/api/events/search",
        params={"sort_by": "ticket_price", "sort_order": "desc"},
    )
    assert by_price_desc.status_code == 200
    assert [i["event_code"] for i in by_price_desc.json()["items"]] == [
        "EVT-TECH-1",
        "EVT-TECH-2",
        "EVT-MUSIC-1",
        "EVT-ART-1",
    ]

    page1 = client.get(
        "/api/events/search",
        params={"sort_by": "name", "sort_order": "asc", "page": 1, "page_size": 2},
    )
    assert page1.status_code == 200
    p1 = page1.json()
    assert p1["total"] == 4
    assert p1["total_pages"] == 2
    assert p1["page"] == 1
    assert p1["page_size"] == 2
    assert [i["event_code"] for i in p1["items"]] == ["EVT-ART-1", "EVT-TECH-2"]

    page2 = client.get(
        "/api/events/search",
        params={"sort_by": "name", "sort_order": "asc", "page": 2, "page_size": 2},
    )
    assert page2.status_code == 200
    assert [i["event_code"] for i in page2.json()["items"]] == [
        "EVT-TECH-1",
        "EVT-MUSIC-1",
    ]

    out_of_range = client.get(
        "/api/events/search",
        params={"page": 3, "page_size": 2},
    )
    assert out_of_range.status_code == 200
    assert out_of_range.json()["items"] == []
    assert out_of_range.json()["total"] == 4
    assert out_of_range.json()["total_pages"] == 2


@pytest.mark.parametrize(
    "params",
    [
        {"start_date": "2027-05-10T00:00:00Z", "end_date": "2027-05-01T00:00:00Z"},
        {"min_price": "100.00", "max_price": "50.00"},
        {"min_price": "-1"},
        {"max_price": "-5"},
        {"page": 0},
        {"page_size": 0},
        {"page_size": 101},
        {"sort_by": "invalid_col"},
        {"sort_order": "sideways"},
    ],
)
def test_search_rejects_invalid_ranges_and_query_params(client: TestClient, params: dict) -> None:
    """Invalid date/price ranges, pagination bounds, or sort options return 422."""
    response = client.get("/api/events/search", params=params)
    assert response.status_code == 422


def test_search_executes_sql_count_and_limit_offset_without_loading_unneeded_rows(
    client: TestClient, db_engine, seeded_events: dict[str, Event]
) -> None:
    """Verify query optimization: SQL COUNT + LIMIT/OFFSET, and skip row query when total==0."""
    executed_sql: list[str] = []

    def _capture_sql(_conn, _cursor, statement, _parameters, _context, _executemany):
        executed_sql.append(statement.upper())

    event.listen(db_engine, "before_cursor_execute", _capture_sql)
    try:
        # Non-empty search uses SQL COUNT and LIMIT/OFFSET
        resp = client.get("/api/events/search", params={"page": 1, "page_size": 2})
        assert resp.status_code == 200
        assert any("COUNT(" in sql for sql in executed_sql)
        assert any("LIMIT" in sql and "OFFSET" in sql for sql in executed_sql)

        executed_sql.clear()
        # Empty search executes COUNT and skips fetching rows altogether
        empty_resp = client.get("/api/events/search", params={"name": "no-match-xyz"})
        assert empty_resp.status_code == 200
        assert len(executed_sql) == 1
        assert "COUNT(" in executed_sql[0]
    finally:
        event.remove(db_engine, "before_cursor_execute", _capture_sql)


def test_search_sort_by_available_seats_and_past_end_date_returns_empty(
    client: TestClient, seeded_events: dict[str, Event]
) -> None:
    """Sorting by available_seats works and an entirely past date range yields zero items."""
    by_seats = client.get(
        "/api/events/search",
        params={"sort_by": "available_seats", "sort_order": "desc"},
    )
    assert by_seats.status_code == 200
    assert [i["event_code"] for i in by_seats.json()["items"]] == [
        "EVT-ART-1",
        "EVT-TECH-1",
        "EVT-TECH-2",
        "EVT-MUSIC-1",
    ]

    past_only = client.get(
        "/api/events/search",
        params={
            "start_date": "2020-01-01T00:00:00Z",
            "end_date": "2020-12-31T23:59:59Z",
        },
    )
    assert past_only.status_code == 200
    assert past_only.json()["total"] == 0
    assert past_only.json()["items"] == []
