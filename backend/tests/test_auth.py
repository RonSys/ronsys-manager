"""
test_auth.py — RonSys Manager Auth Tests

Tests registration, login, JWT tokens, password hashing,
and redirects for unauthenticated access.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi import HTTPException

# ─── Registration ────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_register_new_user():
    """Gherkin 02-S01: User registers with valid data → account created."""
    from app import register
    from fastapi import Request

    mock_req = MagicMock(spec=Request)
    mock_session = AsyncMock()
    # No existing user
    mock_session.execute.return_value.scalar_one_or_none.return_value = None

    with patch("app.hash_password", return_value="$2b$12$hashedpw"):
        response = await register(
            request=mock_req,
            email="new@ronsys.com",
            name="New User",
            password="secure123",
            session=mock_session,
        )
    # Should render success message
    body = response.body.decode() if hasattr(response, "body") else str(response)
    assert "success" in body.lower() or "Account created" in body
    mock_session.add.assert_called_once()
    mock_session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_register_duplicate_email():
    """Gherkin 02-S01: Duplicate email → error message (status 409)."""
    from app import register
    from fastapi import Request

    mock_req = MagicMock(spec=Request)
    mock_session = AsyncMock()
    # Existing user found
    existing = MagicMock()
    mock_session.execute.return_value.scalar_one_or_none.return_value = existing

    response = await register(
        request=mock_req,
        email="dup@ronsys.com",
        name="Duplicate",
        password="secure123",
        session=mock_session,
    )
    assert response.status_code == 409
    assert "already registered" in response.body.decode().lower()


@pytest.mark.asyncio
async def test_register_invalid_email():
    """Gherkin 02-S01: Invalid email → validation error (status 400)."""
    from app import register
    from fastapi import Request

    mock_req = MagicMock(spec=Request)
    mock_session = AsyncMock()

    response = await register(
        request=mock_req,
        email="notanemail",
        name="Test User",
        password="secure123",
        session=mock_session,
    )
    assert response.status_code == 400
    assert "email" in response.body.decode().lower()


@pytest.mark.asyncio
async def test_register_short_password():
    """Gherkin 02-S01: Password < 6 chars → validation error (status 400)."""
    from app import register
    from fastapi import Request

    mock_req = MagicMock(spec=Request)
    mock_session = AsyncMock()

    response = await register(
        request=mock_req,
        email="test@ronsys.com",
        name="Test User",
        password="12345",
        session=mock_session,
    )
    assert response.status_code == 400
    assert "password" in response.body.decode().lower()


@pytest.mark.asyncio
async def test_register_short_name():
    """Gherkin 02-S01: Name < 2 chars → validation error (status 400)."""
    from app import register
    from fastapi import Request

    mock_req = MagicMock(spec=Request)
    mock_session = AsyncMock()

    response = await register(
        request=mock_req,
        email="test@ronsys.com",
        name="A",
        password="secure123",
        session=mock_session,
    )
    assert response.status_code == 400
    assert "name" in response.body.decode().lower()


# ─── Login ───────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_login_valid_credentials():
    """Gherkin 02-S02: Valid email+password → redirect to /dashboard + JWT cookie."""
    from app import login
    from fastapi import Request

    mock_req = MagicMock(spec=Request)
    mock_session = AsyncMock()

    # Mock user lookup — user exists
    user = MagicMock()
    user.email = "test@ronsys.com"
    user.hashed_password = "$2b$12$hashed"
    mock_session.execute.return_value.scalar_one_or_none.return_value = user

    with patch("app.verify_password", return_value=True), \
         patch("app.create_access_token", return_value="fake.jwt.token"):
        response = await login(
            request=mock_req,
            email="test@ronsys.com",
            password="correctpw",
            session=mock_session,
        )

    assert response.status_code == 302
    assert response.headers.get("location") == "/dashboard"
    # Check JWT cookie was set
    set_cookie = response.headers.get("set-cookie", "")
    assert "access_token=" in set_cookie


@pytest.mark.asyncio
async def test_login_invalid_credentials():
    """Gherkin 02-S02: Wrong password → 401 with error message, no redirect."""
    from app import login
    from fastapi import Request

    mock_req = MagicMock(spec=Request)
    mock_session = AsyncMock()

    user = MagicMock()
    user.email = "test@ronsys.com"
    user.hashed_password = "$2b$12$hashed"
    mock_session.execute.return_value.scalar_one_or_none.return_value = user

    with patch("app.verify_password", return_value=False):
        response = await login(
            request=mock_req,
            email="test@ronsys.com",
            password="wrongpw",
            session=mock_session,
        )

    assert response.status_code == 401
    assert "Invalid" in response.body.decode()


@pytest.mark.asyncio
async def test_login_nonexistent_user():
    """Gherkin 02-S02: Nonexistent email → 401 with error message."""
    from app import login
    from fastapi import Request

    mock_req = MagicMock(spec=Request)
    mock_session = AsyncMock()
    mock_session.execute.return_value.scalar_one_or_none.return_value = None

    response = await login(
        request=mock_req,
        email="nobody@ronsys.com",
        password="anypw",
        session=mock_session,
    )

    assert response.status_code == 401
    assert "Invalid" in response.body.decode()


# ─── Unauthenticated Access ───────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_dashboard_returns_401_instead_of_redirect():
    """Gherkin 02-S03: Access /dashboard without auth.

    Gherkin expects redirect to login page.
    Current implementation raises HTTP 401 via get_current_user dependency.
    This test documents the GAP between spec and implementation.
    """
    from auth import get_current_user
    from fastapi import Request

    mock_req = MagicMock(spec=Request)
    mock_req.headers.get.return_value = None
    mock_req.cookies.get.return_value = None

    with pytest.raises(HTTPException) as excinfo:
        await get_current_user(request=mock_req, session=MagicMock())

    # Current: 401. Expected (per Gherkin): redirect 302 → /login
    assert excinfo.value.status_code == 401
    assert "Not authenticated" in excinfo.value.detail


# ─── Logout ─────────────────────────────────────────────────────────────────


def test_logout_clears_cookie():
    """Gherkin 02-S04: /logout clears JWT cookie and redirects to /."""
    from app import logout

    response = logout()
    assert response.status_code == 302
    assert response.headers.get("location") == "/"
    set_cookie = response.headers.get("set-cookie", "")
    assert "access_token=" in set_cookie


# ─── JWT Helpers ─────────────────────────────────────────────────────────────


def test_hash_and_verify_password():
    """Password hashing and verification round-trip."""
    from auth import hash_password, verify_password

    pw = "my-secure-password-123"
    hashed = hash_password(pw)
    assert hashed != pw
    # bcrypt hash starts with $2b$
    assert hashed.startswith("$2b$")
    assert verify_password(pw, hashed) is True
    assert verify_password("wrong-password", hashed) is False


def test_create_and_decode_token():
    """JWT token creation and decoding round-trip."""
    from auth import create_access_token, decode_token

    data = {"sub": "user@ronsys.com", "role": "admin"}
    token = create_access_token(data)
    assert isinstance(token, str) and len(token) > 20

    payload = decode_token(token)
    assert payload["sub"] == "user@ronsys.com"
    assert payload["role"] == "admin"
    assert "exp" in payload


def test_decode_expired_token_raises():
    """Decoding an expired token raises HTTPException 401."""
    from auth import decode_token
    from jose import jwt
    from datetime import datetime, timedelta

    expired = jwt.encode(
        {"sub": "test@test.com", "exp": datetime.utcnow() - timedelta(hours=1)},
        "super-secret-key-change-in-production",
        algorithm="HS256",
    )

    with pytest.raises(Exception):
        decode_token(expired)
