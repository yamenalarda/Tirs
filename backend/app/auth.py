"""Authentication, account lifecycle, RBAC, and audit API for Tirs."""
from __future__ import annotations

import hashlib
import json
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, EmailStr, Field
from pwdlib import PasswordHash
from psycopg.rows import dict_row

router = APIRouter(prefix="/api/v1", tags=["authentication"])
bearer = HTTPBearer(auto_error=False)
password_hasher = PasswordHash.recommended()
SESSION_MINUTES = 30

LOGIN_RATE_LIMIT = 8
LOGIN_RATE_WINDOW_SECONDS = 900
LOGIN_RATE_COOLDOWN_SECONDS = 300
REGISTER_RATE_LIMIT = 3
REGISTER_RATE_WINDOW_SECONDS = 3600
REGISTER_RATE_COOLDOWN_SECONDS = 900


def _rate_limit_subject_hash(scope: str, subject: str) -> str:
    normalized = _normal_email(subject)
    return hashlib.sha256(f"{scope}\\0{normalized}".encode("utf-8")).hexdigest()


def _consume_rate_limit(
    scope: str,
    subject: str,
    *,
    limit: int,
    window_seconds: int,
    cooldown_seconds: int,
) -> int | None:
    subject_hash = _rate_limit_subject_hash(scope, subject)
    with _connect() as connection:
        connection.execute(
            "DELETE FROM auth_rate_limits WHERE updated_at < NOW() - INTERVAL '7 days'"
        )
        row = connection.execute(
            """
            INSERT INTO auth_rate_limits
                (scope, subject_hash, window_started_at, attempts, updated_at)
            VALUES (%s, %s, NOW(), 1, NOW())
            ON CONFLICT (scope, subject_hash) DO UPDATE SET
                window_started_at = CASE
                    WHEN auth_rate_limits.window_started_at
                         <= NOW() - (%s * INTERVAL '1 second')
                      OR auth_rate_limits.blocked_until <= NOW()
                    THEN NOW()
                    ELSE auth_rate_limits.window_started_at
                END,
                attempts = CASE
                    WHEN auth_rate_limits.window_started_at
                         <= NOW() - (%s * INTERVAL '1 second')
                      OR auth_rate_limits.blocked_until <= NOW()
                    THEN 1
                    ELSE auth_rate_limits.attempts + 1
                END,
                blocked_until = CASE
                    WHEN auth_rate_limits.blocked_until > NOW()
                    THEN auth_rate_limits.blocked_until
                    WHEN auth_rate_limits.window_started_at
                         <= NOW() - (%s * INTERVAL '1 second')
                      OR auth_rate_limits.blocked_until <= NOW()
                    THEN NULL
                    WHEN auth_rate_limits.attempts + 1 >= %s
                    THEN NOW() + (%s * INTERVAL '1 second')
                    ELSE NULL
                END,
                updated_at = NOW()
            RETURNING blocked_until
            """,
            (scope, subject_hash, window_seconds, window_seconds,
             window_seconds, limit, cooldown_seconds),
        ).fetchone()
    blocked_until = row["blocked_until"]
    if blocked_until is None:
        return None
    retry_after = int((blocked_until - datetime.now(timezone.utc)).total_seconds()) + 1
    return max(1, retry_after)


def _clear_rate_limit(connection, scope: str, subject: str) -> None:
    connection.execute(
        "DELETE FROM auth_rate_limits WHERE scope = %s AND subject_hash = %s",
        (scope, _rate_limit_subject_hash(scope, subject)),
    )


def _raise_rate_limited(retry_after: int) -> None:
    raise HTTPException(
        status_code=429,
        detail="Too many attempts. Try again later.",
        headers={"Retry-After": str(retry_after)},
    )




