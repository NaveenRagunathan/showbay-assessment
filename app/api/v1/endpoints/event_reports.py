"""
Event reports API endpoints.

Exactly 4 endpoints as specified in PRD:
- POST /event-reports: Create report with AI insights
- GET /event-reports/{id}: Retrieve report by ID
- PUT /event-reports/{id}: Update report and regenerate insights
- DELETE /event-reports/{id}: Delete report
"""

from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_api_key, get_async_session
from app.models.api_key import APIKey
from app.schemas.event_report import (
    EventReportCreate,
    EventReportUpdate,
    EventReportResponse,
)
from app.services.event_report_service import EventReportService

router = APIRouter(prefix="/event-reports", tags=["Event Reports"])


@router.post(
    "",
    response_model=EventReportResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create event report",
)
async def create_event_report(
    data: EventReportCreate,
    db: AsyncSession = Depends(get_async_session),
    api_key: APIKey = Depends(get_api_key),
) -> EventReportResponse:
    """Create a new event report with AI-generated insights."""
    service = EventReportService(db)
    report = await service.create_report(data, api_key)
    return EventReportResponse.model_validate(report)


@router.get(
    "/{report_id}",
    response_model=EventReportResponse,
    status_code=status.HTTP_200_OK,
    summary="Get event report",
)
async def get_event_report(
    report_id: UUID,
    db: AsyncSession = Depends(get_async_session),
    api_key: APIKey = Depends(get_api_key),
) -> EventReportResponse:
    """Retrieve an event report by ID."""
    service = EventReportService(db)
    report = await service.get_report(report_id)
    return EventReportResponse.model_validate(report)


@router.put(
    "/{report_id}",
    response_model=EventReportResponse,
    status_code=status.HTTP_200_OK,
    summary="Update event report",
)
async def update_event_report(
    report_id: UUID,
    data: EventReportUpdate,
    db: AsyncSession = Depends(get_async_session),
    api_key: APIKey = Depends(get_api_key),
) -> EventReportResponse:
    """Update an event report and regenerate AI insights."""
    service = EventReportService(db)
    report = await service.update_report(report_id, data)
    return EventReportResponse.model_validate(report)


@router.delete(
    "/{report_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete event report",
)
async def delete_event_report(
    report_id: UUID,
    db: AsyncSession = Depends(get_async_session),
    api_key: APIKey = Depends(get_api_key),
) -> None:
    """Permanently delete an event report."""
    service = EventReportService(db)
    await service.delete_report(report_id)
