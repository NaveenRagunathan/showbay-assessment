"""
Pytest fixtures for test suite.

Provides:
- Test database with async SQLite
- Mock LLM service
- Test API keys (valid and invalid)
- FastAPI test client
"""

import asyncio
from datetime import datetime, date as dt_date, timezone
from typing import AsyncGenerator, Generator
from uuid import uuid4

import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_async_session
from app.core.security import hash_api_key
from app.main import app
from app.models.api_key import APIKey
from app.models.event_report import EventReport
from app.schemas.event_report import LLMInsightsOutput, SentimentAnalysis


# --- Event Loop Fixture ---


@pytest.fixture(scope="session")
def event_loop() -> Generator[asyncio.AbstractEventLoop, None, None]:
    """Create event loop for async tests."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


# --- Database Fixtures ---


@pytest_asyncio.fixture
async def test_engine():
    """Create async SQLite engine for testing."""
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    yield engine
    
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    
    await engine.dispose()


@pytest_asyncio.fixture
async def test_session(test_engine) -> AsyncGenerator[AsyncSession, None]:
    """Create test database session."""
    session_factory = async_sessionmaker(
        test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    
    async with session_factory() as session:
        yield session


# --- Mock LLM Service ---


class MockLLMService:
    """Mock LLM service for deterministic testing."""

    def __init__(self, should_fail: bool = False, fail_with_parsing_error: bool = False):
        self.should_fail = should_fail
        self.fail_with_parsing_error = fail_with_parsing_error
        self.call_count = 0

    async def generate_insights(
        self,
        event_name: str,
        event_date: str,
        raw_feedback: str,
        metrics: dict | None = None,
    ) -> tuple[LLMInsightsOutput, int]:
        """Return deterministic mock insights."""
        self.call_count += 1
        
        if self.should_fail:
            from app.core.exceptions import LLMServiceError
            if self.fail_with_parsing_error:
                raise LLMServiceError("LLM returned invalid JSON")
            raise LLMServiceError("LLM service unavailable")
        
        mock_output = LLMInsightsOutput(
            ai_summary=f"Mock analysis for {event_name}. Overall positive reception.",
            key_insights=[
                "Strong attendee engagement",
                "Logistical improvements needed",
                "Content quality praised",
            ],
            sentiment_analysis=SentimentAnalysis(
                positive=70,
                neutral=20,
                negative=10,
            ),
            actionable_recommendations=[
                "Improve venue logistics",
                "Maintain content quality",
                "Enhance networking opportunities",
            ],
            confidence_score=0.85,
        )
        return mock_output, 150  # Mock 150ms processing time


@pytest.fixture
def mock_llm_service() -> MockLLMService:
    """Provide mock LLM service."""
    return MockLLMService()


@pytest.fixture
def failing_llm_service() -> MockLLMService:
    """Provide failing LLM service for error testing."""
    return MockLLMService(should_fail=True)


@pytest.fixture
def parsing_error_llm_service() -> MockLLMService:
    """Provide LLM service that fails with parsing error."""
    return MockLLMService(should_fail=True, fail_with_parsing_error=True)


# --- API Key Fixtures ---

# Valid test key: 32 hex characters after prefix
TEST_API_KEY_RAW = "test_a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6"
TEST_API_KEY_HASH = hash_api_key(TEST_API_KEY_RAW)


@pytest_asyncio.fixture
async def test_api_key(test_session: AsyncSession) -> APIKey:
    """Create valid test API key."""
    api_key = APIKey(
        id=str(uuid4()),
        key_hash=TEST_API_KEY_HASH,
        key_prefix="test_a1b2c3d4",
        name="Test Key",
        is_active=True,
        rate_limit_per_hour=100,
        request_count=0,
    )
    test_session.add(api_key)
    await test_session.commit()
    await test_session.refresh(api_key)
    return api_key


@pytest_asyncio.fixture
async def inactive_api_key(test_session: AsyncSession) -> APIKey:
    """Create inactive test API key."""
    api_key = APIKey(
        id=str(uuid4()),
        key_hash=hash_api_key("test_11111111111111111111111111111111"),
        key_prefix="test_11111111",
        name="Inactive Key",
        is_active=False,
        rate_limit_per_hour=100,
    )
    test_session.add(api_key)
    await test_session.commit()
    return api_key


@pytest_asyncio.fixture
async def rate_limited_api_key(test_session: AsyncSession) -> APIKey:
    """Create API key at rate limit."""
    api_key = APIKey(
        id=str(uuid4()),
        key_hash=hash_api_key("test_22222222222222222222222222222222"),
        key_prefix="test_22222222",
        name="Rate Limited Key",
        is_active=True,
        rate_limit_per_hour=5,
        request_count=5,  # Already at limit
        last_used_at=datetime.now(timezone.utc),
    )
    test_session.add(api_key)
    await test_session.commit()
    return api_key


# --- Test Client Fixture ---


@pytest_asyncio.fixture
async def test_client(
    test_session: AsyncSession,
    mock_llm_service: MockLLMService,
) -> AsyncGenerator[AsyncClient, None]:
    """Create async test client with mocked dependencies."""
    
    async def override_get_session():
        yield test_session
    
    app.dependency_overrides[get_async_session] = override_get_session
    
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
    
    app.dependency_overrides.clear()


# --- Sample Data Fixtures ---


@pytest.fixture
def valid_report_data() -> dict:
    """Valid event report request data."""
    return {
        "event_name": "TechConf 2025",
        "event_date": "2025-01-15",
        "raw_feedback": "Great speakers and content. Wifi was slow. Lunch was excellent.",
        "metrics": {"attendance": 450, "satisfaction_score": 4.2},
    }


@pytest.fixture
def invalid_report_data_future_date() -> dict:
    """Invalid report data with future date."""
    return {
        "event_name": "Future Event",
        "event_date": "2030-01-01",
        "raw_feedback": "This event hasn't happened yet.",
    }


@pytest.fixture
def invalid_report_data_short_feedback() -> dict:
    """Invalid report data with feedback too short."""
    return {
        "event_name": "Test Event",
        "event_date": "2025-01-01",
        "raw_feedback": "Short",
    }


@pytest_asyncio.fixture
async def existing_report(
    test_session: AsyncSession,
    test_api_key: APIKey,
) -> EventReport:
    """Create existing report in database."""
    report = EventReport(
        id=str(uuid4()),
        event_name="Existing Conference",
        event_date=dt_date(2025, 1, 10),
        raw_feedback="Good event with minor issues.",
        metrics={"attendance": 200},
        ai_summary="Mock summary for existing report.",
        key_insights=["Insight 1", "Insight 2", "Insight 3"],
        sentiment_analysis={"positive": 60, "neutral": 30, "negative": 10},
        actionable_recommendations=["Rec 1", "Rec 2", "Rec 3"],
        confidence_score=0.8,
        status="completed",
        processing_time_ms=200,
        created_by_key_id=test_api_key.id,
    )
    test_session.add(report)
    await test_session.commit()
    await test_session.refresh(report)
    return report
