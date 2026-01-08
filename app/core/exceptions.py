"""
Custom exceptions for the application.

These exceptions are caught by global exception handlers in main.py
and converted to appropriate HTTP responses.
"""

from typing import Optional


class ShowbayException(Exception):
    """Base exception for all custom exceptions."""

    def __init__(self, detail: str, status_code: int = 500):
        self.detail = detail
        self.status_code = status_code
        super().__init__(detail)


class AuthenticationError(ShowbayException):
    """Raised when API key authentication fails."""

    def __init__(self, detail: str = "Invalid or missing API key"):
        super().__init__(detail=detail, status_code=401)


class RateLimitExceededError(ShowbayException):
    """Raised when API key rate limit is exceeded."""

    def __init__(self, retry_after_minutes: Optional[int] = None):
        if retry_after_minutes:
            detail = f"Rate limit exceeded. Try again in {retry_after_minutes} minutes."
        else:
            detail = "Rate limit exceeded. Please try again later."
        super().__init__(detail=detail, status_code=429)
        self.retry_after_minutes = retry_after_minutes


class NotFoundError(ShowbayException):
    """Raised when a resource is not found."""

    def __init__(self, resource: str = "Resource", resource_id: Optional[str] = None):
        if resource_id:
            detail = f"{resource} with ID '{resource_id}' not found"
        else:
            detail = f"{resource} not found"
        super().__init__(detail=detail, status_code=404)


class LLMServiceError(ShowbayException):
    """Raised when LLM service encounters an error."""

    def __init__(self, detail: str = "LLM service unavailable"):
        super().__init__(detail=detail, status_code=503)


class DatabaseError(ShowbayException):
    """Raised when database operations fail."""

    def __init__(self, detail: str = "Database service unavailable"):
        super().__init__(detail=detail, status_code=503)
