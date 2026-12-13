from datetime import UTC, datetime
from decimal import Decimal
from typing import NoReturn

from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session, joinedload

from app.models.booking import Booking, BookingStatus
from app.models.event import Event
from app.schemas.event import normalize_utc


def _raise_booking_rejection(db: Session, event_id: int, now: datetime) -> NoReturn:
    event = db.get(Event, event_id)
    if event is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Event not found.",
        )
    if normalize_utc(event.event_datetime) <= now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot book tickets for an event that has already started.",
        )
    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail="Insufficient seats available.",
    )


def _raise_cancel_rejection(
    db: Session, *, booking_id: int, user_id: int, now: datetime
) -> NoReturn:
    booking = db.get(Booking, booking_id)
    if booking is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Booking not found.",
        )
    if booking.user_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the booking owner can cancel this booking.",
        )
    if booking.status != BookingStatus.CONFIRMED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Booking is already cancelled.",
        )
    event = db.get(Event, booking.event_id)
    if event is not None and normalize_utc(event.event_datetime) <= now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot cancel booking after the event has started.",
        )
    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail="Booking could not be cancelled.",
    )


def book_event_tickets(
    db: Session,
    *,
    user_id: int,
    event_id: int,
    tickets: int,
) -> Booking:
    """Atomically reserve event seats and create a confirmed booking in one transaction."""
    now = datetime.now(UTC)
    decrement_stmt = (
        update(Event)
        .where(
            Event.id == event_id,
            Event.event_datetime > now,
            Event.available_seats >= tickets,
        )
        .values(available_seats=Event.available_seats - tickets)
        .returning(Event.ticket_price)
    )

    try:
        ticket_price = db.scalar(decrement_stmt)
        if ticket_price is None:
            db.rollback()
            _raise_booking_rejection(db, event_id, now)

        total_price = (Decimal(ticket_price) * tickets).quantize(Decimal("0.01"))
        booking = Booking(
            user_id=user_id,
            event_id=event_id,
            tickets=tickets,
            total_price=total_price,
            booking_datetime=now,
            status=BookingStatus.CONFIRMED,
        )
        db.add(booking)
        db.commit()
    except HTTPException:
        raise
    except Exception:
        db.rollback()
        raise

    db.refresh(booking)
    return booking


def list_user_bookings(db: Session, *, user_id: int) -> list[Booking]:
    """Return bookings belonging only to the authenticated user, newest first."""
    stmt = (
        select(Booking)
        .options(joinedload(Booking.event))
        .where(Booking.user_id == user_id)
        .order_by(Booking.booking_datetime.desc(), Booking.id.desc())
    )
    return list(db.scalars(stmt).all())


def cancel_user_booking(
    db: Session,
    *,
    user_id: int,
    booking_id: int,
) -> Booking:
    """Atomically cancel a confirmed booking once before event start and restore seats."""
    now = datetime.now(UTC)
    event_not_started = (
        select(Event.id).where(Event.id == Booking.event_id, Event.event_datetime > now).exists()
    )
    cancel_stmt = (
        update(Booking)
        .where(
            Booking.id == booking_id,
            Booking.user_id == user_id,
            Booking.status == BookingStatus.CONFIRMED,
            event_not_started,
        )
        .values(status=BookingStatus.CANCELLED)
        .returning(Booking.event_id, Booking.tickets)
    )

    try:
        updated_row = db.execute(cancel_stmt).first()
        if updated_row is None:
            db.rollback()
            _raise_cancel_rejection(db, booking_id=booking_id, user_id=user_id, now=now)

        event_id, tickets = updated_row
        db.execute(
            update(Event)
            .where(Event.id == event_id)
            .values(available_seats=Event.available_seats + tickets)
        )
        db.commit()
    except HTTPException:
        raise
    except Exception:
        db.rollback()
        raise

    return db.execute(select(Booking).where(Booking.id == booking_id)).scalar_one()
