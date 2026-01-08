"""
FastAPI dependencies for dependency injection.

Provides:
- Database session management
- API key authentication

Dependencies are injected into endpoint functions using FastAPI's Depends().
"""

from typing import Annotated, Optional

from fastapi import Depends, Header
from fastapi.security import APIKeyHeader
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import TEST_API_KEY
from app.core.database import get_async_session
from app.models.api_key import APIKey
from app.services.auth_service import AuthService

# Re-export for convenience
__all__ = ["get_async_session", "get_api_key", "AsyncSessionDep", "APIKeyDep"]

# Type alias for cleaner endpoint signatures
AsyncSessionDep = Annotated[AsyncSession, Depends(get_async_session)]

# API Key header with test key prominently displayed in Swagger UI
api_key_header = APIKeyHeader(
    name="X-API-Key",
    description=f"""
🔑 **API Key Authentication Required**

For testing, use this pre-seeded key:
```
{TEST_API_KEY}
```

Copy and paste the above key into the value field.
""",
    auto_error=False,  # We handle errors ourselves for better messages
)


async def get_api_key(
    x_api_key: Annotated[Optional[str], Depends(api_key_header)] = None,
    db: AsyncSession = Depends(get_async_session),
) -> APIKey:
    """
    Dependency that validates API key from request header.

    Handles: key extraction, format validation, active status check,
    rate limit enforcement, and usage stats update.

    Raises:
        AuthenticationError: 401 if key is missing, invalid, or inactive
        RateLimitExceededError: 429 if rate limit exceeded
    """
    auth_service = AuthService(db)
    return await auth_service.validate_api_key(x_api_key)


# Type alias for cleaner endpoint signatures
APIKeyDep = Annotated[APIKey, Depends(get_api_key)]
