"""
test_app.py — RonSys Manager Unit Tests

Tests core functions without database (mocked).
Route-level tests require a running PostgreSQL (integration tests).
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch


# ─── Auth Unit Tests ─────────────────────────────────────────────────────────


class TestAuthUnit:
    """Auth functions — no DB needed."""

    def test_hash_and_verify_password(self):
        """Password hashing round-trip."""
        from src.auth import hash_password, verify_password
        pw = "TestPass123!"
        hashed = hash_password(pw)
        assert hashed != pw
        assert verify_password(pw, hashed) is True
        assert verify_password("WrongPass", hashed) is False

    def test_hash_different_each_time(self):
        """Same password produces different hashes (salt)."""
        from src.auth import hash_password
        h1 = hash_password("SamePass1")
        h2 = hash_password("SamePass1")
        assert h1 != h2

    def test_create_and_decode_access_token(self):
        """JWT creation and decoding round-trip."""
        from src.auth import create_access_token, decode_access_token
        token, jti = create_access_token(data={"sub": "1", "email": "test@test.com"})
        assert token is not None
        payload = decode_access_token(token)
        assert payload["email"] == "test@test.com"

    def test_token_has_expiry(self):
        """Token includes expiration claim."""
        from src.auth import create_access_token, decode_access_token
        token, jti = create_access_token(data={"sub": "1"})
        payload = decode_access_token(token)
        assert "exp" in payload

    def test_token_includes_jti(self):
        """Token includes jti for revocation."""
        from src.auth import create_access_token, decode_access_token
        token, jti = create_access_token(data={"sub": "1"})
        assert jti is not None

    def test_decode_expired_token_returns_none(self):
        """Expired token returns None (no exception)."""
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
        """decode_access_token function is importable."""
        from src.auth import decode_access_token
        assert callable(decode_access_token)


# ─── Docker Client Unit Tests ────────────────────────────────────────────────


class TestDockerClient:
    """Docker client unit tests — mock docker SDK."""

    @pytest.fixture(autouse=True)
    def _reset_docker_client(self):
        """Reset cached docker client before each test."""
        import src.docker_client as dc
        dc._client = None
        yield

    def _make_mock_docker(self, containers=None):
        """Create a mocked docker client."""
        mock_docker = MagicMock()
        if containers:
            mock_docker.containers.list.return_value = containers
        else:
            mock_docker.containers.list.return_value = []
        return mock_docker

    def test_list_containers_returns_list(self):
        """List containers returns a list of container info dicts."""
        from src.docker_client import list_containers
        mock_container = MagicMock()
        mock_container.name = "test-container"
        mock_container.image.tags = ["test:latest"]
        mock_container.status = "running"
        mock_container.short_id = "abc123"
        mock_container.ports = {}
        mock_container.attrs = {"State": {"Status": "running"}, "Config": {"Image": "test:latest"}, "NetworkSettings": {"Ports": {}}, "Created": "2026-01-01T00:00:00Z", "Id": "abc123"}
        mock_container.labels = {}
        mock_container.image = MagicMock()
        mock_container.image.tags = ["test:latest"]
        mock_container.image.attrs = {"RepoTags": ["test:latest"]}

        mock_docker = self._make_mock_docker(containers=[mock_container])

        with patch("src.docker_client.docker.from_env", return_value=mock_docker):
            result = list_containers()
            assert isinstance(result, list)
            assert len(result) == 1

    def test_list_containers_with_no_containers(self):
        """No containers returns empty list."""
        from src.docker_client import list_containers
        mock_docker = self._make_mock_docker(containers=[])

        with patch("src.docker_client.docker.from_env", return_value=mock_docker):
            result = list_containers()
            assert result == []

    def test_get_container_found(self):
        """Get existing container returns container object."""
        from src.docker_client import get_container
        mock_docker = MagicMock()
        mock_container = MagicMock()
        mock_container.name = "my-container"
        mock_docker.containers.get.return_value = mock_container

        with patch("src.docker_client.docker.from_env", return_value=mock_docker):
            result = get_container("my-container")
            assert result is not None

    def test_get_container_not_found(self):
        """Get nonexistent container returns None."""
        from src.docker_client import get_container
        from docker.errors import NotFound
        mock_docker = MagicMock()
        mock_docker.containers.get.side_effect = NotFound("not found")

        with patch("src.docker_client.docker.from_env", return_value=mock_docker):
            result = get_container("nonexistent")
            assert result is None

    def test_start_container(self):
        """Start container executes docker start."""
        from src.docker_client import start_container
        mock_docker = MagicMock()
        mock_container = MagicMock()
        mock_container.status = "running"
        mock_docker.containers.get.return_value = mock_container

        with patch("src.docker_client.docker.from_env", return_value=mock_docker):
            result = start_container("my-container")
            assert result == "running"

    def test_start_container_not_found_raises(self):
        """Start nonexistent container raises ValueError."""
        from src.docker_client import start_container
        from docker.errors import NotFound
        mock_docker = MagicMock()
        mock_docker.containers.get.side_effect = NotFound("not found")

        with patch("src.docker_client.docker.from_env", return_value=mock_docker):
            with pytest.raises(ValueError):
                start_container("nonexistent")

    def test_stop_container(self):
        """Stop container executes docker stop."""
        from src.docker_client import stop_container
        mock_docker = MagicMock()
        mock_container = MagicMock()
        mock_container.status = "exited"
        mock_docker.containers.get.return_value = mock_container

        with patch("src.docker_client.docker.from_env", return_value=mock_docker):
            result = stop_container("my-container")
            assert result == "exited"

    def test_restart_container(self):
        """Restart container executes docker restart."""
        from src.docker_client import restart_container
        mock_docker = MagicMock()
        mock_container = MagicMock()
        mock_container.status = "running"
        mock_docker.containers.get.return_value = mock_container

        with patch("src.docker_client.docker.from_env", return_value=mock_docker):
            result = restart_container("my-container")
            assert result == "running"

    def test_get_container_logs(self):
        """Get logs returns container logs string."""
        from src.docker_client import get_container_logs
        mock_docker = MagicMock()
        mock_container = MagicMock()
        mock_container.logs.return_value = b"test log line 1\ntest log line 2\n"
        mock_docker.containers.get.return_value = mock_container

        with patch("src.docker_client.docker.from_env", return_value=mock_docker):
            result = get_container_logs("my-container")
            assert "test log line 1" in result

    def test_get_container_logs_not_found_raises(self):
        """Get logs for nonexistent container raises ValueError."""
        from src.docker_client import get_container_logs
        from docker.errors import NotFound
        mock_docker = MagicMock()
        mock_docker.containers.get.side_effect = NotFound("not found")

        with patch("src.docker_client.docker.from_env", return_value=mock_docker):
            with pytest.raises(ValueError):
                get_container_logs("nonexistent")

    def test_list_containers_with_no_containers(self):
        """No containers returns empty list."""
        from src.docker_client import list_containers
        mock_docker = MagicMock()
        mock_docker.containers.list.return_value = []

        with patch("src.docker_client.docker.from_env", return_value=mock_docker):
            result = list_containers()
            assert result == []

    def test_get_container_found(self):
        """Get existing container returns container object."""
        from src.docker_client import get_container
        mock_docker = MagicMock()
        mock_container = MagicMock()
        mock_container.name = "my-container"
        mock_docker.containers.get.return_value = mock_container

        with patch("src.docker_client.docker.from_env", return_value=mock_docker):
            result = get_container("my-container")
            assert result is not None

    def test_get_container_not_found(self):
        """Get nonexistent container returns None."""
        from src.docker_client import get_container
        from docker.errors import NotFound
        mock_docker = MagicMock()
        mock_docker.containers.get.side_effect = NotFound("not found")

        with patch("src.docker_client.docker.from_env", return_value=mock_docker):
            result = get_container("nonexistent")
            assert result is None

    def test_start_container(self):
        """Start container executes docker start."""
        from src.docker_client import start_container
        mock_docker = MagicMock()
        mock_container = MagicMock()
        mock_docker.containers.get.return_value = mock_container

        with patch("src.docker_client.docker.from_env", return_value=mock_docker):
            result = start_container("my-container")
            assert result == mock_container.status

    def test_start_container_not_found_raises(self):
        """Start nonexistent container raises ValueError."""
        from src.docker_client import start_container
        from docker.errors import NotFound
        mock_docker = MagicMock()
        mock_docker.containers.get.side_effect = NotFound("not found")

        with patch("src.docker_client.docker.from_env", return_value=mock_docker):
            with pytest.raises(ValueError):
                start_container("nonexistent")

    def test_stop_container(self):
        """Stop container executes docker stop."""
        from src.docker_client import stop_container
        mock_docker = MagicMock()
        mock_container = MagicMock()
        mock_docker.containers.get.return_value = mock_container

        with patch("src.docker_client.docker.from_env", return_value=mock_docker):
            result = stop_container("my-container")
            assert result == mock_container.status

    def test_restart_container(self):
        """Restart container executes docker restart."""
        from src.docker_client import restart_container
        mock_docker = MagicMock()
        mock_container = MagicMock()
        mock_docker.containers.get.return_value = mock_container

        with patch("src.docker_client.docker.from_env", return_value=mock_docker):
            result = restart_container("my-container")
            assert result == mock_container.status

    def test_get_container_logs(self):
        """Get logs returns container logs string."""
        from src.docker_client import get_container_logs
        mock_docker = MagicMock()
        mock_container = MagicMock()
        mock_container.logs.return_value = b"test log line 1\ntest log line 2\n"
        mock_docker.containers.get.return_value = mock_container

        with patch("src.docker_client.docker.from_env", return_value=mock_docker):
            result = get_container_logs("my-container")
            assert "test log line 1" in result

    def test_get_container_logs_not_found_raises(self):
        """Get logs for nonexistent container raises ValueError."""
        from src.docker_client import get_container_logs
        from docker.errors import NotFound
        mock_docker = MagicMock()
        mock_docker.containers.get.side_effect = NotFound("not found")

        with patch("src.docker_client.docker.from_env", return_value=mock_docker):
            with pytest.raises(ValueError):
                get_container_logs("nonexistent")


# ─── Template Consistency Tests ──────────────────────────────────────────────


class TestTemplates:
    """Check template files exist and reference correct routes."""

    def test_landing_template_exists(self):
        """landing.html template exists."""
        import os
        path = os.path.join(os.path.dirname(__file__), "../src/templates/landing.html")
        assert os.path.exists(path), f"Template not found: {path}"

    def test_login_template_exists(self):
        """login.html template exists."""
        import os
        path = os.path.join(os.path.dirname(__file__), "../src/templates/login.html")
        assert os.path.exists(path)

    def test_dashboard_template_exists(self):
        """dashboard.html template exists."""
        import os
        path = os.path.join(os.path.dirname(__file__), "../src/templates/dashboard.html")
        assert os.path.exists(path)

    def test_admin_template_exists(self):
        """admin.html template exists."""
        import os
        path = os.path.join(os.path.dirname(__file__), "../src/templates/admin.html")
        assert os.path.exists(path)
