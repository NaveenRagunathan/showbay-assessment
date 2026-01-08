"""
Security utilities for API key management.

Provides:
- API key generation (random, high-entropy)
- API key hashing (SHA-256)
- API key verification (timing-safe comparison)
"""

import hashlib
import secrets
from typing import Tuple

from app.core.config import get_settings


def generate_api_key() -> Tuple[str, str, str]:
    """
    Generate a new API key.

    Returns:
        Tuple containing:
        - raw_key: Full key to give to user (shown once, never stored)
        - key_hash: SHA-256 hash to store in database
        - key_prefix: First 16 chars for identification in logs/UI
    
    Example:
        raw_key:   "test_a1b2c3d4e5f6g7h8i9j0k1l2m3n4o5p6"
        key_hash:  "e3b0c44298fc1c149afbf4c8996fb924..."
        key_prefix: "test_a1b2c3d4"
    """
    settings = get_settings()
    # Generate 32 hex characters (128 bits of entropy)
    random_part = secrets.token_hex(16)
    raw_key = f"{settings.API_KEY_PREFIX}{random_part}"
    key_hash = hash_api_key(raw_key)
    key_prefix = raw_key[:16]
    return raw_key, key_hash, key_prefix


def hash_api_key(raw_key: str) -> str:
    """
    Hash an API key using SHA-256.

    Why SHA-256 instead of bcrypt?
    - API keys are randomly generated with high entropy
    - Unlike user passwords, they're not vulnerable to dictionary attacks
    - SHA-256 is fast, important for per-request verification
    - bcrypt's intentional slowness would add unnecessary latency

    Args:
        raw_key: The plain-text API key

    Returns:
        64-character hexadecimal hash string
    """
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def verify_api_key(raw_key: str, stored_hash: str) -> bool:
    """
    Verify a raw API key against a stored hash.

    Uses timing-safe comparison to prevent timing attacks.

    Args:
        raw_key: The plain-text API key from request header
        stored_hash: The SHA-256 hash stored in database

    Returns:
        True if the key matches, False otherwise
    """
    computed_hash = hash_api_key(raw_key)
    return secrets.compare_digest(computed_hash, stored_hash)


def validate_api_key_format(raw_key: str) -> bool:
    """
    Validate API key format before database lookup.

    Quick validation to reject obviously malformed keys
    without hitting the database.

    Args:
        raw_key: The API key to validate

    Returns:
        True if format is valid, False otherwise
    """
    settings = get_settings()
    if not raw_key:
        return False
    if not raw_key.startswith(settings.API_KEY_PREFIX):
        return False
    # Expected format: prefix (8 chars) + 32 hex chars = 40 total
    expected_length = len(settings.API_KEY_PREFIX) + 32
    if len(raw_key) != expected_length:
        return False
    # Check that the random part is valid hex
    random_part = raw_key[len(settings.API_KEY_PREFIX):]
    try:
        int(random_part, 16)
        return True
    except ValueError:
        return False
