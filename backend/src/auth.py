"""JWT authentication, password hashing, and FastAPI dependencies.

USO:
    from auth import hash_password, verify_password, create_access_token, get_current_user, require_admin
"""

import os
import uuid
import logging
from datetime import datetime, timezone, timedelta

from jose import jwt as _jwt
import bcrypt as _bcrypt
from fastapi import Request, HTTPException, Depends
from fastapi.responses import RedirectResponse

from db import User, get_session
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

logger = logging.getLogger(__name__)

# ─── Configuration ───────────────────────────────────────────────────────────

def _load_jwt_secret() -> str:
    """Load JWT_SECRET from Docker secret file first, then env var, then fallback."""
    secret_path = "/run/secrets/jwt_secret"
    try:
        if os.path.exists(secret_path):
            with open(secret_path, "r") as f:
                secret = f.read().strip()
            if secret:
                logger.info("JWT_SECRET loaded from Docker secret file")
                return secret
    except (OSError, IOError) as e:
        logger.warning(f"Could not read JWT secret from {secret_path}: {e}")

    env_secret = os.getenv("JWT_SECRET")
    if env_secret:
        logger.info("JWT_SECRET loaded from environment variable")
        return env_secret

    fallback = "change-me-in-production-" + uuid.uuid4().hex[:16]
    logger.warning("JWT_SECRET not found in Docker secret or env var — using fallback")
    return fallback


JWT_SECRET = _load_jwt_secret()
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
JWT_EXPIRATION_HOURS = int(os.getenv("JWT_EXPIRATION_HOURS", "2"))
JWT_COOKIE_SECURE = os.getenv("JWT_COOKIE_SECURE", "true").lower() == "true"


# ─── Password hashing ─────────────────────────────────────────────────────────

def hash_password(password: str) -> str:
    """Return bcrypt hash of a plain-text password."""
    return _bcrypt.hashpw(password.encode(), _bcrypt.gensalt()).decode()


def verify_password(plain: str, hashed: str) -> bool:
    """Compare a plain-text password against a bcrypt hash."""
    return _bcrypt.checkpw(plain.encode(), hashed.encode())


# ─── TOTP 2FA (pyotp) ─────────────────────────────────────────────────────────

def generate_totp_secret() -> str:
    """Generate a random base32 secret for TOTP."""
    import pyotp
    return pyotp.random_base32()


def get_totp_uri(secret: str, email: str) -> str:
    """Generate otpauth:// URI for QR code."""
    import pyotp
    return pyotp.totp.TOTP(secret).provisioning_uri(name=email, issuer_name="RonSys Manager")


def verify_totp(code: str, secret: str) -> bool:
    """Validate a 6-digit TOTP code (30s window, 1-step tolerance)."""
    import pyotp
    if not secret:
        return False
    totp = pyotp.TOTP(secret)
    return totp.verify(code, valid_window=1)


def generate_recovery_codes(count: int = 8) -> list[str]:
    """Generate N recovery codes in XXXX-XXXX format."""
    import secrets as _secrets
    codes = []
    for _ in range(count):
        part1 = _secrets.token_hex(2).upper()
        part2 = _secrets.token_hex(2).upper()
        codes.append(f"{part1}-{part2}")
    return codes


def hash_recovery(code: str) -> str:
    """Return bcrypt hash of a recovery code."""
    return _bcrypt.hashpw(code.encode(), _bcrypt.gensalt()).decode()


def verify_recovery(code: str, hashed: str) -> bool:
    """Verify a recovery code against its bcrypt hash."""
    return _bcrypt.checkpw(code.encode(), hashed.encode())


# ─── JWT ──────────────────────────────────────────────────────────────────────

def create_access_token(data: dict, jti: str | None = None) -> tuple[str, str]:
    """Create a signed JWT with standard claims.

    Returns (token, jti) — jti is the unique token ID used for session tracking.
    Pass a jti to reuse an existing one, or let it auto-generate.
    """
    to_encode = data.copy()
    now = datetime.now(timezone.utc)
    token_jti = jti or uuid.uuid4().hex
    to_encode.update({
        "iat": now,
        "exp": now + timedelta(hours=JWT_EXPIRATION_HOURS),
        "jti": token_jti,
    })
    return _jwt.encode(to_encode, JWT_SECRET, algorithm=JWT_ALGORITHM), token_jti


def decode_access_token(token: str) -> dict | None:
    """Decode and verify a JWT, returning the payload or None if invalid/expired."""
    try:
        return _jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except _jwt.ExpiredSignatureError:
        logger.warning("Expired JWT token")
        return None
    except _jwt.JWTError as e:
        logger.warning(f"Invalid JWT token: {e}")
        return None


# ─── FastAPI dependencies ─────────────────────────────────────────────────────

async def get_current_user(
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> User:
    """Extract and validate current user from JWT cookie."""
    token = request.cookies.get("access_token")
    if not token:
        # Try Authorization header fallback
        auth = request.headers.get("Authorization", "")
        if auth.startswith("Bearer "):
            token = auth[7:]

    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")

    payload = decode_access_token(token)
    if payload is None:
        raise HTTPException(status_code=401, detail="Invalid or expired token")

    email = payload.get("sub")
    if not email:
        raise HTTPException(status_code=401, detail="Invalid token payload")

    result = await session.execute(select(User).where(User.email == email))
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=401, detail="User not found")

    return user


async def require_admin(current_user: User = Depends(get_current_user)) -> User:
    """Require the current user to be an admin."""
    if not current_user.is_admin:
        raise HTTPException(status_code=403, detail="Admin access required")
    return current_user
