"""Conservative Backblaze B2 quota guard.

The monthly egress ceiling is 2x a conservative lower bound for average
monthly stored bytes. Since uploads are append-only in the application, the
lower bound starts when the first object is stored and uses the lowest
observed byte total since then. The private bucket must not be modified
outside this API. Storage is hard-capped at 8 GiB.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
import calendar

from fastapi import HTTPException

B2_STORAGE_LIMIT_BYTES = 8 * 1024**3
B2_EGRESS_MULTIPLIER = 2
_ADVISORY_LOCK_KEY = 140014


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _month_start(now: datetime) -> date:
    return now.date().replace(day=1)


def _lock(cursor) -> None:
    cursor.execute("SELECT pg_advisory_xact_lock(%s)", (_ADVISORY_LOCK_KEY,))


def _stored_bytes(cursor) -> int:
    row = cursor.execute(
        """SELECT COALESCE(SUM(image_bytes), 0)::bigint AS total
           FROM manuscript_pages WHERE storage_backend = 'b2'"""
    ).fetchone()
    return int(row["total"])


def check_upload_capacity(cursor, incoming_bytes: int) -> None:
    """Reject before writing an object if aggregate storage would exceed 8 GiB."""
    _lock(cursor)
    current = _stored_bytes(cursor)
    if incoming_bytes < 1 or current + incoming_bytes > B2_STORAGE_LIMIT_BYTES:
        raise HTTPException(
            status_code=413,
            detail="Private storage quota reached; upload is paused to prevent paid usage.",
        )


def record_storage_snapshot(cursor) -> None:
    """Record the lowest observed stored-byte total for this calendar month."""
    _lock(cursor)
    now = _now()
    current = _stored_bytes(cursor)
    cursor.execute(
        """INSERT INTO storage_quota_monthly
             (month_start, min_stored_bytes, first_nonzero_at)
           VALUES (%s, %s, CASE WHEN %s > 0 THEN %s ELSE NULL END)
           ON CONFLICT (month_start) DO UPDATE
             SET min_stored_bytes = LEAST(storage_quota_monthly.min_stored_bytes,
                                           EXCLUDED.min_stored_bytes),
                 first_nonzero_at = COALESCE(storage_quota_monthly.first_nonzero_at,
                                              EXCLUDED.first_nonzero_at),
                 updated_at = NOW()""",
        (_month_start(now), current, current, now),
    )


def reserve_egress(cursor, response_bytes: int) -> None:
    """Reserve bytes before a B2 read; failed reads remain charged conservatively."""
    _lock(cursor)
    now = _now()
    month = _month_start(now)
    current = _stored_bytes(cursor)
    cursor.execute(
        """INSERT INTO storage_quota_monthly
             (month_start, min_stored_bytes, first_nonzero_at)
           VALUES (%s, %s, CASE WHEN %s > 0 THEN %s ELSE NULL END)
           ON CONFLICT (month_start) DO UPDATE
             SET min_stored_bytes = LEAST(storage_quota_monthly.min_stored_bytes,
                                           EXCLUDED.min_stored_bytes),
                 first_nonzero_at = COALESCE(storage_quota_monthly.first_nonzero_at,
                                              EXCLUDED.first_nonzero_at),
                 updated_at = NOW()""",
        (month, current, current, now),
    )
    row = cursor.execute(
        """SELECT min_stored_bytes, first_nonzero_at, egress_bytes
           FROM storage_quota_monthly WHERE month_start = %s FOR UPDATE""",
        (month,),
    ).fetchone()

    average_lower_bound = 0
    if row["first_nonzero_at"] is not None:
        month_days = calendar.monthrange(now.year, now.month)[1]
        month_seconds = month_days * 24 * 60 * 60
        elapsed_seconds = max(
            0.0, (now - row["first_nonzero_at"]).total_seconds()
        )
        average_lower_bound = int(
            int(row["min_stored_bytes"]) * min(1.0, elapsed_seconds / month_seconds)
        )

    limit = average_lower_bound * B2_EGRESS_MULTIPLIER
    if response_bytes < 1 or int(row["egress_bytes"]) + response_bytes > limit:
        raise HTTPException(
            status_code=429,
            detail="Monthly image delivery limit reached; delivery is paused to prevent paid egress.",
        )
    cursor.execute(
        """UPDATE storage_quota_monthly
           SET egress_bytes = egress_bytes + %s, updated_at = NOW()
           WHERE month_start = %s""",
        (response_bytes, month),
    )
