from datetime import UTC, datetime
from decimal import Decimal
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    ValidationInfo,
    field_validator,
    model_validator,
)

EventSortField = Literal["event_datetime", "ticket_price", "name", "available_seats"]
SortOrder = Literal["asc", "desc"]


def normalize_utc(value: datetime) -> datetime:
    """Normalize naive or offset datetimes to UTC."""
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def normalize_event_code(value: str) -> str:
    """Normalize event codes to trimmed uppercase for consistent uniqueness."""
    return value.strip().upper()


def _require_non_blank(value: str, field_name: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"{field_name} must not be blank.")
    return cleaned


class EventBase(BaseModel):
    """Shared validation rules for creating and updating events."""

    event_code: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=200)
    venue: str = Field(min_length=1, max_length=200)
    category: str = Field(min_length=1, max_length=100)
    event_datetime: datetime
    ticket_price: Decimal = Field(ge=Decimal("0.00"), max_digits=10, decimal_places=2)
    available_seats: int = Field(ge=0)

    @field_validator("event_code")
    @classmethod
    def validate_event_code(cls, value: str) -> str:
        return normalize_event_code(_require_non_blank(value, "event_code"))

    @field_validator("name", "venue", "category")
    @classmethod
    def validate_non_blank_text(cls, value: str, info: ValidationInfo) -> str:
        return _require_non_blank(value, info.field_name or "field")

    @field_validator("event_datetime")
    @classmethod
    def validate_future_datetime(cls, value: datetime) -> datetime:
        normalized = normalize_utc(value)
        if normalized <= datetime.now(UTC):
            raise ValueError("Event date must be in the future.")
        return normalized


class EventCreate(EventBase):
    """Payload to create a new event."""


class EventUpdate(EventBase):
    """Payload to update an existing event."""


class EventResponse(BaseModel):
    """Public representation of an event."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    event_code: str
    name: str
    venue: str
    category: str
    event_datetime: datetime
    ticket_price: Decimal
    available_seats: int
    created_at: datetime
    updated_at: datetime


class EventSearchParams(BaseModel):
    """Query parameters and range validations for GET /api/events/search."""

    name: str | None = Field(default=None, max_length=200)
    venue: str | None = Field(default=None, max_length=200)
    category: str | None = Field(default=None, max_length=100)
    start_date: datetime | None = None
    end_date: datetime | None = None
    min_price: Decimal | None = Field(default=None, ge=Decimal("0.00"))
    max_price: Decimal | None = Field(default=None, ge=Decimal("0.00"))
    sort_by: EventSortField = "event_datetime"
    sort_order: SortOrder = "asc"
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)

    @field_validator("start_date", "end_date")
    @classmethod
    def normalize_dates(cls, value: datetime | None) -> datetime | None:
        return normalize_utc(value) if value is not None else None

    @model_validator(mode="after")
    def validate_ranges(self) -> "EventSearchParams":
        if (
            self.start_date is not None
            and self.end_date is not None
            and self.start_date > self.end_date
        ):
            raise ValueError("start_date must be less than or equal to end_date.")
        if (
            self.min_price is not None
            and self.max_price is not None
            and self.min_price > self.max_price
        ):
            raise ValueError("min_price must be less than or equal to max_price.")
        return self


class PaginatedEventsResponse(BaseModel):
    """Paginated search result envelope for upcoming events."""

    items: list[EventResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class AddSeatsRequest(BaseModel):
    """Payload to add positive whole-number seats to an event."""

    seats: StrictInt = Field(ge=1, le=2_147_483_647)
