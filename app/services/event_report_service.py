"""
Event report service layer.

Handles all business logic for event reports:
- Create (POST): Save source data, call LLM, store insights
- Read (GET): Retrieve report by ID
- Update (PUT): Update source data, regenerate insights
- Delete (DELETE): Remove report

Separates business logic from API layer for testability.
"""

import logging
from typing import Optional
from typing import Union
from uuid import UUID

from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError, LLMServiceError
from app.models.api_key import APIKey
from app.models.event_report import EventReport
from app.schemas.event_report import (
    EventReportCreate,
    EventReportUpdate,
    EventReportResponse,
    LLMInsightsOutput,
)
from app.services.llm_service import LLMService

logger = logging.getLogger(__name__)


class EventReportService:
    """Service for managing event reports with AI-generated insights."""

    def __init__(
        self,
        db: AsyncSession,
        llm_service: Optional[LLMService] = None,
    ):
        """
        Initialize event report service.

        Args:
            db: Async database session
            llm_service: Optional LLM service (created if not provided)
        """
        self.db = db
        self._llm_service = llm_service

    @property
    def llm_service(self) -> LLMService:
        """Lazy initialization of LLM service."""
        if self._llm_service is None:
            self._llm_service = LLMService()
        return self._llm_service

    async def create_report(
        self,
        data: EventReportCreate,
        api_key: APIKey,
    ) -> EventReport:
        """
        Create a new event report with AI-generated insights.

        Steps:
        1. Create report record with source data
        2. Call LLM to generate insights
        3. Update report with insights OR set failure status
        4. Commit transaction

        Args:
            data: Validated request data
            api_key: Authenticated API key (for audit trail)

        Returns:
            Created EventReport with insights (or failure status)
        """
        # Create initial report with source data
        report = EventReport(
            event_name=data.event_name,
            event_date=data.event_date,
            raw_feedback=data.raw_feedback,
            metrics=data.metrics,
            created_by_key_id=api_key.id,
            status="completed",  # Optimistic, will update if fails
        )

        self.db.add(report)
        
        # Generate insights with LLM
        await self._generate_and_apply_insights(report, data)

        # Commit the transaction
        await self.db.commit()
        await self.db.refresh(report)

        logger.info(
            f"Created report {report.id} for event '{data.event_name}' "
            f"with status '{report.status}'"
        )

        return report

    async def get_report(self, report_id: Union[str, UUID]) -> EventReport:
        """
        Retrieve an event report by ID.

        Args:
            report_id: UUID of the report

        Returns:
            EventReport if found

        Raises:
            NotFoundError: If report doesn't exist
        """
        # Convert UUID to string if needed (models use String IDs)
        report_id_str = str(report_id)
        stmt = select(EventReport).where(EventReport.id == report_id_str)
        result = await self.db.execute(stmt)
        report = result.scalar_one_or_none()

        if not report:
            raise NotFoundError("Event report", str(report_id))

        return report

    async def update_report(
        self,
        report_id: Union[str, UUID],
        data: EventReportUpdate,
    ) -> EventReport:
        """
        Update an event report and regenerate AI insights.

        Design decision: Always regenerate insights on update.
        - Ensures consistency between source data and insights
        - Trade-off: Extra LLM cost, but guarantees data integrity

        Args:
            report_id: UUID of the report to update
            data: Validated update data

        Returns:
            Updated EventReport with new insights

        Raises:
            NotFoundError: If report doesn't exist
        """
        # Fetch existing report
        report = await self.get_report(report_id)

        # Update source data
        report.event_name = data.event_name
        report.event_date = data.event_date
        report.raw_feedback = data.raw_feedback
        report.metrics = data.metrics
        report.status = "completed"  # Reset status for regeneration

        # Regenerate insights
        await self._generate_and_apply_insights(report, data)

        # Commit the transaction
        await self.db.commit()
        await self.db.refresh(report)

        logger.info(
            f"Updated report {report.id} with status '{report.status}'"
        )

        return report

    async def delete_report(self, report_id: Union[str, UUID]) -> None:
        """
        Permanently delete an event report.

        Args:
            report_id: UUID of the report to delete

        Raises:
            NotFoundError: If report doesn't exist
        """
        # Verify report exists first
        await self.get_report(report_id)

        # Delete the report
        # Convert UUID to string if needed
        report_id_str = str(report_id)
        stmt = delete(EventReport).where(EventReport.id == report_id_str)
        await self.db.execute(stmt)
        await self.db.commit()

        logger.info(f"Deleted report {report_id}")

    async def _generate_and_apply_insights(
        self,
        report: EventReport,
        data: EventReportCreate | EventReportUpdate,
    ) -> None:
        """
        Generate LLM insights and apply to report.

        Handles failures gracefully:
        - LLM timeout/error → status = "processing_failed"
        - Invalid JSON response → status = "parsing_error"

        Args:
            report: The report to update with insights
            data: Source data for LLM prompt
        """
        try:
            insights, processing_time_ms = await self.llm_service.generate_insights(
                event_name=data.event_name,
                event_date=str(data.event_date),
                raw_feedback=data.raw_feedback,
                metrics=data.metrics,
            )

            # Apply insights to report
            self._apply_insights(report, insights, processing_time_ms)

        except LLMServiceError as e:
            logger.warning(f"LLM processing failed for report {report.id}: {e}")
            self._set_failure_status(report, e)

    def _apply_insights(
        self,
        report: EventReport,
        insights: LLMInsightsOutput,
        processing_time_ms: int,
    ) -> None:
        """
        Apply validated LLM insights to a report.

        Args:
            report: The report to update
            insights: Validated insights from LLM
            processing_time_ms: Time taken for LLM call
        """
        report.ai_summary = insights.ai_summary
        report.key_insights = insights.key_insights
        report.sentiment_analysis = insights.sentiment_analysis.model_dump()
        report.actionable_recommendations = insights.actionable_recommendations
        report.confidence_score = insights.confidence_score
        report.processing_time_ms = processing_time_ms
        report.status = "completed"

    def _set_failure_status(
        self,
        report: EventReport,
        error: LLMServiceError,
    ) -> None:
        """
        Set appropriate failure status based on error type.

        Args:
            report: The report to update
            error: The LLM service error
        """
        error_msg = str(error.detail).lower()

        # Determine failure type
        if "invalid json" in error_msg or "validation failed" in error_msg:
            report.status = "parsing_error"
        else:
            report.status = "processing_failed"

        # Clear any partial insights
        report.ai_summary = None
        report.key_insights = None
        report.sentiment_analysis = None
        report.actionable_recommendations = None
        report.confidence_score = None
        report.processing_time_ms = None


def convert_to_response(report: EventReport) -> EventReportResponse:
    """
    Convert ORM model to Pydantic response.

    Handles sentiment_analysis dict → SentimentAnalysis model conversion.

    Args:
        report: SQLAlchemy EventReport model

    Returns:
        Pydantic EventReportResponse
    """
    return EventReportResponse.model_validate(report)
