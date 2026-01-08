"""
Authentication service for API key validation and rate limiting.

Handles:
- API key lookup by hash
- Active status verification
- Rate limit enforcement with rolling window
- Usage tracking (request count, last used timestamp)
"""

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import AuthenticationError, RateLimitExceededError
from app.core.security import hash_api_key, validate_api_key_format
from app.models.api_key import APIKey


class AuthService:
    """Service for API key authentication and rate limiting."""

    def __init__(self, db: AsyncSession):
        """
        Initialize auth service.

        Args:
            db: Async database session
        """
        self.db = db
        self.settings = get_settings()

    async def validate_api_key(self, raw_key: Optional[str]) -> APIKey:
        """
        Validate an API key and enforce rate limits.

        This is the main entry point for request authentication.
        Called by the API key dependency on every protected endpoint.

        Args:
            raw_key: The raw API key from X-API-Key header

        Returns:
            The validated APIKey model instance

        Raises:
            AuthenticationError: If key is missing, invalid, or inactive
            RateLimitExceededError: If rate limit is exceeded
        """
        # Step 1: Check if key is provided
        if not raw_key:
            raise AuthenticationError("Missing API key. Provide X-API-Key header.")

        # Step 2: Quick format validation (avoid DB lookup for malformed keys)
        if not validate_api_key_format(raw_key):
            raise AuthenticationError("Invalid API key format.")

        # Step 3: Hash and lookup
        key_hash = hash_api_key(raw_key)
        api_key = await self._get_api_key_by_hash(key_hash)

        if not api_key:
            raise AuthenticationError("Invalid or inactive API key.")

        # Step 4: Check rate limit
        await self._check_rate_limit(api_key)

        # Step 5: Update usage stats
        await self._update_usage_stats(api_key)

        return api_key

    async def _get_api_key_by_hash(self, key_hash: str) -> Optional[APIKey]:
        """
        Look up an active API key by its hash.

        Args:
            key_hash: SHA-256 hash of the API key

        Returns:
            APIKey if found and active, None otherwise
        """
        stmt = select(APIKey).where(
            APIKey.key_hash == key_hash,
            APIKey.is_active == True  # noqa: E712
        )
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def _check_rate_limit(self, api_key: APIKey) -> None:
        """
        Check if API key has exceeded its rate limit.

        Uses rolling window logic:
        - If last_used_at is older than window, reset count
        - If count >= limit, reject request

        Args:
            api_key: The API key to check

        Raises:
            RateLimitExceededError: If rate limit exceeded
        """
        now = datetime.now(timezone.utc)
        window_seconds = self.settings.RATE_LIMIT_WINDOW_SECONDS

        # Check if we need to reset the window
        if self._should_reset_window(api_key.last_used_at, window_seconds):
            # Window expired, will reset count in _update_usage_stats
            return

        # Check if limit exceeded
        if api_key.request_count >= api_key.rate_limit_per_hour:
            # Calculate retry time
            if api_key.last_used_at:
                elapsed = (now - api_key.last_used_at.replace(tzinfo=timezone.utc)).total_seconds()
                remaining_seconds = window_seconds - elapsed
                retry_minutes = max(1, int(remaining_seconds / 60))
            else:
                retry_minutes = 60
            raise RateLimitExceededError(retry_after_minutes=retry_minutes)

    def _should_reset_window(
        self, last_used_at: Optional[datetime], window_seconds: int
    ) -> bool:
        """
        Determine if the rate limit window should be reset.

        Args:
            last_used_at: Timestamp of last API call
            window_seconds: Window duration in seconds

        Returns:
            True if window should be reset, False otherwise
        """
        if last_used_at is None:
            return True
        
        now = datetime.now(timezone.utc)
        last_used_utc = last_used_at.replace(tzinfo=timezone.utc) if last_used_at.tzinfo is None else last_used_at
        elapsed = (now - last_used_utc).total_seconds()
        return elapsed > window_seconds

    async def _update_usage_stats(self, api_key: APIKey) -> None:
        """
        Update API key usage statistics.

        Increments request count and updates last_used_at.
        Resets count if window has expired.

        Args:
            api_key: The API key to update
        """
        now = datetime.now(timezone.utc)
        window_seconds = self.settings.RATE_LIMIT_WINDOW_SECONDS

        # Determine new count
        if self._should_reset_window(api_key.last_used_at, window_seconds):
            new_count = 1  # Reset to 1 (this request)
        else:
            new_count = api_key.request_count + 1

        # Update in database
        stmt = (
            update(APIKey)
            .where(APIKey.id == api_key.id)
            .values(
                request_count=new_count,
                last_used_at=now
            )
        )
        await self.db.execute(stmt)
        await self.db.commit()

        # Update in-memory object for consistency
        api_key.request_count = new_count
        api_key.last_used_at = now
