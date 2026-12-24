"""Apply ordered SQL migrations to the Tirs PostgreSQL database.

Run with: python -m app.migrations
The command is intentionally explicit; application startup never mutates the schema.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import psycopg

MIGRATIONS_DIR = Path(__file__).resolve().parents[1] / "migrations"


def _database_url() -> str:
    url = os.environ.get("DIRECT_DATABASE_URL") or os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DIRECT_DATABASE_URL or DATABASE_URL is not set")
    # Production migrations use the provider direct connection, bypassing
    # transaction pooling. Local Compose may continue to use DATABASE_URL.
    return url.replace("postgresql+psycopg://", "postgresql://", 1)


def apply_migrations() -> list[str]:
    applied_now: list[str] = []
    with psycopg.connect(
        _database_url(), connect_timeout=10, prepare_threshold=None
    ) as connection:
        with connection.transaction():
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version TEXT PRIMARY KEY,
                    applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
                """
            )

        for migration_path in sorted(MIGRATIONS_DIR.glob("*.sql")):
            version = migration_path.name
            with connection.transaction():
                already_applied = connection.execute(
                    "SELECT 1 FROM schema_migrations WHERE version = %s",
                    (version,),
                ).fetchone()
                if already_applied:
                    continue

                migration_sql = migration_path.read_text(encoding="utf-8")
                connection.execute(migration_sql, prepare=False)
                connection.execute(
                    "INSERT INTO schema_migrations (version) VALUES (%s)",
                    (version,),
                )
                applied_now.append(version)

    return applied_now


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] != "up":
        print("Usage: python -m app.migrations [up]", file=sys.stderr)
        return 2

    try:
        applied = apply_migrations()
    except Exception as exc:
        print(f"Migration failed: {exc}", file=sys.stderr)
        return 1

    if applied:
        for version in applied:
            print(f"Applied {version}")
    else:
        print("Database schema is already up to date.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
