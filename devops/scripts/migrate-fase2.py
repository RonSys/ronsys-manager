#!/usr/bin/env python3
"""
migrate-fase2.py — Migración de base de datos para Fase 2

Crea/actualiza las siguientes tablas y columnas en la DB manager:
  - users:         totp_secret VARCHAR(64), totp_enabled BOOLEAN DEFAULT FALSE
  - recovery_codes: id, user_id, code_hash, used, created_at
  - audit_logs:     id, user_id, action, target_type, target_name, details,
                    ip_address, user_agent, created_at
  - admin_notifications: id, user_id, channel, config (JSON), enabled, created_at
  - notification_queue:  id, from_user_id, to_user_id, action, target_name,
                         ip_address, channel, status, created_at, sent_at

Usa SQLAlchemy Core + asyncpg para ejecutar las migraciones.

Uso:
    python scripts/migrate-fase2.py
"""

import asyncio
import logging
import os
from datetime import datetime, timezone

from sqlalchemy import (
    MetaData, Table, Column, Integer, String, Boolean, DateTime,
    Text, ForeignKey, UniqueConstraint, text, inspect, create_engine
)
from sqlalchemy.ext.asyncio import create_async_engine as create_async_engine_

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("migrate-fase2")

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+asyncpg://manager:manager_segura_2026@localhost:5433/manager",
)


async def column_exists(conn, table_name: str, column_name: str) -> bool:
    """Check if a column exists in a table."""
    result = await conn.execute(
        text(
            "SELECT COUNT(*) FROM information_schema.columns "
            "WHERE table_name = :table AND column_name = :col"
        ),
        {"table": table_name, "col": column_name},
    )
    row = result.fetchone()
    return row[0] > 0


async def table_exists(conn, table_name: str) -> bool:
    """Check if a table exists."""
    result = await conn.execute(
        text(
            "SELECT COUNT(*) FROM information_schema.tables "
            "WHERE table_name = :table AND table_schema = 'public'"
        ),
        {"table": table_name},
    )
    row = result.fetchone()
    return row[0] > 0


