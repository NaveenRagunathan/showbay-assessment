"""
Integration tests for API endpoints.

Tests:
- All 4 CRUD endpoints
- Authentication (401 responses)
- Rate limiting (429 responses)
- Validation errors (422 responses)
- Not found (404 responses)
"""

from uuid import uuid4

import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_async_session
from app.main import app
from app.models.api_key import APIKey
from tests.conftest import TEST_API_KEY_RAW


@pytest_asyncio.fixture
async def integration_client(
    test_session: AsyncSession,
    test_api_key: APIKey,
) -> AsyncClient:
    """Create test client with mocked dependencies for integration tests."""
    
    async def override_get_session():
        yield test_session
    
    app.dependency_overrides[get_async_session] = override_get_session
    
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
    
    app.dependency_overrides.clear()


class TestCreateEndpoint:
    """Integration tests for POST /event-reports."""

    @pytest.mark.asyncio
    async def test_create_report_success(
        self,
        integration_client: AsyncClient,
        test_api_key: APIKey,
        valid_report_data: dict,
    ):
        """201 Created on successful report creation."""
        response = await integration_client.post(
            "/event-reports",
            json=valid_report_data,
            headers={"X-API-Key": TEST_API_KEY_RAW},
        )
        
        assert response.status_code == 201
        data = response.json()
        assert data["event_name"] == valid_report_data["event_name"]
        # Status may be completed or processing_failed depending on mock
        assert data["status"] in ["completed", "processing_failed"]
        assert "id" in data

    @pytest.mark.asyncio
    async def test_create_report_missing_api_key(
        self,
        integration_client: AsyncClient,
        valid_report_data: dict,
    ):
        """401 Unauthorized when API key missing."""
        response = await integration_client.post(
            "/event-reports",
            json=valid_report_data,
        )
        
        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_create_report_invalid_api_key(
        self,
        integration_client: AsyncClient,
        valid_report_data: dict,
    ):
        """401 Unauthorized when API key invalid."""
        response = await integration_client.post(
            "/event-reports",
            json=valid_report_data,
            headers={"X-API-Key": "invalid_key"},
        )
        
        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_create_report_validation_error_future_date(
        self,
        integration_client: AsyncClient,
        test_api_key: APIKey,
        invalid_report_data_future_date: dict,
    ):
        """422 Unprocessable Entity on validation error."""
        response = await integration_client.post(
            "/event-reports",
            json=invalid_report_data_future_date,
            headers={"X-API-Key": TEST_API_KEY_RAW},
        )
        
        assert response.status_code == 422
        assert "detail" in response.json()

    @pytest.mark.asyncio
    async def test_create_report_validation_error_short_feedback(
        self,
        integration_client: AsyncClient,
        test_api_key: APIKey,
        invalid_report_data_short_feedback: dict,
    ):
        """422 Unprocessable Entity for too short feedback."""
        response = await integration_client.post(
            "/event-reports",
            json=invalid_report_data_short_feedback,
            headers={"X-API-Key": TEST_API_KEY_RAW},
        )
        
        assert response.status_code == 422


