"""
Unit tests for authentication and security.

Tests:
- API key generation
- API key hashing (SHA-256)
- API key format validation
- Timing-safe comparison
"""

import pytest

from app.core.security import (
    generate_api_key,
    hash_api_key,
    verify_api_key,
    validate_api_key_format,
)
from app.core.config import get_settings


class TestAPIKeyGeneration:
    """Tests for API key generation."""

    def test_generate_api_key_format(self):
        """Generated key follows expected format."""
        raw_key, key_hash, key_prefix = generate_api_key()
        settings = get_settings()
        
        assert raw_key.startswith(settings.API_KEY_PREFIX)
        assert len(raw_key) == len(settings.API_KEY_PREFIX) + 32
        assert len(key_hash) == 64  # SHA-256 hex digest
        assert key_prefix == raw_key[:16]

    def test_generate_api_key_uniqueness(self):
        """Each generated key is unique."""
        keys = [generate_api_key()[0] for _ in range(100)]
        assert len(set(keys)) == 100

    def test_generate_api_key_randomness(self):
        """Generated keys have sufficient randomness."""
        raw_key1, _, _ = generate_api_key()
        raw_key2, _, _ = generate_api_key()
        
        # Random parts should differ
        settings = get_settings()
        prefix_len = len(settings.API_KEY_PREFIX)
        assert raw_key1[prefix_len:] != raw_key2[prefix_len:]


class TestAPIKeyHashing:
    """Tests for API key hashing."""

    def test_hash_api_key_deterministic(self):
        """Same key produces same hash."""
        key = "test_test123456789012345678901234"
        hash1 = hash_api_key(key)
        hash2 = hash_api_key(key)
        assert hash1 == hash2

    def test_hash_api_key_length(self):
        """Hash is 64 chars (SHA-256 hex)."""
        key = "test_test123456789012345678901234"
        key_hash = hash_api_key(key)
        assert len(key_hash) == 64

    def test_different_keys_different_hashes(self):
        """Different keys produce different hashes."""
        key1 = "test_key1234567890123456789012345"
        key2 = "test_key1234567890123456789012346"
        assert hash_api_key(key1) != hash_api_key(key2)


class TestAPIKeyVerification:
    """Tests for API key verification."""

    def test_verify_valid_key(self):
        """Valid key verifies successfully."""
        key = "test_test123456789012345678901234"
        key_hash = hash_api_key(key)
        assert verify_api_key(key, key_hash) is True

    def test_verify_invalid_key(self):
        """Invalid key fails verification."""
        key = "test_test123456789012345678901234"
        key_hash = hash_api_key(key)
        wrong_key = "test_wrong12345678901234567890123"
        assert verify_api_key(wrong_key, key_hash) is False

    def test_verify_empty_key(self):
        """Empty key fails verification."""
        key_hash = hash_api_key("test_test12345678901234567890")
        assert verify_api_key("", key_hash) is False


class TestAPIKeyFormatValidation:
    """Tests for API key format validation."""

    def test_valid_format(self):
        """Valid format passes validation."""
        raw_key, _, _ = generate_api_key()
        assert validate_api_key_format(raw_key) is True

    def test_invalid_prefix(self):
        """Wrong prefix fails validation."""
        assert validate_api_key_format("invalid_a1b2c3d4e5f6g7h8i9j0k1l2") is False

    def test_too_short(self):
        """Too short key fails validation."""
        assert validate_api_key_format("test_short") is False

    def test_too_long(self):
        """Too long key fails validation."""
        assert validate_api_key_format("test_" + "a" * 64) is False

    def test_empty_key(self):
        """Empty key fails validation."""
        assert validate_api_key_format("") is False

    def test_none_key(self):
        """None key fails validation."""
        assert validate_api_key_format(None) is False  # type: ignore

    def test_non_hex_characters(self):
        """Non-hex characters in random part fail validation."""
        assert validate_api_key_format("test_ghijklmnopqrstuvwxyz123456") is False
