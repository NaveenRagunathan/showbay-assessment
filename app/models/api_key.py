"""
SQLAlchemy ORM model for API keys.

Stores hashed API keys with rate limiting configuration
and usage tracking for authentication.
Uses String for UUID compatibility with SQLite.
"""

from datetime import datetime
from typing import TYPE_CHECKING, Optional
from uuid import uuid4

from sqlalchemy import BigInteger, Boolean, CheckConstraint, DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.event_report import EventReport


class APIKey(Base):
    """
    API key model for authentication.

    Attributes:
        id: Unique identifier (UUID as string)
        key_hash: SHA-256 hash of the raw API key
        key_prefix: First 16 chars for identification (e.g., "test_a1b2c3d4")
        name: Human-readable name for the key
        is_active: Whether the key can be used
        rate_limit_per_hour: Max requests per hour for this key
        request_count: Current count in the rate limit window
        last_used_at: Timestamp of last API call (for window calculation)
        created_at: When the key was created
        created_by: Optional creator identifier for auditing
    """

    __tablename__ = "api_keys"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid4())
    )
    key_hash: Mapped[str] = mapped_column(
        String(64),
        unique=True,
        nullable=False,
        index=True
    )
    key_prefix: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        index=True
    )
    name: Mapped[str] = mapped_column(
        String(255),
        nullable=False
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False
    )
    rate_limit_per_hour: Mapped[int] = mapped_column(
        Integer,
        default=100,
        nullable=False
    )
    request_count: Mapped[int] = mapped_column(
        BigInteger,
        default=0,
        nullable=False
    )
    last_used_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(),
        nullable=False
    )
    created_by: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True
    )

    # Relationship to event reports created with this key
    reports: Mapped[list["EventReport"]] = relationship(
        back_populates="created_by_key",
        cascade="all, delete-orphan"
    )

    __table_args__ = (
        CheckConstraint(
            "rate_limit_per_hour > 0 AND rate_limit_per_hour <= 10000",
            name="valid_rate_limit"
        ),
    )

    def __repr__(self) -> str:
        return f"<APIKey {self.key_prefix}... ({self.name})>"
