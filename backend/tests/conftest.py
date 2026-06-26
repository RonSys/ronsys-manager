"""Shared fixtures for RonSys Manager tests."""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from sqlalchemy.ext.asyncio import AsyncSession


@pytest.fixture
def mock_session():
    """Return an AsyncMock AsyncSession for dependency injection."""
    session = AsyncMock(spec=AsyncSession)
    session.execute = AsyncMock()
    session.commit = AsyncMock()
    session.add = MagicMock()
    session.delete = MagicMock()
    return session


@pytest.fixture
def mock_user():
    """Return a minimal User-like object (use a simple dict for flexibility)."""
    return type("User", (), {
        "id": 1,
        "email": "test@ronsys.com",
        "name": "Test User",
        "is_admin": False,
        "hashed_password": "$2b$12$fakehash",
        "created_at": "2026-01-01 00:00:00",
    })()


@pytest.fixture
def mock_admin_user():
    """Return an admin User-like object."""
    user = mock_user()
    user.is_admin = True
    return user