def _connect():
    import os
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise HTTPException(status_code=503, detail="Database is not configured")
    return psycopg.connect(
        url.replace("postgresql+psycopg://", "postgresql://", 1),
        row_factory=dict_row,
        connect_timeout=5,
        prepare_threshold=None,
    )


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _audit(cursor, actor_id: int | None, event_type: str,
           target_id: int | None = None, details: dict[str, Any] | None = None) -> None:
    cursor.execute(
        """INSERT INTO audit_events (actor_user_id, event_type, target_user_id, details)
           VALUES (%s, %s, %s, %s::jsonb)""",
        (actor_id, event_type, target_id, json.dumps(details or {}, ensure_ascii=False)),
    )


def _normal_email(email: str) -> str:
    return email.strip().lower()


def _validate_password(password: str) -> None:
    if len(password) < 12:
        raise HTTPException(status_code=422, detail="Password must contain at least 12 characters")
    if len(password) > 256:
        raise HTTPException(status_code=422, detail="Password is too long")


class RegisterInput(BaseModel):
    email: EmailStr
    password: str = Field(min_length=12, max_length=256)


class LoginInput(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=256)


class InvitationInput(BaseModel):
    email: EmailStr
    role: str = Field(pattern="^(expert|admin)$")
    expires_in_hours: int = Field(default=72, ge=1, le=168)


class AcceptInvitationInput(BaseModel):
    token: str = Field(min_length=32, max_length=256)
    password: str = Field(min_length=12, max_length=256)


class AccountStatusInput(BaseModel):
    account_status: str = Field(pattern="^(active|suspended)$")


def current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
) -> dict[str, Any]:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="Authentication required",
                            headers={"WWW-Authenticate": "Bearer"})
    with _connect() as connection:
        user = connection.execute(
            """
            SELECT u.id, u.email, u.role, u.account_status, u.email_verified_at,
                   u.created_at
            FROM auth_sessions s
            JOIN users u ON u.id = s.user_id
            WHERE s.token_hash = %s AND s.revoked_at IS NULL
              AND s.expires_at > NOW() AND u.account_status = 'active'
            """,
            (_hash_token(credentials.credentials),),
        ).fetchone()
    if user is None:
        raise HTTPException(status_code=401, detail="Invalid or expired session",
                            headers={"WWW-Authenticate": "Bearer"})
    return dict(user)


def require_roles(*roles: str) -> Callable:
    def dependency(user: dict[str, Any] = Depends(current_user)) -> dict[str, Any]:
        if user["role"] not in roles:
            raise HTTPException(status_code=403, detail="Insufficient permissions")
        return user
    return dependency


def _issue_session(connection, user_id: int) -> str:
    token = secrets.token_urlsafe(48)
    connection.execute(
        """INSERT INTO auth_sessions (user_id, token_hash, expires_at)
           VALUES (%s, %s, NOW() + (%s * INTERVAL '1 minute'))""",
        (user_id, _hash_token(token), SESSION_MINUTES),
    )
    return token


@router.post("/auth/register", status_code=status.HTTP_201_CREATED)
def register(payload: RegisterInput) -> dict[str, str]:
    _validate_password(payload.password)
    email = _normal_email(str(payload.email))
    retry_after = _consume_rate_limit(
        "register", email, limit=REGISTER_RATE_LIMIT,
        window_seconds=REGISTER_RATE_WINDOW_SECONDS,
        cooldown_seconds=REGISTER_RATE_COOLDOWN_SECONDS,
    )
    if retry_after is not None:
        _raise_rate_limited(retry_after)
    password_hash = password_hasher.hash(payload.password)
    try:
        with _connect() as connection:
            with connection.cursor() as cursor:
                row = cursor.execute(
                    """INSERT INTO users (email, password_hash, role, account_status)
                       VALUES (%s, %s, 'researcher', 'pending')
                       RETURNING id""",
                    (email, password_hash),
                ).fetchone()
                _audit(cursor, row["id"], "account.registration_submitted",
                       row["id"], {"role": "researcher", "status": "pending"})
    except psycopg.errors.UniqueViolation as exc:
        raise HTTPException(status_code=409, detail="An account with this email already exists") from exc
    return {"status": "pending_approval",
            "message": "Your researcher account is awaiting administrator approval."}


