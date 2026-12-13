from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, Integer, String
from sqlalchemy import Enum as SqlEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base
from app.models.mixins import TimestampMixin

if TYPE_CHECKING:
    from app.models.booking import Booking


class UserRole(StrEnum):
    """Supported authorization roles for EventHub accounts."""

    USER = "user"
    ADMIN = "admin"


class User(TimestampMixin, Base):
    """Registered EventHub user account."""

    __tablename__ = "users"
    __table_args__ = (CheckConstraint("length(trim(email)) > 0", name="email_not_empty"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True, index=True)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[UserRole] = mapped_column(
        SqlEnum(
            UserRole,
            name="user_role",
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
            create_constraint=True,
        ),
        nullable=False,
        default=UserRole.USER,
    )

    bookings: Mapped[list["Booking"]] = relationship(back_populates="user")
