"""
SQLAlchemy ORM model for event reports.

Stores both source data (user input) and AI-generated insights.
Uses JSON type for cross-database compatibility (PostgreSQL + SQLite).
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Optional, TYPE_CHECKING
from uuid import uuid4

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.api_key import APIKey


class EventReport(Base):
    """
    Event report model with source data and AI-generated insights.

    Source Data (user input):
        event_name, event_date, raw_feedback, metrics

    AI-Generated (LLM output):
        ai_summary, key_insights, sentiment_analysis,
        actionable_recommendations, confidence_score

    Metadata:
        status, processing_time_ms, created_at, updated_at
    """

    __tablename__ = "event_reports"

    # Primary Key
    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid4())
    )

    # Audit: Which API key created this report
    created_by_key_id: Mapped[Optional[str]] = mapped_column(
        String(36),
        ForeignKey("api_keys.id", ondelete="SET NULL"),
        nullable=True,
        index=True
    )

    # Source Data
    event_name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        index=True
    )
    event_date: Mapped[date] = mapped_column(
        Date,
        nullable=False,
        index=True
    )
    raw_feedback: Mapped[str] = mapped_column(
        Text,
        nullable=False
    )
    metrics: Mapped[Optional[dict[str, Any]]] = mapped_column(
        JSON,
        nullable=True
    )

    # AI-Generated Data
    ai_summary: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True
    )
    key_insights: Mapped[Optional[list[str]]] = mapped_column(
        JSON,
        nullable=True
    )
    sentiment_analysis: Mapped[Optional[dict[str, int]]] = mapped_column(
        JSON,
        nullable=True
    )
    actionable_recommendations: Mapped[Optional[list[str]]] = mapped_column(
        JSON,
        nullable=True
    )
    confidence_score: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(3, 2),
        nullable=True
    )

    # Metadata
    status: Mapped[str] = mapped_column(
        String(50),
        default="completed",
        nullable=False,
        index=True
    )
    processing_time_ms: Mapped[Optional[int]] = mapped_column(
        Integer,
        nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(),
        nullable=False,
        index=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(),
        onupdate=lambda: datetime.now(),
        nullable=False
    )

    # Relationship to API key
    created_by_key: Mapped[Optional["APIKey"]] = relationship(
        back_populates="reports"
    )

    __table_args__ = (
        CheckConstraint(
            "confidence_score >= 0 AND confidence_score <= 1",
            name="valid_confidence"
        ),
        CheckConstraint(
            "status IN ('completed', 'processing_failed', 'parsing_error')",
            name="valid_status"
        ),
    )

    def __repr__(self) -> str:
        return f"<EventReport {self.event_name} ({self.status})>"
