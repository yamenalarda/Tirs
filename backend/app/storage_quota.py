"""Conservative Backblaze B2 quota guard.

All counters are updated inside the caller's PostgreSQL transaction. The
monthly egress ceiling is twice the lowest B2 object-byte total observed in
that month, below Backblaze's published 3x free-egress allowance. Storage is
hard-capped at 8 GiB, leaving headroom under the advertised 10 GB free tier.
"""
from __future__ import annotations

from datetime import date

from fastapi import HTTPException

B2_STORAGE_LIMIT_BYTES = 8 * 1024**3
B2_EGRESS_MULTIPLIER = 2
_ADVISORY_LOCK_KEY = 140014


def _lock(cursor) -> None:
    cursor.execute("SELECT pg_advisory_xact_lock(%s)", (_ADVISORY_LOCK_KEY,))


def _month_start() -> date:
    return date.today().replace(day=1)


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
    month = _month_start()
    current = _stored_bytes(cursor)
    cursor.execute(
        """INSERT INTO storage_quota_monthly (month_start, min_stored_bytes)
           VALUES (%s, %s)
           ON CONFLICT (month_start) DO UPDATE
             SET min_stored_bytes = LEAST(storage_quota_monthly.min_stored_bytes,
                                           EXCLUDED.min_stored_bytes),
                 updated_at = NOW()""",
        (month, current),
    )


def reserve_egress(cursor, response_bytes: int) -> None:
    """Reserve bytes before a B2 read; failed reads remain charged conservatively."""
    _lock(cursor)
    month = _month_start()
    current = _stored_bytes(cursor)
    cursor.execute(
        """INSERT INTO storage_quota_monthly (month_start, min_stored_bytes)
           VALUES (%s, %s)
           ON CONFLICT (month_start) DO UPDATE
             SET min_stored_bytes = LEAST(storage_quota_monthly.min_stored_bytes,
                                           EXCLUDED.min_stored_bytes),
                 updated_at = NOW()""",
        (month, current),
    )
    row = cursor.execute(
        """SELECT min_stored_bytes, egress_bytes
           FROM storage_quota_monthly WHERE month_start = %s FOR UPDATE""",
        (month,),
    ).fetchone()
    limit = int(row["min_stored_bytes"]) * B2_EGRESS_MULTIPLIER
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
