"""
Database connection and session management.

Provides:
- SQLAlchemy async engine
- Async session factory
- Base class for ORM models
- Dependency for FastAPI injection
"""

from typing import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.core.config import get_settings


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""
    pass


def get_async_engine():
    """
    Create async SQLAlchemy engine.

    Converts standard PostgreSQL URL to async format.
    """
    settings = get_settings()
    # Convert postgresql:// to postgresql+asyncpg://
    db_url = settings.DATABASE_URL
    if db_url.startswith("postgresql://"):
        db_url = db_url.replace("postgresql://", "postgresql+asyncpg://", 1)
    
    return create_async_engine(
        db_url,
        echo=False,  # Never log SQL with data - security risk
        pool_pre_ping=True,
    )


def get_async_session_factory():
    """Create async session factory."""
    engine = get_async_engine()
    return async_sessionmaker(
        engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )


async def get_async_session() -> AsyncGenerator[AsyncSession, None]:
    """
    Dependency that provides an async database session.

    Yields a session and ensures it's closed after use.
    Used with FastAPI's Depends() for automatic injection.

    Usage:
        @router.get("/items")
        async def get_items(db: AsyncSession = Depends(get_async_session)):
            ...
    """
    session_factory = get_async_session_factory()
    async with session_factory() as session:
        try:
            yield session
        finally:
            await session.close()
