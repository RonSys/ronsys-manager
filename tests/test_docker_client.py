"""
test_docker_client.py — RonSys Manager Docker SDK Wrapper Tests

Tests the docker_client module with mocked Docker SDK.
"""

import pytest
from unittest.mock import MagicMock, patch


# ─── list_containers ─────────────────────────────────────────────────────────


def test_list_containers_returns_expected_keys():
    """list_containers returns dicts with name, image, status, ports, uptime, id."""
    from docker_client import list_containers

    # Build a fake container attrs structure
    mock_container = MagicMock()
    mock_container.name = "iaas-ronsys"
    mock_container.short_id = "abc123"
    mock_container.attrs = {
        "Config": {"Image": "ronsys/iaas:latest"},
        "State": {
            "Status": "running",
            "StartedAt": "2026-04-23T10:00:00Z",
        },
        "NetworkSettings": {
            "Ports": {
                "80/tcp": [{"HostIp": "0.0.0.0", "HostPort": "8080"}],
            }
        },
    }

    mock_api = MagicMock()
    mock_api.containers.list.return_value = [mock_container]

    with patch("docker_client.get_client", return_value=mock_api):
        result = list_containers()

    assert len(result) == 1
    entry = result[0]
    assert entry["name"] == "iaas-ronsys"
    assert entry["image"] == "ronsys/iaas:latest"
    assert entry["status"] == "running"
    assert entry["id"] == "abc123"
    assert "ports" in entry
    assert "uptime" in entry


def test_list_containers_with_no_containers():
    """list_containers returns empty list when no containers exist."""
    from docker_client import list_containers

    mock_api = MagicMock()
    mock_api.containers.list.return_value = []

    with patch("docker_client.get_client", return_value=mock_api):
        result = list_containers()

    assert result == []


def test_list_containers_handles_missing_state():
    """list_containers handles containers with incomplete attrs gracefully."""
    from docker_client import list_containers

    mock_container = MagicMock()
    mock_container.name = "broken"
    mock_container.short_id = "xyz"
    mock_container.attrs = {
        "Config": {"Image": "broken:latest"},
        "State": {"Status": "exited"},
        "NetworkSettings": {},
    }

    mock_api = MagicMock()
    mock_api.containers.list.return_value = [mock_container]

    with patch("docker_client.get_client", return_value=mock_api):
        result = list_containers()

    assert len(result) == 1
    assert result[0]["name"] == "broken"
    assert result[0]["status"] == "exited"
    assert result[0]["ports"] == "No public ports"
    assert result[0]["uptime"] == ""


def test_list_containers_with_stopped_container():
    """Stopped containers should still appear (all=True)."""
    from docker_client import list_containers

    mock_container = MagicMock()
    mock_container.name = "stopped-app"
    mock_container.short_id = "def456"
    mock_container.attrs = {
        "Config": {"Image": "app:latest"},
        "State": {"Status": "stopped"},
        "NetworkSettings": {},
    }

    mock_api = MagicMock()
    mock_api.containers.list.return_value = [mock_container]

    with patch("docker_client.get_client", return_value=mock_api):
        result = list_containers()

    assert len(result) == 1
    assert result[0]["status"] == "stopped"


# ─── get_container ───────────────────────────────────────────────────────────


def test_get_container_returns_container():
    """get_container returns the container object when it exists."""
    from docker_client import get_container

    mock_container = MagicMock()
    mock_api = MagicMock()
    mock_api.containers.get.return_value = mock_container

    with patch("docker_client.get_client", return_value=mock_api):
        result = get_container("iaas-ronsys")

    assert result is mock_container
    mock_api.containers.get.assert_called_once_with("iaas-ronsys")


def test_get_container_returns_none_when_not_found():
    """get_container returns None when container does not exist."""
    from docker_client import get_container
    from docker.errors import NotFound

    mock_api = MagicMock()
    mock_api.containers.get.side_effect = NotFound("not found")

    with patch("docker_client.get_client", return_value=mock_api):
        result = get_container("nonexistent")

    assert result is None


# ─── start/stop/restart ─────────────────────────────────────────────────────


def test_start_container():
    """start_container starts container and returns status."""
    from docker_client import start_container

    mock_container = MagicMock()
    mock_container.status = "running"
    mock_api = MagicMock()
    mock_api.containers.get.return_value = mock_container

    with patch("docker_client.get_client", return_value=mock_api):
        status = start_container("iaas-ronsys")

    assert status == "running"
    mock_container.start.assert_called_once()
    mock_container.reload.assert_called_once()


def test_start_container_not_found():
    """start_container raises ValueError when container not found."""
    from docker_client import start_container
    from docker.errors import NotFound

    mock_api = MagicMock()
    mock_api.containers.get.side_effect = NotFound("not found")

    with patch("docker_client.get_client", return_value=mock_api):
        with pytest.raises(ValueError, match="not found"):
            start_container("nonexistent")


def test_stop_container():
    """stop_container stops container and returns status."""
    from docker_client import stop_container

    mock_container = MagicMock()
    mock_container.status = "stopped"
    mock_api = MagicMock()
    mock_api.containers.get.return_value = mock_container

    with patch("docker_client.get_client", return_value=mock_api):
        status = stop_container("iaas-ronsys")

    assert status == "stopped"
    mock_container.stop.assert_called_once()
    mock_container.reload.assert_called_once()


def test_restart_container():
    """restart_container restarts container and returns status."""
    from docker_client import restart_container

    mock_container = MagicMock()
    mock_container.status = "running"
    mock_api = MagicMock()
    mock_api.containers.get.return_value = mock_container

    with patch("docker_client.get_client", return_value=mock_api):
        status = restart_container("iaas-ronsys")

    assert status == "running"
    mock_container.restart.assert_called_once()
    mock_container.reload.assert_called_once()


# ─── get_container_logs ──────────────────────────────────────────────────────


def test_get_container_logs():
    """get_container_logs returns log lines as string."""
    from docker_client import get_container_logs

    mock_container = MagicMock()
    mock_container.logs.return_value = b"line1\nline2\nline3"
    mock_api = MagicMock()
    mock_api.containers.get.return_value = mock_container

    with patch("docker_client.get_client", return_value=mock_api):
        logs = get_container_logs("iaas-ronsys", tail=10)

    assert logs == "line1\nline2\nline3"
    mock_container.logs.assert_called_once_with(tail=10, timestamps=True)


def test_get_container_logs_not_found():
    """get_container_logs raises ValueError when container not found."""
    from docker_client import get_container_logs
    from docker.errors import NotFound

    mock_api = MagicMock()
    mock_api.containers.get.side_effect = NotFound("not found")

    with patch("docker_client.get_client", return_value=mock_api):
        with pytest.raises(ValueError, match="not found"):
            get_container_logs("nonexistent")


# ─── Client Singleton ────────────────────────────────────────────────────────


def test_get_client_creates_client_once():
    """get_client creates a single client instance (singleton pattern)."""
    from docker_client import get_client

    # Reset global
    import docker_client
    docker_client._client = None

    with patch("docker.from_env") as mock_from_env:
        mock_client = MagicMock()
        mock_from_env.return_value = mock_client

        client1 = get_client()
        client2 = get_client()

    assert client1 is client2
    mock_from_env.assert_called_once()
