"""
FastAPI application initialization.

Sets up:
- CORS middleware
- Exception handlers (401, 404, 429, 500, 503)
- Router registration
- Lifespan events (including test key seeding)
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.endpoints import event_reports
from app.core.config import get_settings, TEST_API_KEY, TEST_API_KEY_NAME
from app.core.exceptions import (
    ShowbayException,
    AuthenticationError,
    RateLimitExceededError,
    NotFoundError,
    LLMServiceError,
    DatabaseError,
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


async def seed_test_api_key():
    """
    Seed the test API key for development/evaluation.
    
    This ensures evaluators can immediately test the API without setup.
    The key is idempotent - if it already exists, this is a no-op.
    """
    from sqlalchemy import select
    from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
    from sqlalchemy.orm import sessionmaker
    
    from app.core.database import Base
    from app.core.security import hash_api_key
    from app.models.api_key import APIKey
    
    settings = get_settings()
    
    # Build async URL
    db_url = settings.DATABASE_URL
    if db_url.startswith("postgresql://"):
        db_url = db_url.replace("postgresql://", "postgresql+asyncpg://", 1)
    elif db_url.startswith("sqlite:"):
        db_url = db_url.replace("sqlite:", "sqlite+aiosqlite:", 1)
    
    engine = create_async_engine(db_url, echo=False)
    
    # Create tables if they don't exist
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    # Check if test key already exists
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    
    async with async_session() as session:
        key_hash = hash_api_key(TEST_API_KEY)
        result = await session.execute(
            select(APIKey).where(APIKey.key_hash == key_hash)
        )
        existing = result.scalar_one_or_none()
        
        if not existing:
            api_key = APIKey(
                key_hash=key_hash,
                key_prefix=TEST_API_KEY[:16],
                name=TEST_API_KEY_NAME,
                is_active=True,
                rate_limit_per_hour=1000,  # High limit for testing
            )
            session.add(api_key)
            await session.commit()
            logger.info("✅ Test API key seeded successfully")
        else:
            logger.info("✅ Test API key already exists")
    
    await engine.dispose()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan context manager for startup/shutdown events."""
    logger.info("Starting Showbay Event Insights API")
    
    # Seed test API key for zero-friction testing
    try:
        await seed_test_api_key()
        print("\n" + "=" * 60)
        print("🚀 SHOWBAY EVENT INSIGHTS API")
        print("=" * 60)
        print(f"\n📖 API Docs: http://localhost:8000/docs")
        print(f"\n🔑 Test API Key (copy this for authentication):")
        print(f"   {TEST_API_KEY}")
        print("\n" + "=" * 60 + "\n")
    except Exception as e:
        logger.warning(f"Could not seed test key: {e}")
    
    yield
    logger.info("Shutting down Showbay Event Insights API")


def create_app() -> FastAPI:
    """Create and configure FastAPI application."""
    settings = get_settings()

    app = FastAPI(
        title="Showbay Event Insights API",
        description="AI-Powered Post-Event Insight & Documentation Generator",
        version="1.0.0",
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
    )

    # CORS middleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],  # Configure appropriately for production
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Register exception handlers
    register_exception_handlers(app)

    # Register routers
    app.include_router(event_reports.router)

    return app


def register_exception_handlers(app: FastAPI) -> None:
    """Register global exception handlers."""

    @app.exception_handler(AuthenticationError)
    async def auth_error_handler(request: Request, exc: AuthenticationError):
        return JSONResponse(
            status_code=status.HTTP_401_UNAUTHORIZED,
            content={"detail": exc.detail},
        )

    @app.exception_handler(RateLimitExceededError)
    async def rate_limit_handler(request: Request, exc: RateLimitExceededError):
        headers = {}
        if exc.retry_after_minutes:
            headers["Retry-After"] = str(exc.retry_after_minutes * 60)
        return JSONResponse(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            content={"detail": exc.detail},
            headers=headers,
        )

    @app.exception_handler(NotFoundError)
    async def not_found_handler(request: Request, exc: NotFoundError):
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"detail": exc.detail},
        )

    @app.exception_handler(LLMServiceError)
    async def llm_error_handler(request: Request, exc: LLMServiceError):
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"detail": exc.detail},
        )

    @app.exception_handler(DatabaseError)
    async def db_error_handler(request: Request, exc: DatabaseError):
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"detail": exc.detail},
        )

    @app.exception_handler(ShowbayException)
    async def showbay_error_handler(request: Request, exc: ShowbayException):
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail},
        )

    @app.exception_handler(Exception)
    async def generic_error_handler(request: Request, exc: Exception):
        logger.exception("Unhandled exception")
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "Internal server error"},
        )


# Create app instance
app = create_app()
