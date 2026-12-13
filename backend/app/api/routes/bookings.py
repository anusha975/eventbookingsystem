from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps.auth import require_user
from app.db.session import get_db, release_read_transaction
from app.models.user import User
from app.schemas.booking import (
    BookingCreateRequest,
    BookingDetailResponse,
    BookingResponse,
)
from app.services.booking import (
    book_event_tickets,
    cancel_user_booking,
    list_user_bookings,
)

router = APIRouter(tags=["bookings"])


@router.post(
    "/api/events/{event_id}/book",
    response_model=BookingResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Book tickets for an upcoming event",
)
def book_event_endpoint(
    event_id: int,
    payload: BookingCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_user),
):
    """Reserve tickets atomically for the authenticated user."""
    user_id = current_user.id
    release_read_transaction(db)
    return book_event_tickets(
        db,
        user_id=user_id,
        event_id=event_id,
        tickets=payload.tickets,
    )


@router.get(
    "/api/bookings/me",
    response_model=list[BookingDetailResponse],
    summary="List authenticated user's bookings",
)
def list_my_bookings_endpoint(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_user),
):
    """Return bookings belonging only to the currently authenticated user."""
    return list_user_bookings(db, user_id=current_user.id)


@router.post(
    "/api/bookings/{booking_id}/cancel",
    response_model=BookingResponse,
    summary="Cancel an owned confirmed booking before event start",
)
def cancel_booking_endpoint(
    booking_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_user),
):
    """Cancel a confirmed booking once before the event starts and restore seats."""
    user_id = current_user.id
    release_read_transaction(db)
    return cancel_user_booking(
        db,
        user_id=user_id,
        booking_id=booking_id,
    )
