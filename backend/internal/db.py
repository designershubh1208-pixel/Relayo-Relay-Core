from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import asyncpg


MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "migrations"


async def init_db_pool(database_url: str, min_size: int = 2, max_size: int = 20) -> asyncpg.Pool:
    async def _init_conn(conn: asyncpg.Connection) -> None:
        await conn.set_type_codec(
            "jsonb",
            encoder=lambda v: json.dumps(v, default=str),
            decoder=json.loads,
            schema="pg_catalog",
        )

    return await asyncpg.create_pool(
        dsn=database_url,
        min_size=min_size,
        max_size=max_size,
        init=_init_conn,
    )


async def run_migrations(pool: asyncpg.Pool) -> list[str]:
    """Execute SQL migration files in lexical order inside a transaction per file."""
    applied: list[str] = []
    migration_files = sorted(MIGRATIONS_DIR.glob("*.sql"))

    async with pool.acquire() as conn:
        await conn.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version TEXT PRIMARY KEY,
                applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
            """
        )
        rows = await conn.fetch("SELECT version FROM schema_migrations")
        existing = {row["version"] for row in rows}

        for path in migration_files:
            version = path.name
            if version in existing:
                continue
            sql = path.read_text(encoding="utf-8")
            async with conn.transaction():
                await conn.execute(sql)
                await conn.execute(
                    "INSERT INTO schema_migrations (version) VALUES ($1) ON CONFLICT (version) DO NOTHING",
                    version,
                )
            applied.append(version)

    return applied


def row_to_dict(row: asyncpg.Record | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return dict(row)
