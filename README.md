# Showbay Event Insights API

AI-Powered Post-Event Insight & Documentation Generator

A FastAPI backend service that accepts raw post-event data (feedback, notes, metrics), leverages OpenAI to generate structured insights, and stores both source data and AI-generated analysis in PostgreSQL.

---

## Quick Start

```bash
# Clone and setup
cd showbay
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env with your values:
#   DATABASE_URL=postgresql://user:pass@localhost:5432/event_insights
#   LLM_API_KEY=your_openai_api_key

# Run the server
uvicorn app.main:app --reload --port 8000
```

### Test API Key (auto-seeded, ready to use)
```
test_0123456789abcdef0123456789abcdef
```

Open http://localhost:8000/docs → Click Authorize → Paste the key above → Start testing!

Note: The test key is automatically created on startup. For detailed setup instructions, see [How to Run the Project](#5-how-to-run-the-project).

---

## Table of Contents

- [Problem Understanding & Assumptions](#1-problem-understanding--assumptions)
- [Design Decisions](#2-design-decisions)
- [Solution Approach](#3-solution-approach)
- [Error Handling Strategy](#4-error-handling-strategy)
- [How to Run the Project](#5-how-to-run-the-project)

---

## 1. Problem Understanding & Assumptions

### Problem Statement

Python Backend Engineer Take Home Assessment

Overview: Build a robust REST API service using FastAPI and PostgreSQL. The service should act as a bridge between a local database and an external API (such as an LLM provider, GitHub, or a public data service), demonstrating ability to handle complex data flows, strict validation, and testing.

Tech Stack Requirements:
- Language: Python 3.10+
- Framework: FastAPI
- Database: PostgreSQL (using SQLAlchemy, SQLModel, or Tortoise)
- Validation: Pydantic
- Testing: Pytest / HTTPX

API Requirements:
- Implement exactly four API endpoints (POST, GET, PUT, DELETE)
- State Management: All endpoints must interact with PostgreSQL database
- External Integration: At least one endpoint must fetch or process data using an external API before saving to the DB or returning a result
- Strict Validation: Use Pydantic models for both Request Bodies and Response Schemas
- Status Codes: Return appropriate HTTP status codes (e.g., 201 Created, 404 Not Found, 422 Unprocessable Entity)

Testing Requirements:
- Unit Tests: Test individual logic components
- Integration Tests: Test the API endpoints (Mocking the external API and Database is highly recommended)

Evaluation Criteria:
- Clean Code: Adherence to PEP 8 and modularity
- Engineering Judgment: Proper use of Dependency Injection and Async/Await
- Resilience: How the system handles edge cases and external failures
- Communication: Ability to explain why decisions were made via documentation

### Interpretation

I chose to build an AI-Powered Event Feedback Analyzer as the use case—a realistic B2B scenario where event organizers face significant challenges:
- Manual analysis of unstructured feedback from hundreds of attendees
- Time-consuming report generation for stakeholders
- Inconsistent identification of actionable improvements

This API addresses these challenges by providing automated AI-powered analysis of event feedback, reducing report generation time from hours to minutes.

### Use Case

AI-Powered Event Feedback Analyzer - Event managers submit raw attendee feedback along with event metrics, and receive structured insights including:
- AI-generated summary
- Key insights extracted from feedback
- Sentiment analysis (positive/neutral/negative breakdown)
- Actionable recommendations for future events

### Assumptions

- Authentication: API key-based (no OAuth)
  - Rationale: Standard for B2B integrations (Stripe, SendGrid pattern). Avoids additional `/auth/login` endpoints.

- LLM Provider: OpenAI (gpt-4o-mini default)
  - Rationale: Reliable structured JSON output, swappable via config

- LLM Reliability: API may fail/timeout
  - Rationale: Retry logic with exponential backoff; graceful `processing_failed` status

- Input Data: Text-only, max 10,000 chars
  - Rationale: No file uploads in v1; feedback should be anonymized

- Report Versioning: No version history
  - Rationale: PUT overwrites existing; future enhancement

- Concurrency: Low-to-medium (<100 concurrent)
  - Rationale: Post-event batch behavior, not real-time

- Data Privacy: No PII in feedback
  - Rationale: Users responsible for anonymization


---

## 2. Design Decisions

### Database Schema

Two core tables: `api_keys` (authentication) and `event_reports` (business data).

```sql
-- api_keys: Authentication credentials
┌──────────────────────┬─────────────────────────────────────────────┐
│ Column               │ Purpose                                     │
├──────────────────────┼─────────────────────────────────────────────┤
│ id (UUID)            │ Primary key                                 │
│ key_hash (SHA-256)   │ Hashed API key for secure storage           │
│ key_prefix           │ First 16 chars for identification in logs   │
│ is_active            │ Allows key revocation without deletion      │
│ rate_limit_per_hour  │ Per-key configurable limits (default: 100)  │
│ request_count        │ Rolling window counter                      │
│ last_used_at         │ For rate limit window calculation           │
└──────────────────────┴─────────────────────────────────────────────┘

-- event_reports: Source data + AI-generated insights
┌───────────────────────────┬────────────────────────────────────────┐
│ Column                    │ Purpose                                │
├───────────────────────────┼────────────────────────────────────────┤
│ id (UUID)                 │ Primary key (distributed-friendly)     │
│ event_name, event_date    │ Source data (user input)               │
│ raw_feedback, metrics     │ Source data (JSONB for flexibility)    │
│ ai_summary, key_insights  │ AI-generated (LLM output)              │
│ sentiment_analysis        │ JSONB: {positive, neutral, negative}   │
│ actionable_recommendations│ AI-generated list                      │
│ confidence_score          │ 0.0-1.0 LLM confidence                 │
│ status                    │ completed/processing_failed/parsing_error │
│ processing_time_ms        │ Performance tracking                   │
└───────────────────────────┴────────────────────────────────────────┘
```

Key Design Choices:
- UUID primary keys: Distributed-friendly, opaque to users
- JSONB for metrics/insights: Flexible schema, queryable
- Separate source vs derived columns: Clear data lineage, supports regeneration
- SHA-256 for API keys: Fast verification (API keys have high entropy, bcrypt unnecessary)

### Project Structure

```
app/
├── main.py              # FastAPI app, middleware, exception handlers
├── api/
│   ├── dependencies.py  # Dependency injection (DB session, API key auth)
│   └── v1/endpoints/
│       └── event_reports.py  # 4 CRUD endpoints
├── core/
│   ├── config.py        # Pydantic BaseSettings configuration
│   ├── database.py      # Async SQLAlchemy setup
│   ├── exceptions.py    # Custom exception hierarchy
│   └── security.py      # API key generation, hashing, verification
├── models/
│   ├── api_key.py       # SQLAlchemy ORM: api_keys table
│   └── event_report.py  # SQLAlchemy ORM: event_reports table
├── schemas/
│   └── event_report.py  # Pydantic request/response models
└── services/
    ├── auth_service.py  # API key validation, rate limiting
    ├── event_report_service.py  # Business logic, CRUD operations
    └── llm_service.py   # OpenAI integration with retry logic
```

Architecture: Layered Architecture
- API Layer: HTTP handling, routing, response formatting
- Service Layer: Business logic, external API orchestration
- Model Layer: Database operations, data persistence

### Validation Logic

Three-layer validation strategy:

- Pydantic: Type/format validation
  - Examples: `min_length=10`, `max_length=10000`, `ge=0`, `le=100`

- Custom Validators: Business rules
  - Examples: Future date rejectioan, whitespace-only rejection, sentiment sum=100

- Database Constraints: Data integrity
  - Examples: `CHECK confidence_score BETWEEN 0 AND 1`, valid status enum


```python
# Example: Custom validators in Pydantic schemas
@field_validator("event_date")
def date_not_in_future(cls, v: date) -> date:
    if v > date.today():
        raise ValueError("Event date cannot be in the future")
    return v

@model_validator(mode="after")
def validate_sum_equals_100(self) -> "SentimentAnalysis":
    total = self.positive + self.neutral + self.negative
    if total != 100:
        raise ValueError(f"Sentiment percentages must sum to 100, got {total}")
    return self
```

### External API (OpenAI) Design

- Authentication: API key via `LLM_API_KEY` environment variable
- Timeouts: Configurable via `LLM_TIMEOUT` (default: 30s)
- Retries: `LLM_MAX_RETRIES` (default: 3) with exponential backoff
- Rate Limits: Handled gracefully; backs off on 429 responses
- Failure Modes: Returns report with `processing_failed` or `parsing_error` status


---

## 3. Solution Approach

### Data Flow: POST /event-reports

```mermaid
sequenceDiagram
    participant Client
    participant API as FastAPI Endpoint
    participant Auth as AuthService
    participant Service as EventReportService
    participant LLM as LLMService (OpenAI)
    participant DB as PostgreSQL

    Client->>API: POST /event-reports<br/>X-API-Key: test_xxx
    API->>Auth: validate_api_key()
    Auth->>DB: Lookup key by hash
    Auth->>Auth: Check is_active
    Auth->>Auth: Check rate limit
    Auth->>DB: Update request_count
    Auth-->>API: APIKey object

    API->>Service: create_report(data, api_key)
    Service->>DB: INSERT event_report (source data)
    Service->>LLM: generate_insights(event_name, feedback, metrics)
    LLM->>LLM: Build prompt
    LLM->>OpenAI: Chat completion request

    alt Success
        OpenAI-->>LLM: JSON response
        LLM->>LLM: Parse & validate JSON
        LLM-->>Service: LLMInsightsOutput
        Service->>DB: UPDATE with insights, status=completed
    else LLM Timeout/Error
        Service->>DB: UPDATE status=processing_failed
    else Invalid JSON
        Service->>DB: UPDATE status=parsing_error
    end

    Service-->>API: EventReport
    API-->>Client: 201 Created + EventReportResponse
```

### Step-by-Step Walkthrough

1. Request Received: Client sends POST with `X-API-Key` header and JSON body
2. Authentication: `AuthService.validate_api_key()`:
   - Format validation (avoids DB lookup for malformed keys)
   - SHA-256 hash → database lookup
   - Active status check
   - Rate limit enforcement (rolling window)
   - Usage stats update
3. Report Creation: `EventReportService.create_report()`:
   - Create report record with source data
   - Call `LLMService.generate_insights()`
   - Apply insights or set failure status
   - Commit transaction
4. Response: Return `EventReportResponse` with 201 status

---

## 4. Error Handling Strategy

### Custom Exception Hierarchy

```python
ShowbayException (base)
├── AuthenticationError     → 401 Unauthorized
├── RateLimitExceededError  → 429 Too Many Requests (+ Retry-After header)
├── NotFoundError           → 404 Not Found
├── LLMServiceError         → 503 Service Unavailable
└── DatabaseError           → 503 Service Unavailable
```

### Global Exception Handlers

Registered in `main.py` via `register_exception_handlers()`:

```python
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
        headers["Retry-After"] = str(exc.retry_after_minutes  60)
    return JSONResponse(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        content={"detail": exc.detail},
        headers=headers,
    )

@app.exception_handler(Exception)
async def generic_error_handler(request: Request, exc: Exception):
    logger.exception("Unhandled exception")
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "Internal server error"},
    )
```

### Failure Scenarios

- Invalid input → 422: Pydantic 422 with field-level errors
- Missing/invalid API key → 401: `AuthenticationError`
- Rate limit exceeded → 429: `RateLimitExceededError` + Retry-After
- Report not found → 404: `NotFoundError`
- LLM timeout → 201 (degraded): Report saved with `status=processing_failed`
- LLM invalid JSON → 201 (degraded): Report saved with `status=parsing_error`
- Database failure → 503: `DatabaseError`
- Unhandled exception → 500: Logged, generic error returned


### LLM Retry Logic

```python
# Exponential backoff with jitter
async def _call_llm(self, prompt: str) -> str:
    for attempt in range(self.max_retries):
        try:
            response = await asyncio.wait_for(
                self.client.chat.completions.create(...),
                timeout=self.timeout
            )
            return response.choices[0].message.content
        except (asyncio.TimeoutError, RateLimitError, APIConnectionError):
            if attempt == self.max_retries - 1:
                raise LLMServiceError(f"LLM call failed after {self.max_retries} retries")
            await asyncio.sleep(2  attempt)  # 1s, 2s, 4s...
```

---

## 5. How to Run the Project

### Prerequisites

- Python 3.10+
- PostgreSQL 14+ (or use SQLite for development)
- OpenAI API key

### Quick Start

```bash
# Clone and setup
cd showbay
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env with your values:
#   DATABASE_URL=postgresql://user:pass@localhost:5432/event_insights
#   LLM_API_KEY=your_openai_api_key

# Run the server
uvicorn app.main:app --reload --port 8000
```

### Generating API Keys

#### For Testing (Zero Setup)

A test API key is automatically seeded when the app starts:

```
test_0123456789abcdef0123456789abcdef
```

This key is:
- Pre-configured with 1000 requests/hour limit
- Shown in Swagger UI's Authorize dialog
- Printed to console on startup

#### For Production (Generate Unique Keys)

Create additional keys using Python:

```python
python -c "
from app.core.security import generate_api_key
raw_key, key_hash, key_prefix = generate_api_key()
print(f'API Key: {raw_key}')
print(f'Hash (for DB): {key_hash}')
"
```

> Note: Store the raw key securely - only the hash is saved in the database.


### Environment Variables

See `.env.example` for all options:

Required:
- `DATABASE_URL`: PostgreSQL connection string
- `LLM_API_KEY`: OpenAI API key

Optional:
- `LLM_MODEL`: OpenAI model to use (default: `gpt-4o-mini`)
- `LLM_TIMEOUT`: Request timeout in seconds (default: `30`)
- `LLM_MAX_RETRIES`: Max retry attempts (default: `3`)
- `API_KEY_PREFIX`: Prefix for generated API keys (default: `test_`)
- `RATE_LIMIT_WINDOW_SECONDS`: Rate limit window (default: `3600` = 1 hour)
- `DEBUG`: Enable debug mode (default: `False`)
- `LOG_LEVEL`: Logging level (default: `INFO`)


### Running Tests

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=app

# Run specific test files
pytest tests/unit/test_schemas.py
pytest tests/integration/test_api_endpoints.py
```

Test Results:
```
============================= 69 passed in 28.75s ==============================
```

Test Coverage:
- Integration (API endpoints): 16 tests - All CRUD + auth + rate limiting
- Unit (Auth Service): 10 tests - Validation, rate limits, window reset
- Unit (Event Report Service): 9 tests - CRUD + failure status handling
- Unit (Schemas): 18 tests - Field validation, custom validators
- Unit (Security): 16 tests - Key generation, hashing, verification


### Example API Calls

#### Interactive Documentation

Once running, access Swagger UI at: http://localhost:8000/docs

#### Create Event Report

```bash
curl -X POST http://localhost:8000/event-reports \
  -H "X-API-Key: test_0123456789abcdef0123456789abcdef" \
  -H "Content-Type: application/json" \
  -d '{
    "event_name": "TechConf 2025",
    "event_date": "2025-01-15",
    "raw_feedback": "Attendees loved the keynote speaker. Wifi was poor. Lunch arrived late but food quality was excellent. Networking sessions were valuable.",
    "metrics": {
      "attendance": 450,
      "satisfaction_score": 4.1,
      "nps": 72
    }
  }'
```

Response (201 Created):
```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "event_name": "TechConf 2025",
  "event_date": "2025-01-15",
  "ai_summary": "Overall positive event with strong content delivery. Infrastructure issues impacted experience.",
  "key_insights": [
    "High engagement with keynote content",
    "Operational logistics need improvement",
    "Networking value recognized by attendees"
  ],
  "sentiment_analysis": {
    "positive": 60,
    "neutral": 25,
    "negative": 15
  },
  "actionable_recommendations": [
    "Upgrade wifi infrastructure",
    "Coordinate with caterers for earlier meal service",
    "Maintain current keynote selection process"
  ],
  "confidence_score": 0.87,
  "status": "completed",
  "processing_time_ms": 2340,
  "created_at": "2025-01-06T10:30:00Z",
  "updated_at": "2025-01-06T10:30:00Z"
}
```

#### Get Event Report

```bash
curl http://localhost:8000/event-reports/550e8400-e29b-41d4-a716-446655440000 \
  -H "X-API-Key: test_0123456789abcdef0123456789abcdef"
```

#### Update Event Report

```bash
curl -X PUT http://localhost:8000/event-reports/550e8400-e29b-41d4-a716-446655440000 \
  -H "X-API-Key: test_0123456789abcdef0123456789abcdef" \
  -H "Content-Type: application/json" \
  -d '{
    "event_name": "TechConf 2025 (Revised)",
    "event_date": "2025-01-15",
    "raw_feedback": "Updated feedback with additional attendee comments...",
    "metrics": {"attendance": 475, "satisfaction_score": 4.3}
  }'
```

#### Delete Event Report

```bash
curl -X DELETE http://localhost:8000/event-reports/550e8400-e29b-41d4-a716-446655440000 \
  -H "X-API-Key: test_0123456789abcdef0123456789abcdef"
# Returns 204 No Content
```

---

## 📖 API Reference

All endpoints require `X-API-Key` header authentication.

- POST /event-reports → 201 Created
  - Create report with AI insights

- GET /event-reports/{id} → 200 OK
  - Retrieve report by ID

- PUT /event-reports/{id} → 200 OK
  - Update and regenerate insights

- DELETE /event-reports/{id} → 204 No Content
  - Permanently delete

Common Error Codes:
- `401` - Missing or invalid API key
- `404` - Report not found
- `422` - Validation error
- `429` - Rate limit exceeded
- `503` - LLM or database unavailable

---

## 🛡️ Security Notes

- API keys stored as SHA-256 hashes (never plain text)
- Timing-safe comparison via `secrets.compare_digest()`
- Quick format validation rejects malformed keys before DB lookup
- Rate limiting with rolling 1-hour window (100 requests/hour default)
- All endpoints require authentication

---