async def run_migrations():
    """Execute all Fase 2 database migrations."""
    engine = create_async_engine_(DATABASE_URL, echo=True)

    async with engine.connect() as conn:
        # ── 1. users: add totp columns ──────────────────────────────────────
        logger.info("📦 Verificando columnas 2FA en tabla 'users'...")

        if not await column_exists(conn, "users", "totp_secret"):
            logger.info("   ➕ Agregando columna 'totp_secret' a users...")
            await conn.execute(
                text("ALTER TABLE users ADD COLUMN totp_secret VARCHAR(64)")
            )
        else:
            logger.info("   ✅ 'totp_secret' ya existe")

        if not await column_exists(conn, "users", "totp_enabled"):
            logger.info("   ➕ Agregando columna 'totp_enabled' a users...")
            await conn.execute(
                text(
                    "ALTER TABLE users ADD COLUMN totp_enabled "
                    "BOOLEAN DEFAULT FALSE NOT NULL"
                )
            )
        else:
            logger.info("   ✅ 'totp_enabled' ya existe")

        # ── 2. recovery_codes ───────────────────────────────────────────────
        logger.info("📦 Verificando tabla 'recovery_codes'...")
        if not await table_exists(conn, "recovery_codes"):
            logger.info("   ➕ Creando tabla recovery_codes...")
            await conn.execute(
                text(
                    """
                    CREATE TABLE recovery_codes (
                        id          SERIAL PRIMARY KEY,
                        user_id     INTEGER NOT NULL
                                    REFERENCES users(id) ON DELETE CASCADE,
                        code_hash   VARCHAR(255) NOT NULL,
                        used        BOOLEAN DEFAULT FALSE NOT NULL,
                        created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
                    )
                    """
                )
            )
            # Index for fast lookup
            await conn.execute(
                text(
                    "CREATE INDEX idx_recovery_codes_user_id "
                    "ON recovery_codes(user_id)"
                )
            )
            logger.info("   ✅ Tabla recovery_codes creada")
        else:
            logger.info("   ✅ 'recovery_codes' ya existe")

        # ── 3. audit_logs ───────────────────────────────────────────────────
        logger.info("📦 Verificando tabla 'audit_logs'...")
        if not await table_exists(conn, "audit_logs"):
            logger.info("   ➕ Creando tabla audit_logs...")
            await conn.execute(
                text(
                    """
                    CREATE TABLE audit_logs (
                        id           SERIAL PRIMARY KEY,
                        user_id      INTEGER NOT NULL
                                     REFERENCES users(id) ON DELETE SET NULL,
                        action       VARCHAR(64) NOT NULL,
                        target_type  VARCHAR(64),
                        target_name  VARCHAR(255),
                        details      TEXT,
                        ip_address   VARCHAR(45),
                        user_agent   TEXT,
                        created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
                    )
                    """
                )
            )
            # Indexes for filtering/pagination
            await conn.execute(
                text(
                    "CREATE INDEX idx_audit_logs_user_id ON audit_logs(user_id)"
                )
            )
            await conn.execute(
                text(
                    "CREATE INDEX idx_audit_logs_action ON audit_logs(action)"
                )
            )
            await conn.execute(
                text(
                    "CREATE INDEX idx_audit_logs_created_at "
                    "ON audit_logs(created_at DESC)"
                )
            )
            logger.info("   ✅ Tabla audit_logs creada")
        else:
            logger.info("   ✅ 'audit_logs' ya existe")

        # ── 4. admin_notifications ──────────────────────────────────────────
        logger.info("📦 Verificando tabla 'admin_notifications'...")
        if not await table_exists(conn, "admin_notifications"):
            logger.info("   ➕ Creando tabla admin_notifications...")
            await conn.execute(
                text(
                    """
                    CREATE TABLE admin_notifications (
                        id          SERIAL PRIMARY KEY,
                        user_id     INTEGER NOT NULL
                                    REFERENCES users(id) ON DELETE CASCADE,
                        channel     VARCHAR(32) NOT NULL,
                        config      JSONB NOT NULL DEFAULT '{}',
                        enabled     BOOLEAN DEFAULT TRUE NOT NULL,
                        created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                        updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
                    )
                    """
                )
            )
            # Unique: one config per user per channel
            await conn.execute(
                text(
                    "CREATE UNIQUE INDEX idx_admin_notifications_user_channel "
                    "ON admin_notifications(user_id, channel)"
                )
            )
            logger.info("   ✅ Tabla admin_notifications creada")
        else:
            logger.info("   ✅ 'admin_notifications' ya existe")

        # ── 5. notification_queue ───────────────────────────────────────────
        logger.info("📦 Verificando tabla 'notification_queue'...")
        if not await table_exists(conn, "notification_queue"):
            logger.info("   ➕ Creando tabla notification_queue...")
            await conn.execute(
                text(
                    """
                    CREATE TABLE notification_queue (
                        id            SERIAL PRIMARY KEY,
                        from_user_id  INTEGER
                                      REFERENCES users(id) ON DELETE SET NULL,
                        to_user_id    INTEGER NOT NULL
                                      REFERENCES users(id) ON DELETE CASCADE,
                        action        VARCHAR(64) NOT NULL,
                        target_name   VARCHAR(255),
                        ip_address    VARCHAR(45),
                        channel       VARCHAR(32) DEFAULT 'telegram',
                        status        VARCHAR(16) DEFAULT 'pending'
                                      NOT NULL
                                      CHECK (status IN (
                                          'pending', 'sent', 'failed'
                                      )),
                        error_message TEXT,
                        created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                        sent_at       TIMESTAMPTZ
                    )
                    """
                )
            )
            # Indexes
            await conn.execute(
                text(
                    "CREATE INDEX idx_notification_queue_status "
                    "ON notification_queue(status)"
                )
            )
            await conn.execute(
                text(
                    "CREATE INDEX idx_notification_queue_to_user "
                    "ON notification_queue(to_user_id)"
                )
            )
            logger.info("   ✅ Tabla notification_queue creada")
        else:
            logger.info("   ✅ 'notification_queue' ya existe")

        # ── Commit ──────────────────────────────────────────────────────────
        await conn.commit()

    await engine.dispose()
    logger.info("")
    logger.info("✅ Migración Fase 2 completada exitosamente")
    logger.info("   Columnas agregadas: totp_secret, totp_enabled (en users)")
    logger.info("   Tablas creadas:       recovery_codes, audit_logs,")
    logger.info("                         admin_notifications, notification_queue")
    logger.info("")


def main():
    """Entry point."""
    logger.info("🚀 Iniciando migración Fase 2...")
    logger.info(f"   DB: {DATABASE_URL.split('@')[1] if '@' in DATABASE_URL else DATABASE_URL}")
    logger.info("")

    try:
        asyncio.run(run_migrations())
    except Exception as e:
        logger.error(f"❌ Migración fallida: {e}")
        raise


if __name__ == "__main__":
    main()
