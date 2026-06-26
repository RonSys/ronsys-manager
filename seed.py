"""Seed script: creates default admin user and project registry entries.

Usage:
    python seed.py                    # standalone
    python -c "import seed; asyncio.run(seed_all())"  # from app startup
"""

import asyncio
import logging
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker

from db import User, Project, Base
from auth import hash_password

logger = logging.getLogger(__name__)

ADMIN_EMAIL = "admin@ronsys.com"
ADMIN_PASSWORD = "RonSysAdmin2026!"
ADMIN_NAME = "Admin RonSys"

DATABASE_URL = "postgresql+asyncpg://manager:manager_segura_2026@postgres-auth:5432/manager"

# Projects known to the ecosystem
import json as _json

SEED_PROJECTS = [
    {
        "key": "iaas-ronsys", "name": "IaaS-RonSys", "phase": "active",
        "quote_path": None,
        "service_url": "https://ronsyserp.com",
        "demo_creds": _json.dumps([
            {"role": "Admin", "email": "admin@iaas.com", "password": "Admin2026!"},
            {"role": "Usuario", "email": "demo@iaas.com", "password": "Demo2026!"},
        ]),
    },
    {
        "key": "segoviano", "name": "Segoviano", "phase": "active",
        "quote_path": None,
        "service_url": "https://cevicheriaelsegoviano.ronsyserp.com",
        "demo_creds": _json.dumps([
            {"role": "Admin", "email": "admin@segoviano.com", "password": "Admin2026!"},
            {"role": "Vendedor", "email": "vendedor@segoviano.com", "password": "Demo2026!"},
        ]),
    },
    {
        "key": "gestion-examenes", "name": "Gestión de Exámenes Médicos", "phase": "development",
        "quote_path": ".openclaw/cotizaciones/Jackie",
        "service_url": None, "demo_creds": None,
    },
    {
        "key": "gestion-tiktok", "name": "Gestión TikTok", "phase": "development",
        "quote_path": None, "service_url": None, "demo_creds": None,
    },
    {
        "key": "stratify", "name": "Stratify Metrics Hub", "phase": "development",
        "quote_path": None, "service_url": "https://stratify.ronsyserp.com", "demo_creds": None,
    },
]


async def seed_projects(database_url: str = DATABASE_URL):
    """Create project registry entries if they don't exist."""
    engine = create_async_engine(database_url)
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with async_session() as session:
            for p in SEED_PROJECTS:
                result = await session.execute(select(Project).where(Project.key == p["key"]))
                existing = result.scalar_one_or_none()
                if existing:
                    # Update existing project with new fields
                    existing.service_url = existing.service_url or p.get("service_url")
                    existing.demo_creds = existing.demo_creds or p.get("demo_creds")
                    existing.quote_path = p.get("quote_path")
                    continue
                project = Project(
                    key=p["key"],
                    name=p["name"],
                    phase=p["phase"],
                    quote_path=p.get("quote_path"),
                    service_url=p.get("service_url"),
                    demo_creds=p.get("demo_creds"),
                )
                session.add(project)
                logger.info(f"✅ Project created: {p['key']} ({p['phase']})")
            await session.commit()
    finally:
        await engine.dispose()


async def seed_admin(database_url: str = DATABASE_URL):
    """Create admin user if not exists."""
    engine = create_async_engine(database_url)
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with async_session() as session:
            result = await session.execute(select(User).where(User.email == ADMIN_EMAIL))
            existing = result.scalar_one_or_none()

            if existing:
                # Update password in case it changed
                existing.hashed_password = hash_password(ADMIN_PASSWORD)
                existing.name = ADMIN_NAME
                existing.is_admin = True
                await session.commit()
                logger.info(f"✅ Admin password updated: {ADMIN_EMAIL}")
                return False

            admin = User(
                email=ADMIN_EMAIL,
                name=ADMIN_NAME,
                hashed_password=hash_password(ADMIN_PASSWORD),
                is_admin=True,
            )
            session.add(admin)
            await session.commit()
            logger.info(f"✅ Admin user created: {ADMIN_EMAIL}")
            return True
    finally:
        await engine.dispose()


async def seed_all(database_url: str = DATABASE_URL):
    """Run all seed operations."""
    await seed_admin(database_url)
    await seed_projects(database_url)
    logger.info("✅ Seed complete")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(seed_all())
