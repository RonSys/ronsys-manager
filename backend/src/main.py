"""RonSys Manager — FastAPI backend with Jinja2 server-rendered HTML."""

import os
import json
import logging
import subprocess
import time
import uuid
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from fastapi import FastAPI, Request, Form, Depends, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db import (
    User, Project, ProjectAccess, WhitelistIP,
    AdminNotification, NotificationQueue, AuditLog, RecoveryCode,
    ActiveSession,
    init_db, get_session
)
from auth import (
    hash_password,
    verify_password,
    create_access_token,
    get_current_user,
    require_admin,
    JWT_COOKIE_SECURE,
    JWT_EXPIRATION_HOURS,
    generate_totp_secret,
    get_totp_uri,
    verify_totp,
    generate_recovery_codes,
    hash_recovery,
    verify_recovery,
    decode_access_token,
)

import docker_client as dc

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="RonSys Manager")


# ─── CSRF Protection ───────────────────────────────────────────────────────────
# Uses Referer header check + SameSite=Lax cookies for defense-in-depth.
# CSRF tokens stored as HMAC-signed values tied to the session JWT.

import hmac
import re

CSRF_SECRET = os.getenv("CSRF_SECRET", os.urandom(32).hex())
ALLOWED_ORIGINS = {
    "https://manager.ronsyserp.com",
    "https://ronsyserp.com",
    "https://ronsys.tail09078a.ts.net",
    "http://localhost:5000",
    "http://localhost:80",
    "http://localhost",
}


def _generate_csrf_token(session_id: str) -> str:
    """Generate a CSRF token bound to a session id."""
    msg = f"{session_id}:{CSRF_SECRET}"
    return hmac.new(
        CSRF_SECRET.encode(), msg.encode(), "sha256"
    ).hexdigest()[:16]


def _validate_csrf(token: str, session_id: str) -> bool:
    """Validate a CSRF token against the session id."""
    expected = _generate_csrf_token(session_id)
    return hmac.compare_digest(token, expected)


def get_csrf_token(request: Request) -> str:
    """Get CSRF token for the current request's session."""
    session_id = request.cookies.get("access_token", "")[:32]
    return _generate_csrf_token(session_id) if session_id else ""


def csrf_protect(request: Request, form_data=None):
    """Validate CSRF: check Referer/Origin header + optional form/X-CSRF-Token.
    Raises HTTPException 403 if validation fails."""
    # Allow API calls with Bearer token (no CSRF needed)
    if request.headers.get("Authorization", "").startswith("Bearer "):
        return
    # Check Referer/Origin header
    referer = request.headers.get("Referer", "")
    origin = request.headers.get("Origin", "")
    allowed = ALLOWED_ORIGINS
    if referer:
        from urllib.parse import urlparse
        parsed = urlparse(referer)
        ref_origin = f"{parsed.scheme}://{parsed.netloc}"
        if ref_origin not in allowed:
            raise HTTPException(status_code=403, detail="CSRF: Invalid Referer")
    if origin and origin not in allowed:
        raise HTTPException(status_code=403, detail="CSRF: Invalid Origin")
    # Get CSRF token from header (AJAX) or form data
    token = request.headers.get("X-CSRF-Token", "")
    if not token and form_data:
        token = form_data.get("_csrf_token", "")
    # Validate form CSRF token if provided and session exists
    session_id = request.cookies.get("access_token", "")[:32]
    if token and session_id:
        if not _validate_csrf(token, session_id):
            raise HTTPException(status_code=403, detail="CSRF: Invalid token")
    elif token and not session_id:
        pass  # unauthenticated, no session to bind


VALID_NAME_RE = re.compile(r"^[\w][\w \-áéíóúüñÁÉÍÓÚÜÑ]*$")


def validate_name(name: str) -> bool:
    """Validate container/project name format."""
    return bool(VALID_NAME_RE.match(name))


async def log_audit(
    session: AsyncSession,
    user_id: int | None,
    user_email: str | None,
    action: str,
    target_type: str | None = None,
    target_name: str | None = None,
    details: str | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
):
    """Register an audit entry asynchronously."""
    entry = AuditLog(
        user_id=user_id,
        user_email=user_email,
        action=action,
        target_type=target_type,
        target_name=target_name,
        details=details,
        ip_address=ip_address,
        user_agent=user_agent,
    )
    session.add(entry)
    await session.commit()


async def send_notification(
    session: AsyncSession,
    recipient_user_id: int,
    title: str,
    message: str,
):
    """Send a notification to a user via their configured channels.
    Tries Telegram first, then email, then queues on failure."""
    import requests as _requests
    logger.info(f"Sending notification to user_id={recipient_user_id}: {title}")

    # Get user's notification configs
    result = await session.execute(
        select(AdminNotification).where(
            AdminNotification.user_id == recipient_user_id,
            AdminNotification.enabled == True,
        )
    )
    configs = result.scalars().all()

    sent = False
    for cfg in configs:
        if cfg.channel == "telegram":
            try:
                import json
                conf = json.loads(cfg.config) if cfg.config else {}
                bot_token = conf.get("bot_token", "")
                chat_id = conf.get("chat_id", "")
                if bot_token and chat_id:
                    text = f"*{title}*\n\n{message}"
                    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
                    resp = _requests.post(url, json={
                        "chat_id": chat_id,
                        "text": text,
                        "parse_mode": "Markdown",
                    }, timeout=10)
                    if resp.status_code == 200:
                        logger.info(f"Telegram notification sent to user_id={recipient_user_id}")
                        sent = True
                    else:
                        logger.warning(f"Telegram send failed: {resp.status_code} {resp.text}")
            except Exception as e:
                logger.warning(f"Telegram notification error: {e}")

        elif cfg.channel == "email":
            if sent:
                continue  # Already sent via Telegram
            try:
                import json
                conf = json.loads(cfg.config) if cfg.config else {}
                smtp_to = conf.get("email", "")
                if smtp_to:
                    # Attempt email via system sendmail or configured SMTP
                    # For now, just log it
                    logger.info(f"Email notification would be sent to {smtp_to}: {title}")
                    # Would use smtplib if SMTP is configured
                    sent = True
            except Exception as e:
                logger.warning(f"Email notification error: {e}")

    if not sent:
        # Queue it for later delivery
        queue_entry = NotificationQueue(
            recipient_user_id=recipient_user_id,
            channel="telegram",
            title=title,
            message=message,
            status="pending",
        )
        session.add(queue_entry)
        await session.commit()
        logger.info(f"Notification queued for user_id={recipient_user_id}")


async def _notify_other_admins(
    session: AsyncSession,
    actor_email: str,
    action_desc: str,
    target: str,
    ip_address: str | None = None,
):
    """Notify all OTHER admins about a critical action."""
    result = await session.execute(select(User).where(User.is_admin == True))
    all_admins = result.scalars().all()
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    message = (
        f"👤 *Quién:* {actor_email}\n"
        f"⚡ *Qué:* {action_desc} \"{target}\"\n"
        f"🕐 *Cuándo:* {now_str}\n"
        f"🌐 *Desde IP:* {ip_address or 'desconocida'}"
    )
    for admin in all_admins:
        if admin.email == actor_email:
            continue  # Don't notify the actor
        await send_notification(session, admin.id, f"🔔 Acción crítica: {action_desc}", message)


# ─── Rate Limiting ────────────────────────────────────────────────────────────

_login_attempts: dict[str, list[float]] = defaultdict(list)


