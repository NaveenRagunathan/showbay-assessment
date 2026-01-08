"""
Unit tests for auth service.

Tests:
- API key validation
- Rate limiting logic
- Rate limit window reset
"""

from datetime import datetime, timezone, timedelta

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AuthenticationError, RateLimitExceededError
from app.models.api_key import APIKey
from app.services.auth_service import AuthService
from tests.conftest import TEST_API_KEY_RAW


class TestAuthServiceValidation:
    """Tests for API key validation in AuthService."""

    @pytest.mark.asyncio
    async def test_validate_valid_key(
        self,
        test_session: AsyncSession,
        test_api_key: APIKey,
    ):
        """Valid API key passes validation."""
        service = AuthService(test_session)
        result = await service.validate_api_key(TEST_API_KEY_RAW)
        
        assert result.id == test_api_key.id
        assert result.is_active is True

    @pytest.mark.asyncio
    async def test_validate_missing_key(self, test_session: AsyncSession):
        """Missing API key raises AuthenticationError."""
        service = AuthService(test_session)
        
        with pytest.raises(AuthenticationError) as exc_info:
            await service.validate_api_key(None)
        
        assert "Missing" in exc_info.value.detail

    @pytest.mark.asyncio
    async def test_validate_empty_key(self, test_session: AsyncSession):
        """Empty API key raises AuthenticationError."""
        service = AuthService(test_session)
        
        with pytest.raises(AuthenticationError) as exc_info:
            await service.validate_api_key("")
        
        # Empty string triggers "Missing" error, not format error
        assert "Missing" in exc_info.value.detail or "format" in exc_info.value.detail.lower()

    @pytest.mark.asyncio
    async def test_validate_invalid_format_key(self, test_session: AsyncSession):
        """Malformed API key raises AuthenticationError."""
        service = AuthService(test_session)
        
        with pytest.raises(AuthenticationError) as exc_info:
            await service.validate_api_key("not_a_valid_key")
        
        assert "format" in exc_info.value.detail.lower()

    @pytest.mark.asyncio
    async def test_validate_nonexistent_key(self, test_session: AsyncSession):
        """Non-existent API key raises AuthenticationError."""
        service = AuthService(test_session)
        
        # Valid format but doesn't exist in database (32 hex chars after prefix)
        fake_key = "test_00000000000000000000000000000000"
        
        with pytest.raises(AuthenticationError) as exc_info:
            await service.validate_api_key(fake_key)
        
        assert "Invalid" in exc_info.value.detail

    @pytest.mark.asyncio
    async def test_validate_inactive_key(
        self,
        test_session: AsyncSession,
        inactive_api_key: APIKey,
    ):
        """Inactive API key raises AuthenticationError."""
        service = AuthService(test_session)
        
        # Use the actual key that matches the fixture
        with pytest.raises(AuthenticationError) as exc_info:
            await service.validate_api_key("test_11111111111111111111111111111111")
        
        assert "Invalid" in exc_info.value.detail


class TestRateLimiting:
    """Tests for rate limiting in AuthService."""

    @pytest.mark.asyncio
    async def test_rate_limit_exceeded(
        self,
        test_session: AsyncSession,
        rate_limited_api_key: APIKey,
    ):
        """Request over rate limit raises RateLimitExceededError."""
        service = AuthService(test_session)
        
        # Use the key that matches the rate_limited fixture
        with pytest.raises(RateLimitExceededError) as exc_info:
            await service.validate_api_key("test_22222222222222222222222222222222")
        
        assert "Rate limit" in exc_info.value.detail
        assert exc_info.value.retry_after_minutes is not None

    @pytest.mark.asyncio
    async def test_rate_limit_increments_count(
        self,
        test_session: AsyncSession,
        test_api_key: APIKey,
    ):
        """Successful validation increments request count."""
        service = AuthService(test_session)
        initial_count = test_api_key.request_count
        
        await service.validate_api_key(TEST_API_KEY_RAW)
        
        # Refresh to get updated value
        await test_session.refresh(test_api_key)
        assert test_api_key.request_count == initial_count + 1

    @pytest.mark.asyncio
    async def test_rate_limit_updates_last_used(
        self,
        test_session: AsyncSession,
        test_api_key: APIKey,
    ):
        """Successful validation updates last_used_at."""
        service = AuthService(test_session)
        
        await service.validate_api_key(TEST_API_KEY_RAW)
        
        await test_session.refresh(test_api_key)
        assert test_api_key.last_used_at is not None

    @pytest.mark.asyncio
    async def test_rate_limit_window_reset(
        self,
        test_session: AsyncSession,
    ):
        """Rate limit resets after window expires."""
        from app.core.security import hash_api_key
        
        # Create key at limit but with old last_used_at (window expired)
        old_time = datetime.now(timezone.utc) - timedelta(hours=2)
        test_key = "test_33333333333333333333333333333333"
        api_key = APIKey(
            id=str(__import__("uuid").uuid4()),  # String UUID
            key_hash=hash_api_key(test_key),
            key_prefix="test_33333333",
            name="Window Reset Key",
            is_active=True,
            rate_limit_per_hour=5,
            request_count=5,  # At limit
            last_used_at=old_time,  # But window expired
        )
        test_session.add(api_key)
        await test_session.commit()
        
        service = AuthService(test_session)
        
        # Should succeed because window expired
        result = await service.validate_api_key(test_key)
        
        assert result.id == api_key.id
        # Count should be reset to 1
        await test_session.refresh(api_key)
        assert api_key.request_count == 1
