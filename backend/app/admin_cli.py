"""Explicit first-administrator bootstrap command."""
from __future__ import annotations

import getpass
import os
import re
import sys

import psycopg
from pwdlib import PasswordHash


def main() -> int:
    if len(sys.argv) not in (3, 4) or sys.argv[1] != "create-first-admin":
        print(
            "Usage: python -m app.admin_cli create-first-admin <email> [--password-from-env]",
            file=sys.stderr,
        )
        return 2
    non_interactive = len(sys.argv) == 4 and sys.argv[3] == "--password-from-env"
    if len(sys.argv) == 4 and not non_interactive:
        print("Unsupported bootstrap option.", file=sys.stderr)
        return 2
    if non_interactive and os.environ.get("GITHUB_ACTIONS") != "true":
        print("Environment-password mode is restricted to GitHub Actions.", file=sys.stderr)
        return 2
    email = sys.argv[2].strip().lower()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        print("A valid email address is required.", file=sys.stderr)
        return 2
    url = os.environ.get("DIRECT_DATABASE_URL") or os.environ.get("DATABASE_URL")
    if not url:
        print("DIRECT_DATABASE_URL or DATABASE_URL is not set.", file=sys.stderr)
        return 1
    if non_interactive:
        password = os.environ.get("TIRS_FIRST_ADMIN_PASSWORD", "")
        if not password:
            print("TIRS_FIRST_ADMIN_PASSWORD is required for GitHub Actions bootstrap.", file=sys.stderr)
            return 2
    else:
        password = getpass.getpass("Admin password (12+ characters): ")
        confirmation = getpass.getpass("Confirm password: ")
        if password != confirmation:
            print("Passwords must match and contain 12–256 characters.", file=sys.stderr)
            return 2
    if len(password) < 12 or len(password) > 256:
        print("Passwords must contain 12–256 characters.", file=sys.stderr)
        return 2
    try:
        with psycopg.connect(
            url.replace("postgresql+psycopg://", "postgresql://", 1),
            connect_timeout=10,
            prepare_threshold=None,
        ) as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_advisory_xact_lock(424242, 2)")
                count = cursor.execute(
                    "SELECT count(*) AS total FROM users WHERE role = 'admin'"
                ).fetchone()[0]
                if count:
                    print("An administrator already exists; use an admin invitation instead.", file=sys.stderr)
                    return 1
                password_hash = PasswordHash.recommended().hash(password)
                existing = cursor.execute(
                    "SELECT id FROM users WHERE lower(email) = %s FOR UPDATE",
                    (email,),
                ).fetchone()
                if existing is not None:
                    user_id = existing[0]
                    cursor.execute(
                        """UPDATE users
                           SET password_hash = %s, role = 'admin', account_status = 'active',
                               email_verified_at = COALESCE(email_verified_at, NOW()),
                               updated_at = NOW()
                           WHERE id = %s""",
                        (password_hash, user_id),
                    )
                    action = "admin.first_account_promoted"
                    message = "Promoted existing account to first administrator"
                else:
                    user_id = cursor.execute(
                        """INSERT INTO users
                           (email, password_hash, role, account_status, email_verified_at)
                           VALUES (%s, %s, 'admin', 'active', NOW())
                           RETURNING id""",
                        (email, password_hash),
                    ).fetchone()[0]
                    action = "admin.first_account_created"
                    message = "Created first administrator account"
                cursor.execute(
                    """INSERT INTO audit_events (actor_user_id, event_type, target_user_id, details)
                       VALUES (%s, %s, %s, '{}'::jsonb)""",
                    (user_id, action, user_id),
                )
        print(f"{message} (user id {user_id}).")
        return 0
    except psycopg.errors.UniqueViolation:
        print("An account with this email already exists.", file=sys.stderr)
        return 1
    except psycopg.Error as exc:
        print(f"Database operation failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