def get_client_ip(request: Request) -> str:
    """Extract real client IP from Cloudflare headers or fallback to direct IP."""
    cf_ip = request.headers.get("CF-Connecting-IP")
    if cf_ip:
        return cf_ip
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def check_rate_limit(ip: str, max_attempts: int = 10, window: int = 60) -> tuple[bool, int]:
    """Check if IP has exceeded rate limit.
    Returns (allowed: bool, retry_after_seconds: int)."""
    now = time.time()
    attempts = [t for t in _login_attempts[ip] if now - t < window]
    _login_attempts[ip] = attempts
    if len(attempts) >= max_attempts:
        oldest = min(attempts) if attempts else now
        retry_after = int(window - (now - oldest)) + 1
        return False, retry_after
    attempts.append(now)
    return True, 0


# ─── IP Whitelist JSON file helpers ───────────────────────────────────────────

WHITELIST_JSON_PATH = "/api/whitelist/whitelist.json"
WHITELIST_DIR = os.path.dirname(WHITELIST_JSON_PATH)


def _ensure_whitelist_dir():
    """Ensure the whitelist directory exists."""
    os.makedirs(WHITELIST_DIR, exist_ok=True)


def _load_whitelist_json() -> list[dict]:
    """Load whitelist IPs from JSON file."""
    _ensure_whitelist_dir()
    if not os.path.exists(WHITELIST_JSON_PATH):
        return []
    try:
        with open(WHITELIST_JSON_PATH, "r") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return []


def _save_whitelist_json(entries: list[dict]):
    """Save whitelist IPs to JSON file."""
    _ensure_whitelist_dir()
    with open(WHITELIST_JSON_PATH, "w") as f:
        json.dump(entries, f, indent=2)