@router.post("/auth/login")
def login(payload: LoginInput) -> dict[str, Any]:
    email = _normal_email(str(payload.email))
    retry_after = _consume_rate_limit(
        "login", email, limit=LOGIN_RATE_LIMIT,
        window_seconds=LOGIN_RATE_WINDOW_SECONDS,
        cooldown_seconds=LOGIN_RATE_COOLDOWN_SECONDS,
    )
    if retry_after is not None:
        _raise_rate_limited(retry_after)
    with _connect() as connection:
        user = connection.execute(
            "SELECT id, email, password_hash, role, account_status FROM users WHERE lower(email) = %s",
            (email,),
        ).fetchone()
        # Verify a dummy hash on unknown accounts to reduce timing-based enumeration.
        if user is None:
            password_hasher.hash("not-a-real-user-password")
            raise HTTPException(status_code=401, detail="Invalid credentials or inactive account")
        if not password_hasher.verify(payload.password, user["password_hash"]):
            raise HTTPException(status_code=401, detail="Invalid credentials or inactive account")
        if user["account_status"] != "active":
            raise HTTPException(status_code=401, detail="Invalid credentials or inactive account")
        token = _issue_session(connection, user["id"])
        with connection.cursor() as cursor:
            _audit(cursor, user["id"], "auth.session_created", user["id"],
                   {"role": user["role"], "expires_in_minutes": SESSION_MINUTES})
            _clear_rate_limit(connection, "login", email)
    return {"access_token": token, "token_type": "bearer",
            "expires_in": SESSION_MINUTES * 60,
            "user": {"id": user["id"], "email": user["email"], "role": user["role"]}}


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(user: dict[str, Any] = Depends(current_user),
           credentials: HTTPAuthorizationCredentials = Depends(bearer)):
    with _connect() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """UPDATE auth_sessions SET revoked_at = NOW()
                   WHERE token_hash = %s AND user_id = %s AND revoked_at IS NULL""",
                (_hash_token(credentials.credentials), user["id"]),
            )
            _audit(cursor, user["id"], "auth.session_revoked", user["id"], {})
    return None


@router.get("/auth/me")
def me(user: dict[str, Any] = Depends(current_user)) -> dict[str, Any]:
    return user


@router.post("/auth/accept-invitation", status_code=status.HTTP_201_CREATED)
def accept_invitation(payload: AcceptInvitationInput) -> dict[str, Any]:
    _validate_password(payload.password)
    token_hash = _hash_token(payload.token)
    try:
        with _connect() as connection:
            with connection.cursor() as cursor:
                invitation = cursor.execute(
                    """SELECT id, email, role FROM user_invitations
                       WHERE token_hash = %s AND accepted_at IS NULL
                         AND expires_at > NOW()
                       FOR UPDATE""",
                    (token_hash,),
                ).fetchone()
                if invitation is None:
                    raise HTTPException(status_code=400, detail="Invitation is invalid or expired")
                user = cursor.execute(
                    """INSERT INTO users
                       (email, password_hash, role, account_status, email_verified_at)
                       VALUES (%s, %s, %s, 'active', NOW())
                       RETURNING id, email, role""",
                    (invitation["email"], password_hasher.hash(payload.password),
                     invitation["role"]),
                ).fetchone()
                cursor.execute(
                    """UPDATE user_invitations
                       SET accepted_at = NOW(), accepted_user_id = %s WHERE id = %s""",
                    (user["id"], invitation["id"]),
                )
                _audit(cursor, user["id"], "account.invitation_accepted", user["id"],
                       {"role": user["role"], "invitation_id": invitation["id"]})
    except psycopg.errors.UniqueViolation as exc:
        raise HTTPException(status_code=409, detail="An account with this email already exists") from exc
    return {"status": "active", "user": dict(user)}


