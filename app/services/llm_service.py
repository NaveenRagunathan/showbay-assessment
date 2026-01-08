"""
LLM service for generating event insights using OpenAI.

Handles:
- Prompt construction from event data
- OpenAI API calls with retry logic
- JSON response parsing
- Pydantic validation of LLM output
- Graceful failure handling
"""

import json
import logging
import time
from typing import Optional

import httpx
from openai import AsyncOpenAI, APITimeoutError, APIConnectionError, RateLimitError

from app.core.config import get_settings
from app.core.exceptions import LLMServiceError
from app.schemas.event_report import LLMInsightsOutput, SentimentAnalysis
from app.utils.retry import async_retry

logger = logging.getLogger(__name__)


# Prompt template for event analysis
PROMPT_TEMPLATE = """You are an AI assistant that analyzes post-event feedback for event organizers.

Event Details:
- Name: {event_name}
- Date: {event_date}
- Metrics: {metrics}

Raw Attendee Feedback:
{raw_feedback}

Your Task:
Analyze the feedback and generate a comprehensive report. Return ONLY a valid JSON object with this exact structure (no markdown, no code blocks, just raw JSON):

{{
  "ai_summary": "A 2-3 sentence overview of the event's overall reception and key themes",
  "key_insights": [
    "First key insight from the feedback",
    "Second key insight",
    "Third key insight"
  ],
  "sentiment_analysis": {{
    "positive": 60,
    "neutral": 25,
    "negative": 15
  }},
  "actionable_recommendations": [
    "First specific recommendation for improvement",
    "Second recommendation",
    "Third recommendation"
  ],
  "confidence_score": 0.85
}}

Critical Rules:
1. sentiment_analysis percentages MUST sum to exactly 100
2. confidence_score must be between 0.0 and 1.0
3. Provide exactly 3-5 items in key_insights and actionable_recommendations
4. Be specific and actionable, not generic
5. Base analysis only on the provided feedback
6. Return ONLY valid JSON, no additional text or formatting"""


