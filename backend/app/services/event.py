import math
from datetime import UTC, datetime

from fastapi import HTTPException, status
from sqlalchemy import ColumnElement, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.event import Event
from app.schemas.event import (
    EventCreate,
    EventResponse,
    EventSearchParams,
    EventUpdate,
    PaginatedEventsResponse,
    normalize_event_code,
)

SORT_COLUMNS = {
    "event_datetime": Event.event_datetime,
    "ticket_price": Event.ticket_price,
    "name": Event.name,
    "available_seats": Event.available_seats,
}


def _escape_like_term(term: str) -> str:
    """Escape SQL LIKE/ILIKE wildcard characters so user input matches literally."""
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _get_event_or_404(db: Session, event_id: int) -> Event:
    event = db.query(Event).filter(Event.id == event_id).first()
    if event is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Event not found.",
        )
    return event


def _ensure_unique_event_code(
    db: Session, event_code: str, *, exclude_event_id: int | None = None
) -> None:
    normalized = normalize_event_code(event_code)
    query = db.query(Event).filter(Event.event_code == normalized)
    if exclude_event_id is not None:
        query = query.filter(Event.id != exclude_event_id)
    if query.first() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Event code already exists.",
        )


def _commit_event_or_conflict(db: Session, event: Event) -> Event:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Event code already exists.",
        ) from None
    db.refresh(event)
    return event


def create_event(db: Session, payload: EventCreate) -> Event:
    """Create a new event after verifying event_code uniqueness."""
    _ensure_unique_event_code(db, payload.event_code)
    event = Event(**payload.model_dump())
    db.add(event)
    return _commit_event_or_conflict(db, event)


def list_upcoming_events(db: Session, *, category: str | None = None) -> list[Event]:
    """List upcoming events ordered chronologically, optionally filtered by category."""
    now = datetime.now(UTC)
    query = db.query(Event).filter(Event.event_datetime >= now)
    if category is not None and category.strip():
        query = query.filter(func.lower(Event.category) == category.strip().lower())
    return query.order_by(Event.event_datetime.asc()).all()


def _build_search_conditions(params: EventSearchParams) -> list[ColumnElement[bool]]:
    now = datetime.now(UTC)
    conditions: list[ColumnElement[bool]] = [Event.event_datetime >= now]

    for column, value in ((Event.name, params.name), (Event.venue, params.venue)):
        if value is not None and value.strip():
            pattern = f"%{_escape_like_term(value.strip())}%"
            conditions.append(column.ilike(pattern, escape="\\"))

    if params.category is not None and params.category.strip():
        conditions.append(func.lower(Event.category) == params.category.strip().lower())

    if params.start_date is not None:
        conditions.append(Event.event_datetime >= params.start_date)

    if params.end_date is not None:
        conditions.append(Event.event_datetime <= params.end_date)

    if params.min_price is not None:
        conditions.append(Event.ticket_price >= params.min_price)

    if params.max_price is not None:
        conditions.append(Event.ticket_price <= params.max_price)

    return conditions


def search_upcoming_events(db: Session, params: EventSearchParams) -> PaginatedEventsResponse:
    """Search upcoming events with SQL-level filtering, counting, sorting, and pagination."""
    conditions = _build_search_conditions(params)

    total = db.scalar(select(func.count(Event.id)).where(*conditions)) or 0
    total_pages = math.ceil(total / params.page_size) if total > 0 else 0
    offset = (params.page - 1) * params.page_size

    if total == 0 or offset >= total:
        return PaginatedEventsResponse(
            items=[],
            total=total,
            page=params.page,
            page_size=params.page_size,
            total_pages=total_pages,
        )

    sort_col = SORT_COLUMNS[params.sort_by]
    primary_order = sort_col.desc() if params.sort_order == "desc" else sort_col.asc()

    stmt = (
        select(Event)
        .where(*conditions)
        .order_by(primary_order, Event.id.asc())
        .limit(params.page_size)
        .offset(offset)
    )
    items = list(db.scalars(stmt).all())

    return PaginatedEventsResponse(
        items=[EventResponse.model_validate(item) for item in items],
        total=total,
        page=params.page,
        page_size=params.page_size,
        total_pages=total_pages,
    )


def get_event_by_id(db: Session, event_id: int) -> Event:
    """Fetch a single event by ID or raise 404 Not Found."""
    return _get_event_or_404(db, event_id)


def update_event(db: Session, event_id: int, payload: EventUpdate) -> Event:
    """Update an existing event while enforcing event_code uniqueness."""
    event = _get_event_or_404(db, event_id)
    _ensure_unique_event_code(db, payload.event_code, exclude_event_id=event_id)

    for field, value in payload.model_dump().items():
        setattr(event, field, value)

    return _commit_event_or_conflict(db, event)


def delete_event(db: Session, event_id: int) -> None:
    """Delete an event if it exists and has no restricting bookings."""
    event = _get_event_or_404(db, event_id)
    db.delete(event)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot delete event with existing bookings.",
        ) from None


def add_event_seats(db: Session, *, event_id: int, seats: int) -> Event:
    """Atomically add available seats to an event inside a transaction."""
    stmt = (
        update(Event)
        .where(Event.id == event_id)
        .values(available_seats=Event.available_seats + seats)
        .returning(Event.id)
    )
    try:
        updated_id = db.scalar(stmt)
        if updated_id is None:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Event not found.",
            )
        db.commit()
    except HTTPException:
        raise
    except Exception:
        db.rollback()
        raise

    return db.execute(select(Event).where(Event.id == event_id)).scalar_one()
