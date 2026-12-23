import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, String, true
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, str_enum, uuid_pk
from app.models.enums import Locale, UserRole


class User(TimestampMixin, Base):
    """A person who signs in to the platform. Never a member of the public."""

    __tablename__ = "users"
    __table_args__ = (CheckConstraint("email = lower(email)", name="email_lowercase"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    email: Mapped[str] = mapped_column(String(320), unique=True)
    full_name: Mapped[str] = mapped_column(String(200))
    role: Mapped[UserRole] = mapped_column(str_enum(UserRole, "user_role"))
    locale: Mapped[Locale] = mapped_column(
        str_enum(Locale, "locale"), default=Locale.EN, server_default=Locale.EN.value
    )
    password_hash: Mapped[str] = mapped_column(String(255))
    # Two-step login secret. Must be encrypted at rest before the pilot (phase 5).
    totp_secret: Mapped[str | None] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(default=True, server_default=true())
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