class TestGetEndpoint:
    """Integration tests for GET /event-reports/{id}."""

    @pytest.mark.asyncio
    async def test_get_report_success(
        self,
        integration_client: AsyncClient,
        test_api_key: APIKey,
        valid_report_data: dict,
    ):
        """200 OK on successful retrieval."""
        # Create a report first via POST
        create_response = await integration_client.post(
            "/event-reports",
            json=valid_report_data,
            headers={"X-API-Key": TEST_API_KEY_RAW},
        )
        assert create_response.status_code == 201
        created_id = create_response.json()["id"]
        
        # Now GET it
        response = await integration_client.get(
            f"/event-reports/{created_id}",
            headers={"X-API-Key": TEST_API_KEY_RAW},
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == created_id

    @pytest.mark.asyncio
    async def test_get_report_not_found(
        self,
        integration_client: AsyncClient,
        test_api_key: APIKey,
    ):
        """404 Not Found for nonexistent report."""
        response = await integration_client.get(
            f"/event-reports/{uuid4()}",
            headers={"X-API-Key": TEST_API_KEY_RAW},
        )
        
        assert response.status_code == 404
        assert "not found" in response.json()["detail"].lower()

    @pytest.mark.asyncio
    async def test_get_report_invalid_uuid(
        self,
        integration_client: AsyncClient,
        test_api_key: APIKey,
    ):
        """422 Unprocessable Entity for invalid UUID."""
        response = await integration_client.get(
            "/event-reports/not-a-uuid",
            headers={"X-API-Key": TEST_API_KEY_RAW},
        )
        
        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_get_report_requires_auth(
        self,
        integration_client: AsyncClient,
    ):
        """401 Unauthorized without API key."""
        response = await integration_client.get(
            f"/event-reports/{uuid4()}",
        )
        
        assert response.status_code == 401


class TestUpdateEndpoint:
    """Integration tests for PUT /event-reports/{id}."""

    @pytest.mark.asyncio
    async def test_update_report_success(
        self,
        integration_client: AsyncClient,
        test_api_key: APIKey,
        valid_report_data: dict,
    ):
        """200 OK on successful update."""
        # Create a report first
        create_response = await integration_client.post(
            "/event-reports",
            json=valid_report_data,
            headers={"X-API-Key": TEST_API_KEY_RAW},
        )
        assert create_response.status_code == 201
        created_id = create_response.json()["id"]
        
        # Update it
        update_data = {
            "event_name": "Updated Event Name",
            "event_date": "2025-01-10",
            "raw_feedback": "Updated feedback with new content for testing.",
            "metrics": {"attendance": 300},
        }
        
        response = await integration_client.put(
            f"/event-reports/{created_id}",
            json=update_data,
            headers={"X-API-Key": TEST_API_KEY_RAW},
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["event_name"] == "Updated Event Name"

    @pytest.mark.asyncio
    async def test_update_report_not_found(
        self,
        integration_client: AsyncClient,
        test_api_key: APIKey,
        valid_report_data: dict,
    ):
        """404 Not Found for nonexistent report."""
        response = await integration_client.put(
            f"/event-reports/{uuid4()}",
            json=valid_report_data,
            headers={"X-API-Key": TEST_API_KEY_RAW},
        )
        
        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_update_report_requires_auth(
        self,
        integration_client: AsyncClient,
        valid_report_data: dict,
    ):
        """401 Unauthorized without API key."""
        response = await integration_client.put(
            f"/event-reports/{uuid4()}",
            json=valid_report_data,
        )
        
        assert response.status_code == 401


class TestDeleteEndpoint:
    """Integration tests for DELETE /event-reports/{id}."""

    @pytest.mark.asyncio
    async def test_delete_report_success(
        self,
        integration_client: AsyncClient,
        test_api_key: APIKey,
        valid_report_data: dict,
    ):
        """204 No Content on successful deletion."""
        # Create a report first
        create_response = await integration_client.post(
            "/event-reports",
            json=valid_report_data,
            headers={"X-API-Key": TEST_API_KEY_RAW},
        )
        assert create_response.status_code == 201
        created_id = create_response.json()["id"]
        
        # Delete it
        response = await integration_client.delete(
            f"/event-reports/{created_id}",
            headers={"X-API-Key": TEST_API_KEY_RAW},
        )
        
        assert response.status_code == 204
        assert response.content == b""
        
        # Verify deleted
        get_response = await integration_client.get(
            f"/event-reports/{created_id}",
            headers={"X-API-Key": TEST_API_KEY_RAW},
        )
        assert get_response.status_code == 404

    @pytest.mark.asyncio
    async def test_delete_report_not_found(
        self,
        integration_client: AsyncClient,
        test_api_key: APIKey,
    ):
        """404 Not Found for nonexistent report."""
        response = await integration_client.delete(
            f"/event-reports/{uuid4()}",
            headers={"X-API-Key": TEST_API_KEY_RAW},
        )
        
        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_delete_report_requires_auth(
        self,
        integration_client: AsyncClient,
    ):
        """401 Unauthorized without API key."""
        response = await integration_client.delete(
            f"/event-reports/{uuid4()}",
        )
        
        assert response.status_code == 401


class TestRateLimiting:
    """Integration tests for rate limiting."""

    @pytest.mark.asyncio
    async def test_rate_limit_exceeded(
        self,
        integration_client: AsyncClient,
        rate_limited_api_key: APIKey,
    ):
        """429 Too Many Requests when rate limit exceeded."""
        response = await integration_client.get(
            f"/event-reports/{uuid4()}",
            headers={"X-API-Key": "test_22222222222222222222222222222222"},
        )
        
        assert response.status_code == 429
        assert "rate limit" in response.json()["detail"].lower()
