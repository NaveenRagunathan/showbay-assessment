"""
Unit tests for Pydantic schemas.

Tests:
- Field validation (min/max length, ranges)
- Custom validators (future date, whitespace feedback)
- Cross-field validators (sentiment sum = 100)
"""

from datetime import date, timedelta

import pytest
from pydantic import ValidationError

from app.schemas.event_report import (
    EventReportCreate,
    EventReportUpdate,
    EventReportResponse,
    SentimentAnalysis,
    LLMInsightsOutput,
)


class TestSentimentAnalysis:
    """Tests for SentimentAnalysis schema."""

    def test_valid_sentiment(self):
        """Valid sentiment with sum = 100."""
        sentiment = SentimentAnalysis(positive=60, neutral=25, negative=15)
        assert sentiment.positive == 60
        assert sentiment.neutral == 25
        assert sentiment.negative == 15

    def test_sentiment_sum_not_100(self):
        """Reject sentiment with sum != 100."""
        with pytest.raises(ValidationError) as exc_info:
            SentimentAnalysis(positive=50, neutral=25, negative=15)
        assert "must sum to 100" in str(exc_info.value)

    def test_sentiment_negative_values(self):
        """Reject negative percentage values."""
        with pytest.raises(ValidationError):
            SentimentAnalysis(positive=-10, neutral=60, negative=50)

    def test_sentiment_over_100(self):
        """Reject values over 100."""
        with pytest.raises(ValidationError):
            SentimentAnalysis(positive=101, neutral=0, negative=-1)


class TestEventReportCreate:
    """Tests for EventReportCreate schema."""

    def test_valid_report_create(self):
        """Valid report creation data."""
        data = EventReportCreate(
            event_name="TechConf 2025",
            event_date=date(2025, 1, 15),
            raw_feedback="Great speakers and excellent content throughout.",
            metrics={"attendance": 450},
        )
        assert data.event_name == "TechConf 2025"
        assert data.event_date == date(2025, 1, 15)

    def test_event_name_too_long(self):
        """Reject event name over 255 chars."""
        with pytest.raises(ValidationError) as exc_info:
            EventReportCreate(
                event_name="A" * 256,
                event_date=date(2025, 1, 15),
                raw_feedback="Valid feedback content here.",
            )
        assert "event_name" in str(exc_info.value)

    def test_event_name_empty(self):
        """Reject empty event name."""
        with pytest.raises(ValidationError):
            EventReportCreate(
                event_name="",
                event_date=date(2025, 1, 15),
                raw_feedback="Valid feedback content here.",
            )

    def test_future_date_rejected(self):
        """Reject event date in the future."""
        future_date = date.today() + timedelta(days=30)
        with pytest.raises(ValidationError) as exc_info:
            EventReportCreate(
                event_name="Future Event",
                event_date=future_date,
                raw_feedback="This hasn't happened yet.",
            )
        assert "future" in str(exc_info.value).lower()

    def test_today_date_accepted(self):
        """Accept event date of today."""
        data = EventReportCreate(
            event_name="Today's Event",
            event_date=date.today(),
            raw_feedback="Event happening today with good turnout.",
        )
        assert data.event_date == date.today()

    def test_feedback_too_short(self):
        """Reject feedback under 10 chars."""
        with pytest.raises(ValidationError) as exc_info:
            EventReportCreate(
                event_name="Test Event",
                event_date=date(2025, 1, 15),
                raw_feedback="Short",
            )
        assert "raw_feedback" in str(exc_info.value)

    def test_feedback_too_long(self):
        """Reject feedback over 10000 chars."""
        with pytest.raises(ValidationError):
            EventReportCreate(
                event_name="Test Event",
                event_date=date(2025, 1, 15),
                raw_feedback="A" * 10001,
            )

    def test_whitespace_only_feedback_rejected(self):
        """Reject feedback that is only whitespace."""
        with pytest.raises(ValidationError) as exc_info:
            EventReportCreate(
                event_name="Test Event",
                event_date=date(2025, 1, 15),
                raw_feedback="          ",
            )
        assert "whitespace" in str(exc_info.value).lower()

    def test_metrics_optional(self):
        """Metrics field is optional."""
        data = EventReportCreate(
            event_name="Test Event",
            event_date=date(2025, 1, 15),
            raw_feedback="Valid feedback without metrics provided.",
        )
        assert data.metrics is None


class TestEventReportUpdate:
    """Tests for EventReportUpdate schema."""

    def test_update_inherits_validators(self):
        """Update schema inherits all validators from Create."""
        future_date = date.today() + timedelta(days=30)
        with pytest.raises(ValidationError) as exc_info:
            EventReportUpdate(
                event_name="Future Event",
                event_date=future_date,
                raw_feedback="This hasn't happened yet.",
            )
        assert "future" in str(exc_info.value).lower()


class TestLLMInsightsOutput:
    """Tests for LLMInsightsOutput schema."""

    def test_valid_llm_output(self):
        """Valid LLM output data."""
        output = LLMInsightsOutput(
            ai_summary="Overall positive event with minor issues noted.",
            key_insights=["Insight 1", "Insight 2", "Insight 3"],
            sentiment_analysis=SentimentAnalysis(
                positive=70, neutral=20, negative=10
            ),
            actionable_recommendations=["Rec 1", "Rec 2", "Rec 3"],
            confidence_score=0.85,
        )
        assert output.confidence_score == 0.85
        assert len(output.key_insights) == 3

    def test_confidence_score_out_of_range(self):
        """Reject confidence score outside 0-1 range."""
        with pytest.raises(ValidationError):
            LLMInsightsOutput(
                ai_summary="Valid summary with enough characters here.",
                key_insights=["Insight 1", "Insight 2", "Insight 3"],
                sentiment_analysis=SentimentAnalysis(
                    positive=70, neutral=20, negative=10
                ),
                actionable_recommendations=["Rec 1", "Rec 2", "Rec 3"],
                confidence_score=1.5,  # Invalid
            )

    def test_too_few_insights(self):
        """Reject fewer than 3 insights."""
        with pytest.raises(ValidationError) as exc_info:
            LLMInsightsOutput(
                ai_summary="Valid summary with enough characters here.",
                key_insights=["Only one"],
                sentiment_analysis=SentimentAnalysis(
                    positive=70, neutral=20, negative=10
                ),
                actionable_recommendations=["Rec 1", "Rec 2", "Rec 3"],
                confidence_score=0.8,
            )
        assert "key_insights" in str(exc_info.value)

    def test_empty_insight_rejected(self):
        """Reject empty strings in insights list."""
        with pytest.raises(ValidationError) as exc_info:
            LLMInsightsOutput(
                ai_summary="Valid summary with enough characters here.",
                key_insights=["Valid", "", "Another"],
                sentiment_analysis=SentimentAnalysis(
                    positive=70, neutral=20, negative=10
                ),
                actionable_recommendations=["Rec 1", "Rec 2", "Rec 3"],
                confidence_score=0.8,
            )
        assert "empty" in str(exc_info.value).lower()
