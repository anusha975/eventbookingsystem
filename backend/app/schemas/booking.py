from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, StrictInt

from app.models.booking import BookingStatus


class BookingCreateRequest(BaseModel):
    """Payload for booking tickets for an event."""

    tickets: StrictInt = Field(ge=1, le=2_147_483_647)


class BookingEventSummary(BaseModel):
    """Compact event metadata embedded in user booking history."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    event_code: str
    name: str
    venue: str
    category: str
    event_datetime: datetime


class BookingResponse(BaseModel):
    """Confirmed or historical booking details."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    event_id: int
    tickets: int
    total_price: Decimal
    booking_datetime: datetime
    status: BookingStatus


class BookingDetailResponse(BookingResponse):
    """Booking details enriched with event metadata for user history listings."""

    event: BookingEventSummary
