"""Docker SDK wrapper for container management on the host.

NOTE: Project discovery comes from the DB (projects table), not from hardcoded constants.
    Use `list_projects(managed_keys)` and `containers_by_project(managed_keys)` 
    with project keys from the database.
"""

import docker
from docker.errors import DockerException, NotFound, APIError

_client = None


def get_client():
    global _client
    if _client is None:
        _client = docker.from_env()
    return _client


def list_containers(project_filter=None):
    """Return a list of all container info dicts, optionally filtered by compose project."""
    client = get_client()
    filters = {}
    if project_filter:
        filters["label"] = f"com.docker.compose.project={project_filter}"
    containers = client.containers.list(all=True, filters=filters)
    result = []
    for c in containers:
        result.append(_container_info(c))
    return result


def get_container(name: str):
    """Fetch a single container by name."""
    client = get_client()
    try:
        return client.containers.get(name)
    except NotFound:
        return None


def start_container(name: str):
    """Start a stopped container."""
    container = get_container(name)
    if container is None:
        raise ValueError(f"Container '{name}' not found")
    container.start()
    container.reload()
    return container.status


def stop_container(name: str):
    """Stop a running container."""
    container = get_container(name)
    if container is None:
        raise ValueError(f"Container '{name}' not found")
    container.stop()
    container.reload()
    return container.status


def restart_container(name: str):
    """Restart a container."""
    container = get_container(name)
    if container is None:
        raise ValueError(f"Container '{name}' not found")
    container.restart()
    container.reload()
    return container.status


def get_container_logs(name: str, tail: int = 50) -> str:
    """Return tail of container logs as a string."""
    container = get_container(name)
    if container is None:
        raise ValueError(f"Container '{name}' not found")
    logs = container.logs(tail=tail, timestamps=True)
    if isinstance(logs, bytes):
        logs = logs.decode("utf-8", errors="replace")
    return logs


# ─── Project-level discovery and actions ─────────────────────────────────────

def list_projects(managed_keys: set):
    """
    Discover which managed projects have running containers via Docker compose labels.
    
    Args:
        managed_keys: set of docker-compose project keys to look for.
    
    Returns:
        dict of {project_key: True} for projects with detected containers.
    """
    client = get_client()
    containers = client.containers.list(all=True)
    found = set()
    for c in containers:
        proj_key = c.labels.get("com.docker.compose.project", "")
        if proj_key and proj_key in managed_keys:
            found.add(proj_key)
    return {key: key in found for key in managed_keys}


def containers_by_project(managed_keys: set):
    """
    Group containers by their docker-compose project label.
    
    Args:
        managed_keys: set of docker-compose project keys to filter by.
    
    Returns:
        dict of {project_key: [container_info, ...]}.
    """
    client = get_client()
    all_containers = client.containers.list(all=True)
    grouped = {key: [] for key in managed_keys}
    for c in all_containers:
        proj_key = c.labels.get("com.docker.compose.project", "")
        if proj_key in grouped:
            grouped[proj_key].append(_container_info(c))
    return grouped


def start_project_containers(proj_key: str) -> dict:
    """Start all stopped containers in a project.
    Args: proj_key — docker-compose project key (e.g. 'iaas-ronsys')
    Returns: dict with {status, started: [names], errors: [...]}
    """
    containers = containers_by_project({proj_key}).get(proj_key, [])
    started = []
    errors = []
    for c in containers:
        if c["status"] in ("stopped", "exited"):
            try:
                start_container(c["name"])
                started.append(c["name"])
            except Exception as e:
                errors.append({"container": c["name"], "error": str(e)})
    return {"status": "completed", "started": started, "errors": errors}


def stop_project_containers(proj_key: str) -> dict:
    """Stop all running containers in a project."""
    containers = containers_by_project({proj_key}).get(proj_key, [])
    stopped = []
    errors = []
    for c in containers:
        if c["status"] == "running":
            try:
                stop_container(c["name"])
                stopped.append(c["name"])
            except Exception as e:
                errors.append({"container": c["name"], "error": str(e)})
    return {"status": "completed", "stopped": stopped, "errors": errors}


def restart_project_containers(proj_key: str) -> dict:
    """Restart all containers in a project."""
    containers = containers_by_project({proj_key}).get(proj_key, [])
    restarted = []
    errors = []
    for c in containers:
        if c["status"] == "running":
            try:
                restart_container(c["name"])
                restarted.append(c["name"])
            except Exception as e:
                errors.append({"container": c["name"], "error": str(e)})
    return {"status": "completed", "restarted": restarted, "errors": errors}


def _container_info(c):
    """Extract info dict from a container object."""
    attrs = c.attrs
    state = attrs["State"]
    status = state["Status"]
    started_at = state.get("StartedAt", "")

    ports = []
    port_bindings = (attrs.get("NetworkSettings") or {}).get("Ports") or {}
    for container_port, host_mappings in port_bindings.items():
        if host_mappings:
            for mapping in host_mappings:
                ports.append(f"{mapping['HostIp'] or '0.0.0.0'}:{mapping['HostPort']}->{container_port}")
        else:
            ports.append(container_port)

    uptime = ""
    if status == "running" and started_at:
        from datetime import datetime, timezone
        try:
            started = datetime.fromisoformat(started_at.replace("Z", "+00:00"))
            delta = datetime.now(timezone.utc) - started
            days = delta.days
            hours, remainder = divmod(delta.seconds, 3600)
            minutes, _ = divmod(remainder, 60)
            parts = []
            if days:
                parts.append(f"{days}d")
            if hours:
                parts.append(f"{hours}h")
            parts.append(f"{minutes}m")
            uptime = " ".join(parts)
        except Exception:
            uptime = ""

    return {
        "name": c.name,
        "image": attrs["Config"]["Image"],
        "status": status,
        "ports": ", ".join(ports) if ports else "No public ports",
        "uptime": uptime,
        "id": c.short_id,
    }
