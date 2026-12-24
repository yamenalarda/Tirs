from datetime import datetime, timezone

import pytest
from fastapi import HTTPException

from app import storage_quota


class FakeCursor:
    def __init__(self, *, stored_bytes=0, quota_row=None):
        self.stored_bytes = stored_bytes
        self.quota_row = quota_row or {
            "min_stored_bytes": 0,
            "first_nonzero_at": None,
            "egress_bytes": 0,
        }
        self.statements = []
        self._row = None

    def execute(self, query, params=None):
        self.statements.append((query, params))
        if "SELECT COALESCE(SUM(image_bytes)" in query:
            self._row = {"total": self.stored_bytes}
        elif "SELECT min_stored_bytes, first_nonzero_at, egress_bytes" in query:
            self._row = self.quota_row
        else:
            self._row = None
        return self

    def fetchone(self):
        return self._row


def test_upload_capacity_allows_upload_below_hard_cap():
    cursor = FakeCursor(stored_bytes=100)

    storage_quota.check_upload_capacity(cursor, 200)

    assert any("pg_advisory_xact_lock" in query for query, _ in cursor.statements)


def test_upload_capacity_rejects_upload_that_exceeds_hard_cap():
    cursor = FakeCursor(stored_bytes=storage_quota.B2_STORAGE_LIMIT_BYTES - 10)

    with pytest.raises(HTTPException) as error:
        storage_quota.check_upload_capacity(cursor, 11)

    assert error.value.status_code == 413


def test_reserve_egress_rejects_bytes_over_monthly_allowance(monkeypatch):
    now = datetime(2026, 12, 24, tzinfo=timezone.utc)
    first_stored = datetime(2026, 12, 1, tzinfo=timezone.utc)
    monkeypatch.setattr(storage_quota, "_now", lambda: now)
    cursor = FakeCursor(
        stored_bytes=10 * 1024 * 1024,
        quota_row={
            "min_stored_bytes": 10 * 1024 * 1024,
            "first_nonzero_at": first_stored,
            "egress_bytes": 0,
        },
    )

    with pytest.raises(HTTPException) as error:
        storage_quota.reserve_egress(cursor, 100 * 1024 * 1024)

    assert error.value.status_code == 429
    assert not any("SET egress_bytes = egress_bytes +" in query for query, _ in cursor.statements)


def test_reserve_egress_records_allowed_response_bytes(monkeypatch):
    now = datetime(2026, 12, 24, tzinfo=timezone.utc)
    first_stored = datetime(2026, 12, 1, tzinfo=timezone.utc)
    monkeypatch.setattr(storage_quota, "_now", lambda: now)
    cursor = FakeCursor(
        stored_bytes=10 * 1024 * 1024,
        quota_row={
            "min_stored_bytes": 10 * 1024 * 1024,
            "first_nonzero_at": first_stored,
            "egress_bytes": 0,
        },
    )

    storage_quota.reserve_egress(cursor, 1)

    assert any("SET egress_bytes = egress_bytes +" in query for query, _ in cursor.statements)