@router.post("/admin/invitations", status_code=status.HTTP_201_CREATED)
def create_invitation(payload: InvitationInput,
                      admin: dict[str, Any] = Depends(require_roles("admin"))) -> dict[str, Any]:
    token = secrets.token_urlsafe(48)
    email = _normal_email(str(payload.email))
    with _connect() as connection:
        with connection.cursor() as cursor:
            row = cursor.execute(
                """INSERT INTO user_invitations
                   (email, role, token_hash, invited_by, expires_at)
                   VALUES (%s, %s, %s, %s, NOW() + (%s * INTERVAL '1 hour'))
                   RETURNING id, email, role, expires_at""",
                (email, payload.role, _hash_token(token), admin["id"],
                 payload.expires_in_hours),
            ).fetchone()
            _audit(cursor, admin["id"], "admin.invitation_created", None,
                   {"invitation_id": row["id"], "email": email, "role": payload.role,
                    "expires_at": row["expires_at"].isoformat()})
    return {"id": row["id"], "email": row["email"], "role": row["role"],
            "expires_at": row["expires_at"], "invitation_token": token,
            "delivery": "manual; share securely with the invited person"}


@router.get("/admin/users")
def list_users(limit: int = Query(default=50, ge=1, le=100),
               offset: int = Query(default=0, ge=0),
               admin: dict[str, Any] = Depends(require_roles("admin"))) -> list[dict[str, Any]]:
    with _connect() as connection:
        rows = connection.execute(
            """SELECT id, email, role, account_status, email_verified_at,
                      created_at, updated_at
               FROM users ORDER BY created_at DESC, id DESC LIMIT %s OFFSET %s""",
            (limit, offset),
        ).fetchall()
    return [dict(row) for row in rows]


@router.patch("/admin/users/{user_id}/status")
def update_account_status(user_id: int, payload: AccountStatusInput,
                          admin: dict[str, Any] = Depends(require_roles("admin"))) -> dict[str, Any]:
    if user_id == admin["id"]:
        raise HTTPException(status_code=409, detail="Administrators cannot change their own account status")
    with _connect() as connection:
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_xact_lock(424242, 1)")
            target = cursor.execute(
                "SELECT id, role, account_status FROM users WHERE id = %s FOR UPDATE",
                (user_id,),
            ).fetchone()
            if target is None:
                raise HTTPException(status_code=404, detail="Account not found")
            if target["role"] == "admin" and payload.account_status != "active":
                admins = cursor.execute(
                    "SELECT count(*) AS total FROM users WHERE role = 'admin' AND account_status = 'active'"
                ).fetchone()["total"]
                if admins <= 1:
                    raise HTTPException(status_code=409, detail="Cannot suspend the last active administrator")
            updated = cursor.execute(
                """UPDATE users SET account_status = %s, updated_at = NOW()
                   WHERE id = %s
                   RETURNING id, email, role, account_status, updated_at""",
                (payload.account_status, user_id),
            ).fetchone()
            if payload.account_status == "suspended":
                cursor.execute(
                    """UPDATE auth_sessions SET revoked_at = NOW()
                       WHERE user_id = %s AND revoked_at IS NULL""",
                    (user_id,),
                )
            _audit(cursor, admin["id"], "admin.account_status_changed", user_id,
                   {"from": target["account_status"], "to": payload.account_status})
    return dict(updated)


@router.get("/admin/audit-events")
def list_audit_events(limit: int = Query(default=50, ge=1, le=100),
                      offset: int = Query(default=0, ge=0),
                      admin: dict[str, Any] = Depends(require_roles("admin"))) -> list[dict[str, Any]]:
    with _connect() as connection:
        rows = connection.execute(
            """SELECT id, actor_user_id, event_type, target_user_id, details, created_at
               FROM audit_events ORDER BY created_at DESC, id DESC LIMIT %s OFFSET %s""",
            (limit, offset),
        ).fetchall()
    return [dict(row) for row in rows]
