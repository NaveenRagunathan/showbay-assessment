"""
Unit tests for event report service.

Tests:
- Create report with mocked LLM
- Read report
- Update and regenerate
- Delete report
- Status handling on LLM failures
"""

from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.models.api_key import APIKey
from app.models.event_report import EventReport
from app.schemas.event_report import EventReportCreate, EventReportUpdate
from app.services.event_report_service import EventReportService
from tests.conftest import MockLLMService


class TestEventReportServiceCreate:
    """Tests for creating event reports."""

    @pytest.mark.asyncio
    async def test_create_report_success(
        self,
        test_session: AsyncSession,
        test_api_key: APIKey,
        mock_llm_service: MockLLMService,
    ):
        """Successfully create report with AI insights."""
        service = EventReportService(test_session, mock_llm_service)
        
        data = EventReportCreate(
            event_name="Test Conference",
            event_date=date(2025, 1, 15),
            raw_feedback="Great event with awesome speakers!",
            metrics={"attendance": 200},
        )
        
        report = await service.create_report(data, test_api_key)
        
        assert report.id is not None
        assert report.event_name == "Test Conference"
        assert report.status == "completed"
        assert report.ai_summary is not None
        assert report.key_insights is not None
        assert len(report.key_insights) == 3
        assert report.confidence_score == Decimal("0.85")
        assert report.created_by_key_id == test_api_key.id

    @pytest.mark.asyncio
    async def test_create_report_llm_failure_sets_status(
        self,
        test_session: AsyncSession,
        test_api_key: APIKey,
        failing_llm_service: MockLLMService,
    ):
        """LLM failure sets processing_failed status."""
        service = EventReportService(test_session, failing_llm_service)
        
        data = EventReportCreate(
            event_name="Test Conference",
            event_date=date(2025, 1, 15),
            raw_feedback="Feedback for a failing LLM test case.",
        )
        
        report = await service.create_report(data, test_api_key)
        
        assert report.status == "processing_failed"
        assert report.ai_summary is None
        assert report.key_insights is None

    @pytest.mark.asyncio
    async def test_create_report_parsing_error_status(
        self,
        test_session: AsyncSession,
        test_api_key: APIKey,
        parsing_error_llm_service: MockLLMService,
    ):
        """Parsing error sets parsing_error status."""
        service = EventReportService(test_session, parsing_error_llm_service)
        
        data = EventReportCreate(
            event_name="Test Conference",
            event_date=date(2025, 1, 15),
            raw_feedback="Feedback for a parsing error test case.",
        )
        
        report = await service.create_report(data, test_api_key)
        
        assert report.status == "parsing_error"


class TestEventReportServiceRead:
    """Tests for reading event reports."""

    @pytest.mark.asyncio
    async def test_get_existing_report(
        self,
        test_session: AsyncSession,
        existing_report: EventReport,
    ):
        """Successfully retrieve existing report."""
        service = EventReportService(test_session)
        
        report = await service.get_report(existing_report.id)
        
        assert report.id == existing_report.id
        assert report.event_name == existing_report.event_name

    @pytest.mark.asyncio
    async def test_get_nonexistent_report(self, test_session: AsyncSession):
        """Raise NotFoundError for nonexistent report."""
        service = EventReportService(test_session)
        
        with pytest.raises(NotFoundError) as exc_info:
            await service.get_report(str(uuid4()))
        
        assert "not found" in exc_info.value.detail.lower()


class TestEventReportServiceUpdate:
    """Tests for updating event reports."""

    @pytest.mark.asyncio
    async def test_update_report_regenerates_insights(
        self,
        test_session: AsyncSession,
        existing_report: EventReport,
        mock_llm_service: MockLLMService,
    ):
        """Update always regenerates AI insights."""
        service = EventReportService(test_session, mock_llm_service)
        original_summary = existing_report.ai_summary
        
        data = EventReportUpdate(
            event_name="Updated Conference Name",
            event_date=date(2025, 1, 10),
            raw_feedback="Updated feedback with new information.",
        )
        
        report = await service.update_report(existing_report.id, data)
        
        assert report.event_name == "Updated Conference Name"
        assert report.ai_summary != original_summary  # Regenerated
        assert mock_llm_service.call_count == 1

    @pytest.mark.asyncio
    async def test_update_nonexistent_report(
        self,
        test_session: AsyncSession,
        mock_llm_service: MockLLMService,
    ):
        """Raise NotFoundError for nonexistent report."""
        service = EventReportService(test_session, mock_llm_service)
        
        data = EventReportUpdate(
            event_name="Test",
            event_date=date(2025, 1, 15),
            raw_feedback="This should fail because report doesn't exist.",
        )
        
        with pytest.raises(NotFoundError):
            await service.update_report(str(uuid4()), data)


class TestEventReportServiceDelete:
    """Tests for deleting event reports."""

    @pytest.mark.asyncio
    async def test_delete_existing_report(
        self,
        test_session: AsyncSession,
        existing_report: EventReport,
    ):
        """Successfully delete existing report."""
        service = EventReportService(test_session)
        report_id = existing_report.id
        
        await service.delete_report(report_id)
        
        # Verify deleted
        with pytest.raises(NotFoundError):
            await service.get_report(report_id)

    @pytest.mark.asyncio
    async def test_delete_nonexistent_report(self, test_session: AsyncSession):
        """Raise NotFoundError for nonexistent report."""
        service = EventReportService(test_session)
        
        with pytest.raises(NotFoundError):
            await service.delete_report(str(uuid4()))