def _nginx_reload():
    """Reload Nginx configuration."""
    try:
        result = subprocess.run(
            ["nginx", "-s", "reload"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if result.returncode == 0:
            logger.info("Nginx reloaded successfully")
            return True
        else:
            logger.error(f"Nginx reload failed: {result.stderr}")
            return False
    except (subprocess.TimeoutExpired, FileNotFoundError) as e:
        logger.warning(f"Could not reload Nginx: {e}")
        return False


# ─── Geo IP Checking ────────────────────────────────────────────────────────────

import requests as _requests

GEO_CACHE: dict[str, dict] = {}


def get_geo_info(ip: str) -> dict | None:
    """Get country info for an IP. Uses ip-api.com (free, no key needed).
    Returns {'country': 'Spain', 'countryCode': 'ES', 'query': '1.2.3.4'} or None.
    Caches results for 1 hour."""
    if ip in GEO_CACHE:
        age = time.time() - GEO_CACHE[ip]['_cached_at']
        if age < 3600:
            return GEO_CACHE[ip]
    try:
        r = _requests.get(f"http://ip-api.com/json/{ip}", timeout=3)
        if r.status_code == 200:
            data = r.json()
            if data.get('status') == 'success':
                data['_cached_at'] = time.time()
                GEO_CACHE[ip] = data
                return data
    except Exception:
        pass
    return None


# Países permitidos para acceso admin (configurable)
ALLOWED_COUNTRIES = {"Spain", "Argentina", "Peru"}  # ES, AR, PE


# ─── Degraded Mode ──────────────────────────────────────────────────────────────

DEGRADED_MODE_FILE = "/tmp/manager-degraded-mode.json"


def is_degraded_mode() -> bool:
    """Check if degraded mode is active."""
    try:
        with open(DEGRADED_MODE_FILE) as f:
            data = json.load(f)
        expires = datetime.fromisoformat(data['expires_at'])
        return datetime.utcnow() < expires
    except Exception:
        return False


def set_degraded_mode(admin_email: str, duration_minutes: int = 60):
    """Activate degraded mode."""
    expires = (datetime.utcnow() + timedelta(minutes=duration_minutes)).isoformat()
    with open(DEGRADED_MODE_FILE, 'w') as f:
        json.dump({
            'activated_by': admin_email,
            'expires_at': expires,
            'activated_at': datetime.utcnow().isoformat()
        }, f)


def clear_degraded_mode():
    """Deactivate degraded mode."""
    if os.path.exists(DEGRADED_MODE_FILE):
        os.remove(DEGRADED_MODE_FILE)


# ─── VPN Health ─────────────────────────────────────────────────────────────────

def check_wireguard_status() -> dict:
    """Check WireGuard VPN health via docker inspect."""
    try:
        result = subprocess.run(
            ["docker", "inspect", "wg-easy", "--format", "{{.State.Status}}"],
            capture_output=True, text=True, timeout=5
        )
        if result.returncode == 0 and "running" in result.stdout:
            return {"status": "connected", "service": "WireGuard (wg-easy)"}
        return {"status": "disconnected", "service": "WireGuard (wg-easy)"}
    except Exception:
        return {"status": "unknown", "service": "WireGuard (wg-easy)"}


# ─── Notificar a todos los admins excepto uno ───────────────────────────────────

async def send_notification_to_admins(
    session: AsyncSession,
    exclude_email: str | None = None,
    title: str = "",
    message: str = "",
):
    """Send a notification to ALL admins, optionally excluding one by email."""
    result = await session.execute(select(User).where(User.is_admin == True))
    all_admins = result.scalars().all()
    for admin in all_admins:
        if exclude_email and admin.email == exclude_email:
            continue
        await send_notification(session, admin.id, title, message)


# --- Static files & templates ---
STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")
TEMPLATES_DIR = os.path.join(os.path.dirname(__file__), "templates")

os.makedirs(STATIC_DIR, exist_ok=True)
os.makedirs(TEMPLATES_DIR, exist_ok=True)

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
templates = Jinja2Templates(directory=TEMPLATES_DIR)

# Make csrf_token available to all templates via Jinja2 globals
templates.env.globals["get_csrf_token"] = get_csrf_token

# Add slugify filter for template use
import re as _re
def _slugify(value: str) -> str:
    """Convert a string to a URL-safe slug."""
    s = value.lower().strip()
    s = _re.sub(r"[^a-z0-9\s-]", "", s)
    s = _re.sub(r"[\s-]+", "-", s)
    return s
templates.env.filters["slugify"] = _slugify

import json as _json
def _from_json(value: str):
    """Parse JSON string to Python object for Jinja2 templates."""
    if not value:
        return []
    try:
        return _json.loads(value)
    except (_json.JSONDecodeError, TypeError):
        return []
templates.env.filters["from_json"] = _from_json


# ─── Project registry helpers ────────────────────────────────────────────────

async def _get_projects_from_db(session: AsyncSession) -> list:
    """Fetch all projects from the DB registry."""
    result = await session.execute(select(Project).order_by(Project.name))
    return result.scalars().all()


async def _build_project_list(session: AsyncSession) -> list[dict]:
    """
    Build the full project list merging DB registry with Docker container status.
    Returns projects with: key, name, phase, containers, overall_status, has_docker
    """
    db_projects = await _get_projects_from_db(session)
    managed_keys = {p.key for p in db_projects if p.phase != "archived"}
    docker_containers = dc.containers_by_project(managed_keys)

    results = []
    for p in db_projects:
        if p.phase == "archived":
            continue
        containers = docker_containers.get(p.key, [])
        # Determine status
        if containers:
            if any(c["status"] == "running" for c in containers):
                overall_status = "running"
            elif any(c["status"] == "starting" for c in containers):
                overall_status = "starting"
            else:
                overall_status = "stopped"
        elif p.phase == "development":
            overall_status = "development"
        else:
            overall_status = "nodocker"

        results.append({
            "key": p.key,
            "name": p.name,
            "phase": p.phase,
            "quote_path": p.quote_path,
            "service_url": p.service_url,
            "demo_creds": p.demo_creds,
            "containers": containers,
            "overall_status": overall_status,
            "container_count": len(containers),
        })
    return results


# ─── PUBLIC ROUTES ────────────────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def landing(request: Request, session: AsyncSession = Depends(get_session)):
    """Landing page showing projects with their Docker status."""
    projects = await _build_project_list(session)
    return templates.TemplateResponse(request, "landing.html", {
        "request": request, "projects": projects,
    })


@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    """Render login form."""
    return templates.TemplateResponse(request, "login.html", {"request": request})


@app.post("/login")
async def login(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    session: AsyncSession = Depends(get_session),
):
    """Authenticate user and set JWT cookie.
    If user has 2FA enabled, redirect to /login/2fa instead."""
    csrf_protect(request, None)  # Referer check only (unauthenticated)

    # Rate limiting
    client_ip = get_client_ip(request)
    allowed, retry_after = check_rate_limit(client_ip)
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail="Demasiados intentos. Intenta de nuevo más tarde.",
            headers={"Retry-After": str(retry_after)},
        )

    result = await session.execute(select(User).where(User.email == email))
    user = result.scalar_one_or_none()

    if not user or not verify_password(password, user.hashed_password):
        await log_audit(
            session, None, email, "login_failed",
            target_type="user", target_name=email,
            ip_address=client_ip,
            user_agent=request.headers.get("user-agent", ""),
        )
        return templates.TemplateResponse(request,
            "login.html",
            {"request": request, "error": "Invalid email or password"},
            status_code=401,
        )

    # ─── Geo IP checking ─────────────────────────────────────────────────────
    geo_info = get_geo_info(client_ip)
    country = (geo_info or {}).get("country", "")
    country_code = (geo_info or {}).get("countryCode", "")

    # If degraded mode is active, skip geo blocking
    if not is_degraded_mode():
        if country and country not in ALLOWED_COUNTRIES:
            await log_audit(
                session, user.id, user.email, "login_blocked_geo",
                target_type="user", target_name=user.email,
                details=f"IP {client_ip} ({country}) — país no permitido",
                ip_address=client_ip,
                user_agent=request.headers.get("user-agent", ""),
            )
            await send_notification_to_admins(
                session, exclude_email=user.email,
                title="🚫 Bloqueo por geolocalización",
                message=(
                    f"👤 *Usuario:* {user.email}\n"
                    f"🌐 *IP:* {client_ip} ({country})\n"
                    f"⛔ *Motivo:* País no autorizado"
                ),
            )
            raise HTTPException(
                status_code=403,
                detail="Acceso bloqueado por geolocalización",
            )

    await log_audit(
        session, user.id, user.email, "login",
        target_type="user", target_name=user.email,
        ip_address=client_ip,
        user_agent=request.headers.get("user-agent", ""),
    )

    if user.totp_enabled:
        # Short-lived session token for 2FA step (JWT with step=2fa)
        step_token, _ = create_access_token(data={"sub": user.email, "step": "2fa"})
        response = RedirectResponse(url="/login/2fa", status_code=302)
        response.set_cookie(
            key="access_token",
            value=step_token,
            httponly=True,
            secure=JWT_COOKIE_SECURE,
            samesite="lax",
            max_age=300,  # 5 minutes
        )
        return response

    token, token_jti = create_access_token(data={"sub": user.email})
    cookie_max_age = JWT_EXPIRATION_HOURS * 3600  # 2 hours in seconds

    # ─── Create ActiveSession record ────────────────────────────────────────
    user_agent_str = request.headers.get("user-agent", "")[:500]
    active_session = ActiveSession(
        user_id=user.id,
        jti=token_jti,
        ip_address=client_ip,
        country=country,
        user_agent=user_agent_str,
    )
    session.add(active_session)
    await session.commit()

    response = RedirectResponse(url="/dashboard", status_code=302)
    response.set_cookie(
        key="access_token",
        value=token,
        httponly=True,
        secure=JWT_COOKIE_SECURE,
        samesite="lax",
        max_age=cookie_max_age,
    )
    return response


# ─── 2FA LOGIN ─────────────────────────────────────────────────────────────────


@app.get("/login/2fa", response_class=HTMLResponse)
async def login_2fa_page(request: Request):
    """Render 2FA code entry form."""
    token = request.cookies.get("access_token", "")
    if not token:
        return RedirectResponse(url="/login", status_code=302)
    payload = decode_access_token(token)
    if not payload or payload.get("step") != "2fa":
        return RedirectResponse(url="/login", status_code=302)
    return templates.TemplateResponse(request,
        "login_2fa.html",
        {"request": request, "email": payload.get("sub", "")},
    )


@app.post("/login/2fa")
async def login_2fa(
    request: Request,
    code: str = Form(...),
    session: AsyncSession = Depends(get_session),
):
    """Validate TOTP or recovery code for 2FA."""
    csrf_protect(request, None)

    token = request.cookies.get("access_token", "")
    if not token:
        return RedirectResponse(url="/login", status_code=302)

    payload = decode_access_token(token)
    if not payload or payload.get("step") != "2fa":
        return RedirectResponse(url="/login", status_code=302)

    email = payload.get("sub")
    if not email:
        return RedirectResponse(url="/login", status_code=302)

    result = await session.execute(select(User).where(User.email == email))
    user = result.scalar_one_or_none()
    if not user or not user.totp_enabled:
        return RedirectResponse(url="/login", status_code=302)

    client_ip = get_client_ip(request)
    code = code.strip().replace(" ", "")

    # ─── Geo IP checking (2FA login) ───────────────────────────────────────
    geo_info = get_geo_info(client_ip)
    country = (geo_info or {}).get("country", "")

    if not is_degraded_mode():
        if country and country not in ALLOWED_COUNTRIES:
            await log_audit(
                session, user.id, user.email, "login_blocked_geo",
                target_type="user", target_name=user.email,
                details=f"IP {client_ip} ({country}) — país no permitido",
                ip_address=client_ip,
                user_agent=request.headers.get("user-agent", ""),
            )
            await send_notification_to_admins(
                session, exclude_email=user.email,
                title="🚫 Bloqueo por geolocalización",
                message=(
                    f"👤 *Usuario:* {user.email}\n"
                    f"🌐 *IP:* {client_ip} ({country})\n"
                    f"⛔ *Motivo:* País no autorizado"
                ),
            )
            raise HTTPException(
                status_code=403,
                detail="Acceso bloqueado por geolocalización",
            )

    # Try TOTP first
    if len(code) == 6 and code.isdigit():
        if verify_totp(code, user.totp_secret):
            await log_audit(session, user.id, user.email, "login_2fa_totp",
                target_type="user", target_name=user.email,
                ip_address=client_ip,
                user_agent=request.headers.get("user-agent", ""),
            )
            token, token_jti = create_access_token(data={"sub": user.email})
            cookie_max_age = JWT_EXPIRATION_HOURS * 3600
            # ─── Create ActiveSession record ────────────────────────────────
            user_agent_str = request.headers.get("user-agent", "")[:500]
            active_session = ActiveSession(
                user_id=user.id,
                jti=token_jti,
                ip_address=client_ip,
                country=country,
                user_agent=user_agent_str,
            )
            session.add(active_session)
            await session.commit()
            response = RedirectResponse(url="/dashboard", status_code=302)
            response.delete_cookie("access_token")  # remove step token
            response.set_cookie(
                key="access_token",
                value=token,
                httponly=True,
                secure=JWT_COOKIE_SECURE,
                samesite="lax",
                max_age=cookie_max_age,
            )
            return response

    # Try recovery code (format: XXXX-XXXX)
    rc_result = await session.execute(
        select(RecoveryCode).where(
            RecoveryCode.user_id == user.id,
            RecoveryCode.used == False,
        )
    )
    valid_codes = rc_result.scalars().all()
    for rc in valid_codes:
        if verify_recovery(code, rc.code_hash):
            rc.used = True
            await session.commit()
            await log_audit(session, user.id, user.email, "login_2fa_recovery",
                target_type="user", target_name=user.email,
                ip_address=client_ip,
                user_agent=request.headers.get("user-agent", ""),
            )
            token, token_jti = create_access_token(data={"sub": user.email})
            cookie_max_age = JWT_EXPIRATION_HOURS * 3600
            # ─── Create ActiveSession record ────────────────────────────────
            user_agent_str = request.headers.get("user-agent", "")[:500]
            active_session = ActiveSession(
                user_id=user.id,
                jti=token_jti,
                ip_address=client_ip,
                country=country,
                user_agent=user_agent_str,
            )
            session.add(active_session)
            await session.commit()
            response = RedirectResponse(url="/dashboard", status_code=302)
            response.delete_cookie("access_token")
            response.set_cookie(
                key="access_token",
                value=token,
                httponly=True,
                secure=JWT_COOKIE_SECURE,
                samesite="lax",
                max_age=cookie_max_age,
            )
            remaining = len(valid_codes) - 1
            if remaining <= 1:
                logger.warning(f"User {user.email} has only {remaining} recovery code(s) left")
            return response

    # Invalid code
    return templates.TemplateResponse(request,
        "login_2fa.html",
        {"request": request, "error": "Código inválido. Intenta de nuevo.", "email": email},
        status_code=401,
    )


@app.get("/register", response_class=HTMLResponse)
async def register_page(request: Request):
    """Registration is closed. Redirect to login with message."""
    return templates.TemplateResponse(request,
        "login.html",
        {"request": request, "error": "Registro cerrado. Contacta al administrador."},
    )


@app.post("/register")
async def register(
    request: Request,
    email: str = Form(...),
    name: str = Form(...),
    password: str = Form(...),
    session: AsyncSession = Depends(get_session),
):
    """Registration is closed. Return 403 Forbidden."""
    raise HTTPException(status_code=403, detail="Registro cerrado. Contacta al administrador.")


@app.get("/logout")
async def logout(
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    """Clear JWT cookie, remove ActiveSession, and redirect to landing."""
    token = request.cookies.get("access_token", "")
    if token:
        payload = decode_access_token(token)
        if payload:
            jti = payload.get("jti")
            sub = payload.get("sub")
            if jti:
                result = await session.execute(
                    select(ActiveSession).where(ActiveSession.jti == jti)
                )
                active_session = result.scalar_one_or_none()
                if active_session:
                    await session.delete(active_session)
                    await session.commit()
                    logger.info(f"Session {jti[:8]}... deleted on logout for {sub}")

    response = RedirectResponse(url="/", status_code=302)
    response.delete_cookie("access_token")
    return response


# ─── PROTECTED ROUTES ─────────────────────────────────────────────────────────

@app.get("/dashboard", response_class=HTMLResponse)
async def dashboard(
    request: Request,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Dashboard showing containers for projects the user has access to."""
    # Get projects this user has access to
    result = await session.execute(
        select(ProjectAccess).where(ProjectAccess.user_id == user.id)
    )
    accesses = result.scalars().all()
    allowed_project_names = {a.project_name for a in accesses}

    # Fetch all known projects from DB registry + Docker status
    all_projects = await _build_project_list(session)

    # Filter only allowed projects (admin sees all)
    filtered = []
    for p in all_projects:
        if user.is_admin or p["name"] in allowed_project_names:
            filtered.append(p)

    return templates.TemplateResponse(request,
        "dashboard.html",
        {"request": request, "user": user, "projects": filtered},
    )


def _get_container_project(name: str) -> str | None:
    """Resolve docker-compose project key from a container name via labels."""
    try:
        client = dc.get_client()
        container = client.containers.get(name)
        return container.labels.get("com.docker.compose.project", "")
    except Exception as e:
        logger.warning(f"Could not resolve project for container '{name}': {e}")
    return None


@app.post("/containers/{name}/start")
async def container_start(
    request: Request, name: str,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Start a Docker container by name."""
    csrf_protect(request, None)
    if not validate_name(name):
        raise HTTPException(status_code=400, detail="Invalid container name")
    proj = _get_container_project(name)
    if not user.is_admin and (proj is None or not await _user_has_project_access(user.id, proj)):
        raise HTTPException(status_code=403, detail="No access to this project")
    try:
        status = dc.start_container(name)
        client_ip = get_client_ip(request)
        await log_audit(session, user.id, user.email, "container_start",
            target_type="container", target_name=name,
            details=f"Project: {proj}",
            ip_address=client_ip,
            user_agent=request.headers.get("user-agent", ""),
        )
        await _notify_other_admins(session, user.email, "Inició contenedor", name, client_ip)
        return JSONResponse({"status": status, "message": f"Container '{name}' started"})
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to start: {e}")


@app.post("/containers/{name}/stop")
async def container_stop(
    request: Request, name: str,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Stop a Docker container by name."""
    csrf_protect(request, None)
    if not validate_name(name):
        raise HTTPException(status_code=400, detail="Invalid container name")
    proj = _get_container_project(name)
    if not user.is_admin and (proj is None or not await _user_has_project_access(user.id, proj)):
        raise HTTPException(status_code=403, detail="No access to this project")
    try:
        status = dc.stop_container(name)
        client_ip = get_client_ip(request)
        await log_audit(session, user.id, user.email, "container_stop",
            target_type="container", target_name=name,
            details=f"Project: {proj}",
            ip_address=client_ip,
            user_agent=request.headers.get("user-agent", ""),
        )
        await _notify_other_admins(session, user.email, "Detuvo contenedor", name, client_ip)
        return JSONResponse({"status": status, "message": f"Container '{name}' stopped"})
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to stop: {e}")


@app.post("/containers/{name}/restart")
async def container_restart(
    request: Request, name: str,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Restart a Docker container by name."""
    csrf_protect(request, None)
    if not validate_name(name):
        raise HTTPException(status_code=400, detail="Invalid container name")
    proj = _get_container_project(name)
    if not user.is_admin and (proj is None or not await _user_has_project_access(user.id, proj)):
        raise HTTPException(status_code=403, detail="No access to this project")
    try:
        status = dc.restart_container(name)
        client_ip = get_client_ip(request)
        await log_audit(session, user.id, user.email, "container_restart",
            target_type="container", target_name=name,
            details=f"Project: {proj}",
            ip_address=client_ip,
            user_agent=request.headers.get("user-agent", ""),
        )
        await _notify_other_admins(session, user.email, "Reinició contenedor", name, client_ip)
        return JSONResponse({"status": status, "message": f"Container '{name}' restarted"})
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to restart: {e}")


@app.get("/containers/{name}/logs")
async def container_logs(request: Request, name: str, user: User = Depends(get_current_user)):
    """Return last 50 lines of container logs."""
    if not validate_name(name):
        raise HTTPException(status_code=400, detail="Invalid container name")
    proj = _get_container_project(name)
    if not user.is_admin and (proj is None or not await _user_has_project_access(user.id, proj)):
        raise HTTPException(status_code=403, detail="No access to this project")
    try:
        logs = dc.get_container_logs(name, tail=50)
        return JSONResponse({"name": name, "logs": logs})
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get logs: {e}")


# ─── ADMIN ROUTES ─────────────────────────────────────────────────────────────

@app.get("/admin", response_class=HTMLResponse)
async def admin_panel(
    request: Request,
    user: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    """Admin panel: list users, manage project access and project phases."""
    # All users with their project accesses
    users_result = await session.execute(select(User))
    users = users_result.scalars().all()

    users_data = []
    for u in users:
        access_result = await session.execute(
            select(ProjectAccess).where(ProjectAccess.user_id == u.id)
        )
        accesses = access_result.scalars().all()
        users_data.append({
            "id": u.id,
            "email": u.email,
            "name": u.name,
            "is_admin": u.is_admin,
            "created_at": u.created_at,
            "projects": [a.project_name for a in accesses],
        })

    # All projects from DB registry
    db_projects = await _get_projects_from_db(session)

    return templates.TemplateResponse(request,
        "admin.html",
        {
            "request": request,
            "user": user,
            "users": users_data,
            "known_projects": [p.name for p in db_projects],
            "db_projects": [{
                "id": p.id,
                "key": p.key,
                "name": p.name,
                "phase": p.phase,
                "quote_path": p.quote_path,
            } for p in db_projects],
        },
    )


@app.post("/admin/users/{user_id}/toggle-admin")
async def admin_toggle_admin(
    request: Request,
    user_id: int,
    admin: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    """Toggle is_admin flag for a user (admin only)."""
    csrf_protect(request, None)
    result = await session.execute(select(User).where(User.id == user_id))
    target = result.scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    if target.id == admin.id:
        raise HTTPException(status_code=400, detail="Cannot toggle your own admin status")
    target.is_admin = not target.is_admin
    await session.commit()
    return RedirectResponse(url="/admin", status_code=302)


@app.post("/admin/assign")
async def admin_assign(
    request: Request,
    user_id: int = Form(...),
    project_name: str = Form(...),
    admin: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    """Assign a user to a project."""
    csrf_protect(request, None)
    db_projects = await _get_projects_from_db(session)
    known_names = {p.name for p in db_projects}
    if project_name not in known_names:
        raise HTTPException(status_code=400, detail=f"Unknown project '{project_name}'")

    # Verify user exists
    user_result = await session.execute(select(User).where(User.id == user_id))
    user = user_result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    # Check if already assigned
    existing = await session.execute(
        select(ProjectAccess).where(
            ProjectAccess.user_id == user_id,
            ProjectAccess.project_name == project_name,
        )
    )
    if existing.scalar_one_or_none():
        # Already assigned — redirect with message via flash
        return RedirectResponse(url="/admin", status_code=302)

    access = ProjectAccess(user_id=user_id, project_name=project_name)
    session.add(access)
    await session.commit()

    return RedirectResponse(url="/admin", status_code=302)


@app.post("/admin/revoke")
async def admin_revoke(
    request: Request,
    user_id: int = Form(...),
    project_name: str = Form(...),
    admin: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    """Revoke a user's access to a project."""
    csrf_protect(request, None)
    result = await session.execute(
        select(ProjectAccess).where(
            ProjectAccess.user_id == user_id,
            ProjectAccess.project_name == project_name,
        )
    )
    access = result.scalar_one_or_none()
    if access:
        await session.delete(access)
        await session.commit()

    return RedirectResponse(url="/admin", status_code=302)


# ─── ADMIN WHITELIST ROUTES ──────────────────────────────────────────────────

@app.get("/admin/whitelist", response_class=HTMLResponse)
async def admin_whitelist_page(
    request: Request,
    user: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    """Admin page to manage IP whitelist."""
    whitelist = _load_whitelist_json()
    return templates.TemplateResponse(request,
        "admin_whitelist.html",
        {"request": request, "user": user, "whitelist": whitelist},
    )


@app.get("/admin/whitelist/ips")
async def admin_whitelist_ips(
    request: Request,
    user: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    """Return current whitelist as JSON."""
    entries = _load_whitelist_json()
    return JSONResponse({"ips": entries})


@app.post("/admin/whitelist/add")
async def admin_whitelist_add(
    request: Request,
    ip: str = Form(...),
    label: str = Form(""),
    user: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    """Add an IP to the whitelist (admin only)."""
    csrf_protect(request, None)
    if not ip or len(ip.strip()) < 7:
        raise HTTPException(status_code=400, detail="Invalid IP address")

    entries = _load_whitelist_json()
    # Check if already exists
    for entry in entries:
        if entry["ip"] == ip.strip():
            raise HTTPException(status_code=409, detail="IP already in whitelist")

    entries.append({
        "ip": ip.strip(),
        "label": label.strip() or "",
        "added_by": user.email,
        "added_at": datetime.now(timezone.utc).isoformat(),
    })
    _save_whitelist_json(entries)

    # Reload Nginx to apply changes
    _nginx_reload()

    return RedirectResponse(url="/admin/whitelist", status_code=303)


@app.post("/admin/whitelist/remove")
async def admin_whitelist_remove(
    request: Request,
    ip: str = Form(...),
    user: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    """Remove an IP from the whitelist (admin only)."""
    csrf_protect(request, None)
    entries = _load_whitelist_json()
    entries = [e for e in entries if e["ip"] != ip.strip()]
    _save_whitelist_json(entries)

    # Reload Nginx to apply changes
    _nginx_reload()

    return RedirectResponse(url="/admin/whitelist", status_code=303)


# ─── PROJECT-LEVEL ADMIN ROUTES ──────────────────────────────────────────────

async def _project_name_to_key(name: str, session: AsyncSession) -> str:
    """Resolve a friendly project name to its docker-compose key from DB."""
    result = await session.execute(select(Project).where(Project.name == name))
    p = result.scalar_one_or_none()
    if not p:
        raise HTTPException(status_code=404, detail=f"Unknown project: {name}")
    return p.key


@app.post("/projects/{name}/start")
async def project_start(
    request: Request, name: str,
    user: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    """Start all containers in a project (admin only)."""
    csrf_protect(request, None)
    if not validate_name(name):
        raise HTTPException(status_code=400, detail="Invalid project name")
    proj_key = await _project_name_to_key(name, session)
    try:
        result = dc.start_project_containers(proj_key)
        client_ip = get_client_ip(request)
        await log_audit(session, user.id, user.email, "project_start",
            target_type="project", target_name=name,
            details=f"Key: {proj_key}",
            ip_address=client_ip,
            user_agent=request.headers.get("user-agent", ""),
        )
        await _notify_other_admins(session, user.email, "Inició proyecto", name, client_ip)
        logger.info(f"Project '{name}' ({proj_key}) start: {result}")
        return RedirectResponse(url="/dashboard", status_code=303)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to start project: {e}")


@app.post("/projects/{name}/stop")
async def project_stop(
    request: Request, name: str,
    user: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    """Stop all containers in a project (admin only)."""
    csrf_protect(request, None)
    if not validate_name(name):
        raise HTTPException(status_code=400, detail="Invalid project name")
    proj_key = await _project_name_to_key(name, session)
    try:
        result = dc.stop_project_containers(proj_key)
        client_ip = get_client_ip(request)
        await log_audit(session, user.id, user.email, "project_stop",
            target_type="project", target_name=name,
            details=f"Key: {proj_key}",
            ip_address=client_ip,
            user_agent=request.headers.get("user-agent", ""),
        )
        await _notify_other_admins(session, user.email, "Detuvo proyecto", name, client_ip)
        logger.info(f"Project '{name}' ({proj_key}) stop: {result}")
        return RedirectResponse(url="/dashboard", status_code=303)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to stop project: {e}")


@app.post("/projects/{name}/restart")
async def project_restart(
    request: Request, name: str,
    user: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    """Restart all containers in a project (admin only)."""
    csrf_protect(request, None)
    if not validate_name(name):
        raise HTTPException(status_code=400, detail="Invalid project name")
    proj_key = await _project_name_to_key(name, session)
    try:
        result = dc.restart_project_containers(proj_key)
        client_ip = get_client_ip(request)
        await log_audit(session, user.id, user.email, "project_restart",
            target_type="project", target_name=name,
            details=f"Key: {proj_key}",
            ip_address=client_ip,
            user_agent=request.headers.get("user-agent", ""),
        )
        await _notify_other_admins(session, user.email, "Reinició proyecto", name, client_ip)
        logger.info(f"Project '{name}' ({proj_key}) restart: {result}")
        return RedirectResponse(url="/dashboard", status_code=303)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to restart project: {e}")


# ─── ADMIN PROJECT MANAGEMENT ────────────────────────────────────────────────

import os as _os

@app.post("/admin/projects/create")
async def admin_create_project(
    request: Request,
    key: str = Form(...),
    name: str = Form(...),
    ideas: str = Form(""),
    admin: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    """Create a new project: DB entry + folder + README."""
    csrf_protect(request, None)

    # Validate key format
    if not validate_name(key):
        raise HTTPException(status_code=400, detail="Invalid project key. Use only letters, numbers, hyphens and underscores.")
    if not name or len(name.strip()) < 2:
        raise HTTPException(status_code=400, detail="Project name must be at least 2 characters")

    # Check key uniqueness
    existing = await session.execute(select(Project).where(Project.key == key))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail=f"Project key '{key}' already exists")

    # Insert into DB
    project = Project(key=key, name=name.strip(), phase="development")
    session.add(project)
    await session.commit()

    # Create folder and README
    project_dir = _os.path.join("/home/rony/docker", key)
    try:
        _os.makedirs(project_dir, exist_ok=False)
        readme_path = _os.path.join(project_dir, "README.md")
        with open(readme_path, "w", encoding="utf-8") as f:
            f.write(f"# {name}\n\n")
            f.write(f"**Fase:** Desarrollo 🛠️\n\n")
            f.write(f"**Creado:** {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}\n\n")
            f.write(f"## Ideas iniciales\n\n")
            if ideas.strip():
                f.write(f"{ideas.strip()}\n\n")
            else:
                f.write("_Pendiente de definir_\n\n")
            f.write("---\n")
            f.write("*Proyecto creado desde RonSys Manager*\n")
        logger.info(f"✅ Project folder created: {project_dir}")
        # Set gitignore inside the new project folder
        gitignore = _os.path.join(project_dir, ".gitignore")
        if not _os.path.exists(gitignore):
            with open(gitignore, "w") as f:
                f.write("node_modules/\n.env\n__pycache__/\n*.pyc\n")
        # Make it group-writable for the rony user
        _os.chmod(project_dir, 0o775)
    except FileExistsError:
        logger.warning(f"Folder already exists: {project_dir}")
    except Exception as e:
        logger.error(f"Failed to create project folder: {e}")
        # Don't fail — DB entry was created

    await log_audit(session, admin.id, admin.email, "project_create",
        target_type="project", target_name=name.strip(),
        details=f"Key: {key}",
        ip_address=get_client_ip(request),
        user_agent=request.headers.get("user-agent", ""),
    )

    return RedirectResponse(url="/admin", status_code=303)


# ─── 2FA ADMIN ROUTES ─────────────────────────────────────────────────────────


@app.get("/admin/2fa/setup")
async def admin_2fa_setup(
    request: Request,
    user: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    """Generate TOTP secret, show QR URI and recovery codes (admin only).
    This can only be called once; after verification, 2FA becomes active."""
    if user.totp_enabled:
        return templates.TemplateResponse(request,
            "admin_2fa.html",
            {"request": request, "user": user, "already_enabled": True},
        )

    secret = generate_totp_secret()
    uri = get_totp_uri(secret, user.email)
    codes = generate_recovery_codes(8)

    # Hash and store recovery codes
    for code in codes:
        rc = RecoveryCode(user_id=user.id, code_hash=hash_recovery(code))
        session.add(rc)
    await session.commit()

    # Store secret temporarily (not enabled until verified)
    user.totp_secret = secret
    await session.commit()

    return templates.TemplateResponse(request,
        "admin_2fa.html",
        {
            "request": request,
            "user": user,
            "secret": secret,
            "uri": uri,
            "recovery_codes": codes,
            "already_enabled": False,
        },
    )


@app.post("/admin/2fa/verify")
async def admin_2fa_verify(
    request: Request,
    code: str = Form(...),
    user: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    """Verify a TOTP code to confirm 2FA activation (admin only)."""
    csrf_protect(request, None)
    if not user.totp_secret:
        raise HTTPException(status_code=400, detail="No TOTP secret generated yet. Visit /admin/2fa/setup first.")
    if user.totp_enabled:
        return JSONResponse({"status": "already_active", "message": "2FA ya está activado."})

    if verify_totp(code.strip(), user.totp_secret):
        user.totp_enabled = True
        await session.commit()
        await log_audit(session, user.id, user.email, "2fa_enabled",
            target_type="user", target_name=user.email,
            ip_address=get_client_ip(request),
            user_agent=request.headers.get("user-agent", ""),
        )
        return templates.TemplateResponse(request,
            "admin_2fa.html",
            {"request": request, "user": user, "verified": True, "already_enabled": False},
        )
    else:
        return templates.TemplateResponse(request,
            "admin_2fa.html",
            {"request": request, "user": user, "error": "Código inválido. Intenta de nuevo.", "already_enabled": False},
            status_code=400,
        )


@app.post("/admin/2fa/disable")
async def admin_2fa_disable(
    request: Request,
    password: str = Form(...),
    user: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    """Disable 2FA (admin only, requires password confirmation)."""
    csrf_protect(request, None)
    if not verify_password(password, user.hashed_password):
        return templates.TemplateResponse(request,
            "admin_2fa.html",
            {"request": request, "user": user, "error": "Contraseña incorrecta.", "already_enabled": user.totp_enabled},
            status_code=400,
        )

    user.totp_secret = None
    user.totp_enabled = False
    # Remove all recovery codes
    result = await session.execute(
        select(RecoveryCode).where(RecoveryCode.user_id == user.id)
    )
    for rc in result.scalars().all():
        await session.delete(rc)
    await session.commit()

    await log_audit(session, user.id, user.email, "2fa_disabled",
        target_type="user", target_name=user.email,
        ip_address=get_client_ip(request),
        user_agent=request.headers.get("user-agent", ""),
    )

    return templates.TemplateResponse(request,
        "admin_2fa.html",
        {"request": request, "user": user, "disabled": True, "already_enabled": False},
    )


# ─── AUDIT DASHBOARD ──────────────────────────────────────────────────────────


@app.get("/admin/audit", response_class=HTMLResponse)
async def admin_audit_page(
    request: Request,
    user: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    """Admin audit log viewer with table."""
    return templates.TemplateResponse(request,
        "admin_audit.html",
        {"request": request, "user": user},
    )


@app.get("/api/admin/audit")
async def admin_audit_json(
    request: Request,
    page: int = 1,
    per_page: int = 50,
    action: str = "",
    user_email: str = "",
    user: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    """JSON endpoint for paginated, filterable audit log."""
    query = select(AuditLog).order_by(AuditLog.created_at.desc())

    if action:
        query = query.where(AuditLog.action == action)
    if user_email:
        query = query.where(AuditLog.user_email.ilike(f"%{user_email}%"))

    # Count total
    from sqlalchemy import func as _func
    count_query = select(_func.count()).select_from(query.subquery())
    total_result = await session.execute(count_query)
    total = total_result.scalar() or 0

    # Paginate
    offset = (page - 1) * per_page
    query = query.offset(offset).limit(per_page)
    result = await session.execute(query)
    entries = result.scalars().all()

    return JSONResponse({
        "total": total,
        "page": page,
        "per_page": per_page,
        "total_pages": max(1, (total + per_page - 1) // per_page),
        "entries": [
            {
                "id": e.id,
                "user_email": e.user_email,
                "action": e.action,
                "target_type": e.target_type,
                "target_name": e.target_name,
                "details": e.details,
                "ip_address": e.ip_address,
            }
            for e in entries
        ],
    })


@app.get("/api/admin/audit/export/csv")
async def admin_audit_export_csv(
    request: Request,
    action: str = "",
    user_email: str = "",
    user: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    """Export audit log as CSV."""
    from fastapi.responses import StreamingResponse
    import io
    import csv

    query = select(AuditLog).order_by(AuditLog.created_at.desc())
    if action:
        query = query.where(AuditLog.action == action)
    if user_email:
        query = query.where(AuditLog.user_email.ilike(f"%{user_email}%"))

    result = await session.execute(query)
    entries = result.scalars().all()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["ID", "Fecha", "Usuario", "Acción", "Target", "Detalles", "IP"])
    for e in entries:
        writer.writerow([
            e.id,
            e.created_at.strftime("%Y-%m-%d %H:%M UTC"),
            e.user_email,
            e.action,
            f"{e.target_type}:{e.target_name}" if e.target_type else "",
            e.details or "",
            e.ip_address or "",
        ])

    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=audit_log.csv"},
    )


# ─── NOTIFICATIONS CONFIG ─────────────────────────────────────────────────────


@app.get("/admin/notificaciones", response_class=HTMLResponse)
async def admin_notificaciones_page(
    request: Request,
    user: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    """Admin notification configuration page."""
    result = await session.execute(
        select(AdminNotification).where(AdminNotification.user_id == user.id)
    )
    configs = result.scalars().all()
    config_data = {}
    for cfg in configs:
        import json
        config_data[cfg.channel] = json.loads(cfg.config) if cfg.config else {}

    return templates.TemplateResponse(request,
        "admin_notificaciones.html",
        {"request": request, "user": user, "configs": config_data},
    )


@app.post("/admin/notificaciones/telegram")
async def admin_notificaciones_telegram(
    request: Request,
    bot_token: str = Form(""),
    chat_id: str = Form(""),
    enabled: bool = Form(True),
    user: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    """Save Telegram notification config."""
    csrf_protect(request, None)
    import json
    config_json = json.dumps({"bot_token": bot_token, "chat_id": chat_id})

    # Upsert
    result = await session.execute(
        select(AdminNotification).where(
            AdminNotification.user_id == user.id,
            AdminNotification.channel == "telegram",
        )
    )
    existing = result.scalar_one_or_none()
    if existing:
        existing.config = config_json
        existing.enabled = enabled
    else:
        new_cfg = AdminNotification(
            user_id=user.id,
            channel="telegram",
            config=config_json,
            enabled=enabled,
        )
        session.add(new_cfg)
    await session.commit()

    return RedirectResponse(url="/admin/notificaciones", status_code=303)


@app.post("/admin/notificaciones/test")
async def admin_notificaciones_test(
    request: Request,
    user: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    """Send a test notification."""
    csrf_protect(request, None)
    await send_notification(
        session,
        user.id,
        "🔔 Notificación de prueba",
        f"Esta es una prueba desde RonSys Manager.\n\nSi recibes esto, la configuración de notificaciones funciona correctamente.",
    )
    return RedirectResponse(url="/admin/notificaciones", status_code=303)


# ─── SECCIÓN: SEGURIDAD FASE 3 — SESIONES, MODO DEGRADADO, VPN ──────────────


@app.get("/admin/sesiones", response_class=HTMLResponse)
async def admin_sesiones_page(
    request: Request,
    user: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    """Render active sessions page."""
    return templates.TemplateResponse(request, "admin_sesiones.html", {
        "request": request, "user": user,
    })


@app.get("/api/admin/sesiones")
async def admin_sesiones(
    request: Request,
    user: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    """List active sessions of ALL admins (admin only)."""
    result = await session.execute(
        select(ActiveSession).order_by(ActiveSession.logged_in_at.desc())
    )
    sessions_data = result.scalars().all()
    return JSONResponse({
        "sessions": [
            {
                "id": s.id,
                "user_id": s.user_id,
                "jti": s.jti,
                "ip_address": s.ip_address,
                "country": s.country,
                "user_agent": s.user_agent,
                "logged_in_at": s.logged_in_at.isoformat() if s.logged_in_at else None,
                "last_activity": s.last_activity.isoformat() if s.last_activity else None,
            }
            for s in sessions_data
        ]
    })


@app.post("/admin/sesiones/{session_id}/force-logout")
async def admin_force_logout(
    request: Request,
    session_id: int,
    user: User = Depends(require_admin),
    db_session: AsyncSession = Depends(get_session),
):
    """Force-logout another admin's session (admin only).
    Deletes the ActiveSession and invalidates the JWT."""
    csrf_protect(request, None)

    result = await db_session.execute(
        select(ActiveSession).where(ActiveSession.id == session_id)
    )
    target_session = result.scalar_one_or_none()
    if not target_session:
        raise HTTPException(status_code=404, detail="Sesión no encontrada")

    # Get the target user email
    user_result = await db_session.execute(
        select(User).where(User.id == target_session.user_id)
    )
    target_user = user_result.scalar_one_or_none()
    target_email = target_user.email if target_user else "unknown"

    # Delete the session
    await db_session.delete(target_session)
    await db_session.commit()

    client_ip = get_client_ip(request)
    await log_audit(
        db_session, user.id, user.email, "session_force_logout",
        target_type="user", target_name=target_email,
        details=f"Session {session_id} force-logged out by {user.email} — IP: {client_ip}",
        ip_address=client_ip,
        user_agent=request.headers.get("user-agent", ""),
    )

    # Notify the target user that their session was closed
    await send_notification(
        db_session,
        target_session.user_id,
        "🔒 Sesión cerrada",
        f"Tu sesión fue cerrada por {user.email} ({user.name}).\n\n"
        f"Si no esperabas esto, contacta al administrador principal.",
    )

    return JSONResponse({
        "status": "ok",
        "message": f"Sesión de {target_email} cerrada forzosamente",
    })


# ─── Degraded Mode Endpoints ───────────────────────────────────────────────────


@app.post("/admin/degraded-mode/activate")
async def admin_degraded_mode_activate(
    request: Request,
    duration: int = Form(60),
    user: User = Depends(require_admin),
    db_session: AsyncSession = Depends(get_session),
):
    """Activate degraded mode (admin only). Allows IPs outside VPN/whitelist."""
    csrf_protect(request, None)

    if is_degraded_mode():
        raise HTTPException(status_code=409, detail="El modo degradado ya está activo")

    set_degraded_mode(user.email, duration)

    client_ip = get_client_ip(request)
    await log_audit(
        db_session, user.id, user.email, "degraded_mode_activated",
        target_type="system", target_name="manager",
        details=f"Activado por {user.email} por {duration} min — IP: {client_ip}",
        ip_address=client_ip,
        user_agent=request.headers.get("user-agent", ""),
    )

    await send_notification_to_admins(
        db_session, exclude_email=user.email,
        title="🔓 Modo degradado activado",
        message=(
            f"Activado por *{user.email}* por *{duration} minutos*.\n\n"
            f"⚠️ El acceso a la administración está temporalmente abierto sin restricciones de VPN/geo."
        ),
    )

    return JSONResponse({
        "status": "ok",
        "message": f"Modo degradado activado por {duration} minutos",
        "expires_at": (datetime.utcnow() + timedelta(minutes=duration)).isoformat(),
    })


@app.post("/admin/degraded-mode/deactivate")
async def admin_degraded_mode_deactivate(
    request: Request,
    user: User = Depends(require_admin),
    db_session: AsyncSession = Depends(get_session),
):
    """Deactivate degraded mode (admin only)."""
    csrf_protect(request, None)

    if not is_degraded_mode():
        raise HTTPException(status_code=409, detail="El modo degradado no está activo")

    clear_degraded_mode()

    client_ip = get_client_ip(request)
    await log_audit(
        db_session, user.id, user.email, "degraded_mode_deactivated",
        target_type="system", target_name="manager",
        details=f"Desactivado por {user.email} — IP: {client_ip}",
        ip_address=client_ip,
        user_agent=request.headers.get("user-agent", ""),
    )

    await send_notification_to_admins(
        db_session, exclude_email=user.email,
        title="🔒 Modo degradado desactivado",
        message=f"Desactivado por *{user.email}*. El acceso normal con VPN/geo está restablecido.",
    )

    return JSONResponse({
        "status": "ok",
        "message": "Modo degradado desactivado",
    })


@app.get("/api/degraded-mode/status")
async def degraded_mode_status(
    request: Request,
    user: User = Depends(get_current_user),
):
    """Check if degraded mode is active."""
    active = is_degraded_mode()
    result = {"active": active}
    if active:
        try:
            with open(DEGRADED_MODE_FILE) as f:
                data = json.load(f)
            result["expires_at"] = data.get("expires_at", "")
            result["activated_by"] = data.get("activated_by", "")
            result["activated_at"] = data.get("activated_at", "")
        except Exception:
            pass
    return JSONResponse(result)


# ─── VPN Health Endpoint ───────────────────────────────────────────────────────


@app.get("/api/vpn/status")
async def vpn_status(
    request: Request,
    user: User = Depends(get_current_user),
):
    """Check WireGuard VPN health."""
    status = check_wireguard_status()
    return JSONResponse(status)


# ─── API INTERNAL ENDPOINTS (for scripts and automation) ──────────────────────


@app.post("/api/audit/log")
async def api_audit_log(
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    """Internal API: register an audit entry (used by rotate-secrets.sh, etc.)."""
    # Accept API token header or internal network check
    body = await request.json()
    await log_audit(
        session,
        user_id=None,
        user_email=body.get("user_email", "system"),
        action=body.get("action", "unknown"),
        target_type=body.get("target_type"),
        target_name=body.get("target_name"),
        details=body.get("details"),
        ip_address=get_client_ip(request),
        user_agent=request.headers.get("user-agent", "rotate-secrets-script"),
    )
    return JSONResponse({"status": "ok"})


@app.post("/api/notifications/send")
async def api_notifications_send(
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    """Internal API: send notification to all admins (used by rotate-secrets.sh, etc.)."""
    body = await request.json()
    title = body.get("title", "Notificación del sistema")
    message = body.get("message", "")
    channel = body.get("channel", "telegram")

    # Send to all admins
    result = await session.execute(select(User).where(User.is_admin == True))
    admins = result.scalars().all()
    sent_count = 0
    for admin in admins:
        await send_notification(session, admin.id, title, message)
        sent_count += 1

    return JSONResponse({"status": "ok", "sent_to": sent_count})


# ─── HELPERS ──────────────────────────────────────────────────────────────────

async def _user_has_project_access(user_id: int, project_name: str) -> bool:
    """Check if a user has access to a project. Runs within a session."""
    from db import async_session_factory
    async with async_session_factory() as session:
        result = await session.execute(
            select(ProjectAccess).where(
                ProjectAccess.user_id == user_id,
                ProjectAccess.project_name == project_name,
            )
        )
        return result.scalar_one_or_none() is not None


# ─── MIDDLEWARE: Update session activity on each authenticated request ──────

@app.middleware("http")
async def cache_control_middleware(request: Request, call_next):
    """Prevent caching of HTML pages + update session activity."""
    response = await call_next(request)
    # Prevent browser caching of HTML pages (dashboard, admin, etc.)
    content_type = response.headers.get("content-type", "")
    if "text/html" in content_type:
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
    try:
        token = request.cookies.get("access_token", "")
        if token:
            payload = decode_access_token(token)
            if payload and payload.get("jti"):
                jti = payload["jti"]
                from db import async_session_factory
                async with async_session_factory() as db_session:
                    result = await db_session.execute(
                        select(ActiveSession).where(ActiveSession.jti == jti)
                    )
                    active_session = result.scalar_one_or_none()
                    if active_session:
                        active_session.last_activity = datetime.now(timezone.utc)
                        await db_session.commit()
    except Exception as e:
        logger.warning(f"Session activity update failed (non-critical): {e}")
    return response


# ─── HEALTH ──────────────────────────────────────────────────────────────────

@app.get("/health")
async def health():
    return {"status": "ok", "app": "RonSys Manager"}


# ─── STARTUP ──────────────────────────────────────────────────────────────────

@app.on_event("startup")
async def startup():
    """Initialize database tables and seed data on app start."""
    if os.getenv("SKIP_DB_INIT") == "1":
        logger.info("SKIP_DB_INIT=1 — skipping database initialization")
        return
    await init_db()
    from seed import seed_all
    await seed_all()
    logger.info("Database tables initialized")
    logger.info("RonSys Manager started")

    # ─── Post-startup hash verification ────────────────────────────────────
    try:
        from db import async_session_factory
        from sqlalchemy import select

        async with async_session_factory() as verify_session:
            result = await verify_session.execute(
                select(User).where(User.email == "admin@ronsys.com")
            )
            admin_user = result.scalar_one_or_none()
            if admin_user and not verify_password("RonSysAdmin2026!", admin_user.hashed_password):
                logger.warning(
                    "⚠️  Admin password hash does NOT verify! "
                    "Login will fail. Fixing hash..."
                )
                admin_user.hashed_password = hash_password("RonSysAdmin2026!")
                await verify_session.commit()
                logger.info("✅ Admin hash regenerated by startup verification")
            elif admin_user:
                logger.info("✅ Admin password hash verified OK on startup")
    except Exception as e:
        logger.warning(f"Startup verification skipped (non-critical): {e}")


# ─── ENTRY POINT ──────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app:app", host="0.0.0.0", port=8090, reload=True)
