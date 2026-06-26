"""
test_auth.py — RonSys Manager Auth Tests

Tests password hashing, JWT tokens, and auth utility functions.
Login/registration flow tested via HTTP in test_app.py.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch


# ─── Password Hashing ────────────────────────────────────────────────────────


class TestPassword:
    """Gherkin HU-002: Password hashing"""

    def test_hash_and_verify_password(self):
        """02-S05: Password hashing with bcrypt."""
        from src.auth import hash_password, verify_password

        pw = "SecureP@ss1"
        hashed = hash_password(pw)
        assert hashed != pw
        assert hashed.startswith("$2b$") or hashed.startswith("$2a$")

        assert verify_password(pw, hashed) is True
        assert verify_password("WrongPass", hashed) is False

    def test_hash_different_each_time(self):
        """02-S06: Same password produces different hashes (salt)."""
        from src.auth import hash_password

        pw = "SamePass1"
        h1 = hash_password(pw)
        h2 = hash_password(pw)
        assert h1 != h2


# ─── JWT Tokens ──────────────────────────────────────────────────────────────


class TestJWT:
    """Gherkin HU-002: JWT token management"""

    def test_create_and_decode_token(self):
        """02-S07: Create and decode JWT access token."""
        from src.auth import create_access_token, decode_access_token

        token, jti = create_access_token(
            data={"sub": "42", "email": "admin@test.com", "role": "admin"},
        )
        assert token is not None
        assert len(token) > 20

        payload = decode_access_token(token)
        assert payload["email"] == "admin@test.com"
        assert payload["role"] == "admin"
        assert payload["sub"] == "42"

    def test_token_has_expiry(self):
        """02-S08: Token includes expiration claim."""
        from src.auth import create_access_token, decode_access_token

        token, jti = create_access_token(data={"sub": "1"})
        payload = decode_access_token(token)
        assert "exp" in payload

    def test_token_includes_jti(self):
        """02-S09: Token includes jti for revocation."""
        from src.auth import create_access_token, decode_access_token

        token, jti = create_access_token(data={"sub": "1"})
        assert jti is not None

    def test_decode_expired_token_returns_none(self):
        """02-S10: Expired token returns None (no exception)."""
        import time
        from jose import jwt as _jwt
        from src.auth import JWT_SECRET, JWT_ALGORITHM

        expired = _jwt.encode(
            {"sub": "1", "exp": int(time.time()) - 3600},
            JWT_SECRET,
            algorithm=JWT_ALGORITHM,
        )

        from src.auth import decode_access_token
        result = decode_access_token(expired)
        assert result is None

    def test_decode_access_token_available(self):
        """02-S11: decode_access_token function is importable."""
        from src.auth import decode_access_token
        assert callable(decode_access_token)
