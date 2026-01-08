"""
Pydantic schemas for event reports.

Includes:
- Request models (EventReportCreate, EventReportUpdate)
- Response models (EventReportResponse)
- Nested models (SentimentAnalysis)
- Internal models (LLMInsightsOutput)
"""

from datetime import date, datetime
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


# --- Nested Models ---


class SentimentAnalysis(BaseModel):
    """
    Sentiment breakdown from LLM analysis.

    All three percentages must sum to exactly 100.
    """

    positive: int = Field(..., ge=0, le=100, description="Positive sentiment percentage")
    neutral: int = Field(..., ge=0, le=100, description="Neutral sentiment percentage")
    negative: int = Field(..., ge=0, le=100, description="Negative sentiment percentage")

    @model_validator(mode="after")
    def validate_sum_equals_100(self) -> "SentimentAnalysis":
        """Cross-field validation: percentages must sum to 100."""
        total = self.positive + self.neutral + self.negative
        if total != 100:
            raise ValueError(f"Sentiment percentages must sum to 100, got {total}")
        return self


# --- Request Models ---


class EventReportCreate(BaseModel):
    """Request schema for creating a new event report."""

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "event_name": "TechConf 2025",
                "event_date": "2025-01-15",
                "raw_feedback": "Great speakers, poor wifi connectivity throughout the venue.",
                "metrics": {"attendance": 450, "satisfaction_score": 4.1, "nps": 72},
            }
        }
    )

    event_name: str = Field(
        ...,
        min_length=1,
        max_length=255,
        description="Name of the event",
    )
    event_date: date = Field(
        ...,
        description="Date when the event occurred",
    )
    raw_feedback: str = Field(
        ...,
        min_length=10,
        max_length=10000,
        description="Unstructured feedback text from attendees",
    )
    metrics: Optional[dict[str, Any]] = Field(
        default=None,
        description="Optional event metrics (attendance, scores, etc.)",
    )

    @field_validator("raw_feedback")
    @classmethod
    def feedback_not_whitespace(cls, v: str) -> str:
        """Ensure feedback contains actual content, not just whitespace."""
        if not v.strip():
            raise ValueError("Feedback cannot be empty or whitespace only")
        return v

    @field_validator("event_date")
    @classmethod
    def date_not_in_future(cls, v: date) -> date:
        """Event date must be today or in the past."""
        if v > date.today():
            raise ValueError("Event date cannot be in the future")
        return v


class EventReportUpdate(EventReportCreate):
    """
    Request schema for updating an event report.

    Uses full replacement semantics (all fields required).
    Inherits all validators from EventReportCreate.
    """

    pass


# --- Internal Models (LLM Output) ---


class LLMInsightsOutput(BaseModel):
    """
    Schema for validating LLM JSON response.

    Used internally to parse and validate LLM output before storage.
    """

    ai_summary: str = Field(
        ...,
        min_length=10,
        max_length=2000,
        description="2-3 sentence event overview",
    )
    key_insights: list[str] = Field(
        ...,
        min_length=3,
        max_length=5,
        description="List of 3-5 key insights",
    )
    sentiment_analysis: SentimentAnalysis = Field(
        ...,
        description="Sentiment breakdown (must sum to 100)",
    )
    actionable_recommendations: list[str] = Field(
        ...,
        min_length=3,
        max_length=5,
        description="List of 3-5 actionable recommendations",
    )
    confidence_score: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="LLM confidence in analysis (0.0 to 1.0)",
    )

    @field_validator("key_insights", "actionable_recommendations")
    @classmethod
    def validate_list_items_not_empty(cls, v: list[str]) -> list[str]:
        """Ensure list items contain actual content."""
        for i, item in enumerate(v):
            if not item.strip():
                raise ValueError(f"Item {i + 1} cannot be empty or whitespace")
        return v


# --- Response Models ---


class EventReportResponse(BaseModel):
    """
    Response schema for event report endpoints.

    Returned by POST (201), GET (200), and PUT (200).
    """

    model_config = ConfigDict(from_attributes=True)  # ORM compatibility

    # Identifiers
    id: UUID

    # Source Data
    event_name: str
    event_date: date
    raw_feedback: str
    metrics: Optional[dict[str, Any]] = None

    # AI-Generated Fields (nullable when processing fails)
    ai_summary: Optional[str] = None
    key_insights: Optional[list[str]] = None
    sentiment_analysis: Optional[SentimentAnalysis] = None
    actionable_recommendations: Optional[list[str]] = None
    confidence_score: Optional[float] = Field(default=None, ge=0.0, le=1.0)

    # Metadata
    status: str = Field(..., pattern=r"^(completed|processing_failed|parsing_error)$")
    processing_time_ms: Optional[int] = None
    created_at: datetime
    updated_at: datetime


# --- Error Response Models ---


class ErrorDetail(BaseModel):
    """Standard error response schema."""

    detail: str = Field(..., description="Human-readable error message")


class ValidationErrorItem(BaseModel):
    """Single validation error from Pydantic."""

    loc: list[str | int] = Field(..., description="Error location path")
    msg: str = Field(..., description="Error message")
    type: str = Field(..., description="Error type")


class ValidationErrorResponse(BaseModel):
    """422 Unprocessable Entity response schema."""

    detail: list[ValidationErrorItem]