class LLMService:
    """Service for generating AI insights from event feedback."""

    def __init__(self, api_key: Optional[str] = None):
        """
        Initialize LLM service.

        Args:
            api_key: OpenAI API key (defaults to settings)
        """
        self.settings = get_settings()
        self.api_key = api_key or self.settings.LLM_API_KEY
        
        if not self.api_key:
            raise LLMServiceError("LLM API key not configured")
        
        self.client = AsyncOpenAI(
            api_key=self.api_key,
            timeout=httpx.Timeout(self.settings.LLM_TIMEOUT, connect=5.0),
        )

    async def generate_insights(
        self,
        event_name: str,
        event_date: str,
        raw_feedback: str,
        metrics: Optional[dict] = None,
    ) -> tuple[LLMInsightsOutput, int]:
        """
        Generate AI insights from event feedback.

        Args:
            event_name: Name of the event
            event_date: Date of the event (ISO format)
            raw_feedback: Raw attendee feedback text
            metrics: Optional event metrics dict

        Returns:
            Tuple of (validated LLMInsightsOutput, processing_time_ms)

        Raises:
            LLMServiceError: If LLM call fails after retries
        """
        prompt = self._build_prompt(event_name, event_date, raw_feedback, metrics)
        
        start_time = time.perf_counter()
        
        try:
            response_text = await self._call_llm(prompt)
            parsed_output = self._parse_response(response_text)
            validated_output = self._validate_output(parsed_output)
            
            processing_time_ms = int((time.perf_counter() - start_time) * 1000)
            
            return validated_output, processing_time_ms
            
        except LLMServiceError:
            raise
        except Exception as e:
            logger.error(f"Unexpected error in LLM service: {e}")
            raise LLMServiceError(f"LLM processing failed: {str(e)}")

    def _build_prompt(
        self,
        event_name: str,
        event_date: str,
        raw_feedback: str,
        metrics: Optional[dict],
    ) -> str:
        """Build the prompt from template and event data."""
        metrics_str = json.dumps(metrics, indent=2) if metrics else "No metrics provided"
        
        return PROMPT_TEMPLATE.format(
            event_name=event_name,
            event_date=event_date,
            raw_feedback=raw_feedback,
            metrics=metrics_str,
        )

    @async_retry(
        max_attempts=3,
        base_delay=1.0,
        exceptions=(APITimeoutError, APIConnectionError, RateLimitError),
    )
    async def _call_llm(self, prompt: str) -> str:
        """
        Call OpenAI API with retry logic.

        Retries on:
        - Timeout errors
        - Connection errors
        - Rate limit errors (with backoff)

        Args:
            prompt: The formatted prompt

        Returns:
            Raw text response from LLM

        Raises:
            LLMServiceError: If all retries fail
        """
        try:
            response = await self.client.chat.completions.create(
                model=self.settings.LLM_MODEL,
                messages=[
                    {
                        "role": "system",
                        "content": "You are an expert event analyst. Always respond with valid JSON only.",
                    },
                    {"role": "user", "content": prompt},
                ],
                temperature=0.3,  # Low temperature for consistent structured output
                max_tokens=1500,
            )
            
            content = response.choices[0].message.content
            if not content:
                raise LLMServiceError("LLM returned empty response")
            
            return content.strip()
            
        except (APITimeoutError, APIConnectionError, RateLimitError):
            # Let retry decorator handle these
            raise
        except Exception as e:
            logger.error(f"LLM API error: {e}")
            raise LLMServiceError(f"LLM API call failed: {str(e)}")

    def _parse_response(self, response_text: str) -> dict:
        """
        Parse LLM response as JSON.

        Handles common LLM quirks:
        - Markdown code blocks (```json ... ```)
        - Leading/trailing whitespace

        Args:
            response_text: Raw text from LLM

        Returns:
            Parsed JSON as dict

        Raises:
            LLMServiceError: If parsing fails
        """
        # Remove markdown code blocks if present
        text = response_text.strip()
        if text.startswith("```"):
            # Remove opening ```json or ```
            lines = text.split("\n")
            if lines[0].startswith("```"):
                lines = lines[1:]
            # Remove closing ```
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            text = "\n".join(lines)
        
        try:
            return json.loads(text)
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse LLM response as JSON: {e}")
            logger.debug(f"Raw response: {response_text[:500]}")
            raise LLMServiceError(f"LLM returned invalid JSON: {str(e)}")

    def _validate_output(self, parsed: dict) -> LLMInsightsOutput:
        """
        Validate parsed JSON against Pydantic schema.

        Args:
            parsed: Parsed JSON dict

        Returns:
            Validated LLMInsightsOutput model

        Raises:
            LLMServiceError: If validation fails
        """
        try:
            return LLMInsightsOutput.model_validate(parsed)
        except Exception as e:
            logger.error(f"LLM output validation failed: {e}")
            raise LLMServiceError(f"LLM output validation failed: {str(e)}")


class MockLLMService:
    """
    Mock LLM service for testing.

    Returns deterministic responses without making real API calls.
    """

    async def generate_insights(
        self,
        event_name: str,
        event_date: str,
        raw_feedback: str,
        metrics: Optional[dict] = None,
    ) -> tuple[LLMInsightsOutput, int]:
        """Return mock insights for testing."""
        mock_output = LLMInsightsOutput(
            ai_summary=f"Mock analysis for {event_name}. Overall positive reception with areas for improvement.",
            key_insights=[
                "Strong attendee engagement observed",
                "Logistical improvements needed",
                "Content quality well received",
            ],
            sentiment_analysis=SentimentAnalysis(
                positive=70,
                neutral=20,
                negative=10,
            ),
            actionable_recommendations=[
                "Improve venue logistics",
                "Maintain current content quality",
                "Enhance networking opportunities",
            ],
            confidence_score=0.85,
        )
        return mock_output, 150  # Mock 150ms processing time
