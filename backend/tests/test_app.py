"""
test_app.py — RonSys Manager FastAPI App Tests

Tests landing page, dashboard access, admin panel, container actions,
and template-backend consistency.

Highlights template-backend variable mismatches found during QA review.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi import HTTPException


# ─── Landing Page ────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_landing_page_returns_html():
    """Gherkin 01-S01: GET / returns HTML with 'RonSys Ecosystem'."""
    from app import landing
    from fastapi import Request

    mock_req = MagicMock(spec=Request)

    with patch("app.containers_by_project") as mock_cbp:
        mock_cbp.return_value = {
            "IaaS-RonSys": {
                "name": "iaas-ronsys",
                "image": "ronsys/iaas",
                "status": "running",
                "ports": "0.0.0.0:8080->80/tcp",
                "uptime": "30d 12h 15m",
                "id": "abc123",
            },
            "Segoviano": None,
        }
        response = await landing(request=mock_req)

    assert response.status_code == 200
    body = response.body.decode()
    assert "RonSys Ecosystem" in body
    assert "IaaS-RonSys" in body
    assert "Segoviano" in body


@pytest.mark.asyncio
async def test_landing_shows_login_button():
    """Gherkin 01-S01: Landing page shows 'Iniciar Sesión' button."""
    from app import landing
    from fastapi import Request

    mock_req = MagicMock(spec=Request)

    with patch("app.containers_by_project", return_value={}):
        response = await landing(request=mock_req)

    body = response.body.decode()
    assert "Iniciar Sesión" in body or "/login" in body


@pytest.mark.asyncio
async def test_landing_no_interaction_buttons():
    """Gherkin 01-S01 & 01-S02: Landing page has NO start/stop/logs buttons."""
    from app import landing
    from fastapi import Request

    mock_req = MagicMock(spec=Request)

    with patch("app.containers_by_project", return_value={
        "IaaS-RonSys": {
            "name": "iaas-ronsys",
            "image": "ronsys/iaas",
            "status": "running",
            "ports": "0.0.0.0:8080->80/tcp",
            "uptime": "30d",
            "id": "abc",
        },
    }):
        response = await landing(request=mock_req)

    body = response.body.decode().lower()
    # Should NOT contain action words
    assert "iniciar" not in body or "iniciar sesión" in body  # only login button
    assert "detener" not in body
    assert "reiniciar" not in body
    assert "logs" not in body


@pytest.mark.asyncio
async def test_landing_shows_status_indicators():
    """Gherkin 01-S02: Landing shows visual status indicators for services."""
    from app import landing
    from fastapi import Request

    mock_req = MagicMock(spec=Request)

    with patch("app.containers_by_project", return_value={
        "IaaS-RonSys": {
            "name": "iaas-ronsys",
            "status": "running",
            "ports": "...",
            "uptime": "30d",
        },
        "Segoviano": None,
    }):
        response = await landing(request=mock_req)

    body = response.body.decode()
    assert "running" in body or "Operativo" in body
    assert "unknown" in body or "Sin estado" in body


# ─── Dashboard ───────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_dashboard_shows_allowed_projects():
    """Gherkin 03-S01: Dashboard shows containers user has access to."""
    from app import dashboard
    from fastapi import Request

    mock_req = MagicMock(spec=Request)
    mock_session = AsyncMock()

    # Simulate user with access to one project
    user = MagicMock()
    user.id = 1
    user.is_admin = False
    user.name = "Test User"

    access_result = MagicMock()
    access_result.scalars.return_value.all.return_value = [
        type("Access", (), {"project_name": "IaaS-RonSys"})(),
    ]
    mock_session.execute.return_value = access_result

    with patch("app.containers_by_project") as mock_cbp:
        mock_cbp.return_value = {
            "IaaS-RonSys": {
                "name": "iaas-ronsys",
                "image": "ronsys/iaas:latest",
                "status": "running",
                "ports": "0.0.0.0:8080->80/tcp",
                "uptime": "30d",
                "id": "abc123",
            },
            "Segoviano": None,
        }
        response = await dashboard(
            request=mock_req,
            user=user,
            session=mock_session,
        )

    assert response.status_code == 200
    body = response.body.decode()
    assert "IaaS-RonSys" in body
    # Segoviano should NOT appear (no access)
    assert "Segoviano" not in body


@pytest.mark.asyncio
async def test_admin_sees_all_projects_on_dashboard():
    """Gherkin 03-S01: Admin users see ALL projects in dashboard."""
    from app import dashboard
    from fastapi import Request

    mock_req = MagicMock(spec=Request)
    mock_session = AsyncMock()

    admin_user = MagicMock()
    admin_user.id = 1
    admin_user.is_admin = True
    admin_user.name = "Admin User"

    mock_session.execute.return_value.scalars.return_value.all.return_value = []

    with patch("app.containers_by_project") as mock_cbp:
        mock_cbp.return_value = {
            "IaaS-RonSys": {
                "name": "iaas-ronsys",
                "image": "ronsys/iaas:latest",
                "status": "running",
                "ports": "...",
                "uptime": "30d",
                "id": "abc",
            },
            "Segoviano": None,
        }
        response = await dashboard(
            request=mock_req,
            user=admin_user,
            session=mock_session,
        )

    assert response.status_code == 200
    body = response.body.decode()
    assert "IaaS-RonSys" in body
    # Even though Segoviano has no container, admin should see it listed
    assert "Segoviano" in body


@pytest.mark.asyncio
async def test_dashboard_rejects_unauthenticated():
    """Gherkin 02-S03: /dashboard without auth → 401 (currently not redirect)."""
    from auth import get_current_user
    from fastapi import Request

    mock_req = MagicMock(spec=Request)
    mock_req.headers.get.return_value = None
    mock_req.cookies.get.return_value = None

    with pytest.raises(HTTPException) as excinfo:
        await get_current_user(request=mock_req, session=MagicMock())

    assert excinfo.value.status_code == 401


# ─── Container Actions ───────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_container_start():
    """Gherkin 03-S02: POST /containers/{name}/start starts a container."""
    from app import container_start

    user = MagicMock()
    user.is_admin = True

    with patch("app.dc.start_container", return_value="running") as mock_start:
        response = await container_start(name="iaas-ronsys", user=user)

    assert response.status_code == 200
    data = response.body.decode()
    assert "started" in data.lower() or "running" in data.lower()
    mock_start.assert_called_once_with("iaas-ronsys")


@pytest.mark.asyncio
async def test_container_stop():
    """Gherkin 03-S03: POST /containers/{name}/stop stops a container."""
    from app import container_stop

    user = MagicMock()
    user.is_admin = True

    with patch("app.dc.stop_container", return_value="stopped") as mock_stop:
        response = await container_stop(name="iaas-ronsys", user=user)

    assert response.status_code == 200
    data = response.body.decode()
    assert "stopped" in data.lower()
    mock_stop.assert_called_once_with("iaas-ronsys")


@pytest.mark.asyncio
async def test_container_restart():
    """Gherkin 03-S04: POST /containers/{name}/restart restarts container."""
    from app import container_restart

    user = MagicMock()
    user.is_admin = True

    with patch("app.dc.restart_container", return_value="running") as mock_restart:
        response = await container_restart(name="iaas-ronsys", user=user)

    assert response.status_code == 200
    data = response.body.decode()
    assert "restarted" in data.lower() or "running" in data.lower()
    mock_restart.assert_called_once_with("iaas-ronsys")


@pytest.mark.asyncio
async def test_container_not_found_returns_404():
    """Container action on nonexistent container → 404."""
    from app import container_start

    user = MagicMock()
    user.is_admin = True

    with patch("app.dc.start_container", side_effect=ValueError("not found")):
        with pytest.raises(HTTPException) as excinfo:
            await container_start(name="nonexistent", user=user)

    assert excinfo.value.status_code == 404


@pytest.mark.asyncio
async def test_container_unauthorized_access():
    """Non-admin without access to project → 403 Forbidden."""
    from app import container_start

    user = MagicMock()
    user.id = 2
    user.is_admin = False

    with patch("app._user_has_project_access", return_value=False):
        with pytest.raises(HTTPException) as excinfo:
            await container_start(name="iaas-ronsys", user=user)

    assert excinfo.value.status_code == 403


# ─── Logs ────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_container_logs():
    """Gherkin 03-S05: GET /containers/{name}/logs returns last 50 lines."""
    from app import container_logs

    user = MagicMock()
    user.is_admin = True
    fake_logs = "line1\nline2\nline3"

    with patch("app.dc.get_container_logs", return_value=fake_logs):
        response = await container_logs(name="iaas-ronsys", user=user)

    assert response.status_code == 200
    data = response.body.decode()
    assert "line1" in data


# ─── Admin Panel ───────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_admin_panel_shows_users():
    """Gherkin 04-S03: Admin panel lists all users with details."""
    from app import admin_panel
    from fastapi import Request

    mock_req = MagicMock(spec=Request)
    mock_session = AsyncMock()

    admin = MagicMock()
    admin.is_admin = True

    # Mock user list
    user1 = MagicMock()
    user1.id = 1
    user1.email = "alice@ronsys.com"
    user1.name = "Alice"
    user1.is_admin = True
    user1.created_at = "2026-01-01 00:00:00"
    user2 = MagicMock()
    user2.id = 2
    user2.email = "bob@ronsys.com"
    user2.name = "Bob"
    user2.is_admin = False
    user2.created_at = "2026-02-01 00:00:00"

    mock_session.execute.return_value.scalars.return_value.all = lambda: [user1, user2]

    with patch("app.select") as mock_select:
        with patch("app.ProjectAccess") as mock_pa:
            mock_session.execute.return_value.scalars.return_value.all.return_value = []
            response = await admin_panel(
                request=mock_req,
                user=admin,
                session=mock_session,
            )

    assert response.status_code == 200
    body = response.body.decode()
    assert "Alice" in body or "Bob" in body
    assert "alice@ronsys.com" in body or "bob@ronsys.com" in body


@pytest.mark.asyncio
async def test_admin_assign_user():
    """Gherkin 04-S01: POST /admin/assign assigns user to project."""
    from app import admin_assign
    from fastapi import Request, Form

    admin = MagicMock()
    admin.is_admin = True
    session = AsyncMock()
    # User exists, no existing access
    user = MagicMock()
    user.id = 1
    session.execute.return_value.scalar_one_or_none.side_effect = [user, None]

    response = await admin_assign(
        user_id=1,
        project_name="IaaS-RonSys",
        admin=admin,
        session=session,
    )

    assert response.status_code == 302
    assert response.headers.get("location") == "/admin"
    session.add.assert_called_once()
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_admin_revoke_access():
    """Gherkin 04-S02: POST /admin/revoke revokes user project access."""
    from app import admin_revoke

    admin = MagicMock()
    admin.is_admin = True
    session = AsyncMock()
    # Existing access found
    access = MagicMock()
    session.execute.return_value.scalar_one_or_none.return_value = access

    response = await admin_revoke(
        user_id=1,
        project_name="IaaS-RonSys",
        admin=admin,
        session=session,
    )

    assert response.status_code == 302
    assert response.headers.get("location") == "/admin"
    session.delete.assert_called_once_with(access)
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_non_admin_cannot_access_admin():
    """Non-admin user → 403 Forbidden on admin routes."""
    from auth import require_admin

    non_admin = MagicMock()
    non_admin.is_admin = False

    with pytest.raises(HTTPException) as excinfo:
        await require_admin(current_user=non_admin)

    assert excinfo.value.status_code == 403
    assert "Admin access required" in excinfo.value.detail


# ─── Template-Backend Consistency ────────────────────────────────────────────


def test_dashboard_template_uses_containers_but_backend_passes_projects():
    """ISSUE: dashboard.html iterates 'containers' but app.py passes 'projects'.

    This causes the dashboard table to render empty (no containers shown).
    """
    from app import dashboard as dashboard_route
    import inspect

    src = inspect.getsource(dashboard_route)
    # Confirm backend passes 'projects'
    assert "\"projects\"" in src or "'projects'" in src

    with open("/home/rony/docker/manager/templates/dashboard.html") as f:
        template = f.read()

    # Template uses 'containers' — mismatch
    assert "containers" in template
    assert "containers|length" in template
    assert "for container in containers" in template
    print("WARNING: dashboard.html uses 'containers' but backend passes 'projects'")
    print("         Template will render empty state instead of the container table.")


def test_dashboard_template_posts_to_refresh_route_that_does_not_exist():
    """ISSUE: dashboard.html has form POST to /containers/refresh — no such route."""
    from app import app

    found = False
    for route in app.routes:
        if hasattr(route, "path") and "refresh" in route.path:
            found = True
            break

    assert not found, "/containers/refresh route exists (unexpected)"
    print("WARNING: dashboard.html references POST /containers/refresh but no route exists")


def test_logs_route_method_mismatch():
    """ISSUE: Template uses POST for logs but backend defines GET.

    Template: <form method="POST" action="/containers/.../logs">
    Backend:  @app.get("/containers/{name}/logs")
    """
    from app import app

    logs_routes = []
    for route in app.routes:
        if hasattr(route, "path") and "{name}/logs" in route.path:
            logs_routes.append((route.path, route.methods))

    if logs_routes:
        path, methods = logs_routes[0]
        assert "GET" in methods, f"Logs endpoint should be GET, got {methods}"

    with open("/home/rony/docker/manager/templates/dashboard.html") as f:
        template = f.read()

    assert 'method="POST" action="/containers/' in template
    print("WARNING: Logs form uses POST but backend expects GET.")


def test_admin_assign_form_field_name_mismatch():
    """ISSUE: Admin form uses name='project' but backend expects 'project_name'.

    Form:   <select name="project" ...>
    Backend: project_name: str = Form(...)
    """
    from app import admin_assign
    import inspect

    sig = inspect.signature(admin_assign)
    params = [p for p in sig.parameters.keys()]
    assert "project_name" in params, f"Expected 'project_name' param, got {params}"

    with open("/home/rony/docker/manager/templates/admin.html") as f:
        template = f.read()

    # Template uses name="project" — should be name="project_name"
    assert 'name="project"' in template or 'name="project "' in template
    print("WARNING: Admin form sends 'project' but backend expects 'project_name'")


def test_admin_template_uses_toggle_admin_route_that_does_not_exist():
    """ISSUE: admin.html has form to /admin/users/{id}/toggle-admin — no route."""
    from app import app

    toggle_routes = []
    for route in app.routes:
        if hasattr(route, "path") and "toggle-admin" in route.path:
            toggle_routes.append(route.path)

    assert len(toggle_routes) == 0, f"Unexpected toggle-admin routes: {toggle_routes}"
    print("WARNING: admin.html references /admin/users/{id}/toggle-admin but no route exists")


def test_admin_template_references_selected_user_not_passed_by_backend():
    """ISSUE: admin.html uses 'selected_user' and 'selected_user_id' not in context.

    Backend passes: request, user, users, known_projects
    Template expects: selected_user, selected_user_id
    """
    from app import admin_panel
    import inspect

    src = inspect.getsource(admin_panel)
    # Backend returns these keys
    assert '"users"' in src or "'users'" in src

    with open("/home/rony/docker/manager/templates/admin.html") as f:
        template = f.read()

    assert "selected_user" in template
    assert "selected_user_id" in template
    print("WARNING: admin.html uses 'selected_user' but backend never passes this variable")
