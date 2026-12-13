from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.api.deps.auth import require_admin
from app.db.session import get_db, release_read_transaction
from app.models.user import User
from app.schemas.event import (
    AddSeatsRequest,
    EventCreate,
    EventResponse,
    EventSearchParams,
    EventUpdate,
    PaginatedEventsResponse,
)
from app.services.event import (
    add_event_seats,
    create_event,
    delete_event,
    get_event_by_id,
    list_upcoming_events,
    search_upcoming_events,
    update_event,
)

router = APIRouter(prefix="/api/events", tags=["events"])


@router.post(
    "",
    response_model=EventResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new event (admin only)",
)
def create_event_endpoint(
    payload: EventCreate,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    """Create a new event listing; restricted to admin accounts."""
    return create_event(db, payload)


@router.get(
    "",
    response_model=list[EventResponse],
    summary="List upcoming events",
)
def list_events_endpoint(
    category: str | None = Query(
        default=None, description="Optional case-insensitive category filter"
    ),
    db: Session = Depends(get_db),
):
    """Return all upcoming events sorted chronologically."""
    return list_upcoming_events(db, category=category)


@router.get(
    "/search",
    response_model=PaginatedEventsResponse,
    summary="Search upcoming events with filters, sorting, and pagination",
)
def search_events_endpoint(
    params: Annotated[EventSearchParams, Query()],
    db: Session = Depends(get_db),
) -> PaginatedEventsResponse:
    """Search upcoming events with SQL-backed filtering, sorting, and pagination."""
    return search_upcoming_events(db, params)


@router.get(
    "/{event_id}",
    response_model=EventResponse,
    summary="Get event details by ID",
)
def get_event_endpoint(
    event_id: int,
    db: Session = Depends(get_db),
):
    """Return full details for a single event."""
    return get_event_by_id(db, event_id)


@router.put(
    "/{event_id}",
    response_model=EventResponse,
    summary="Update an existing event (admin only)",
)
def update_event_endpoint(
    event_id: int,
    payload: EventUpdate,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    """Update an existing event by ID; restricted to admin accounts."""
    return update_event(db, event_id, payload)


@router.delete(
    "/{event_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an event (admin only)",
)
def delete_event_endpoint(
    event_id: int,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> Response:
    """Delete an event by ID; restricted to admin accounts."""
    delete_event(db, event_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{event_id}/add-seats",
    response_model=EventResponse,
    summary="Add available seats to an event (admin only)",
)
def add_seats_endpoint(
    event_id: int,
    payload: AddSeatsRequest,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    """Increment an event's available seats atomically; restricted to admin accounts."""
    release_read_transaction(db)
    return add_event_seats(db, event_id=event_id, seats=payload.seats)
