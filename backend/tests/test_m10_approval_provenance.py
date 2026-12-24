from app.htr_provenance import approval_snapshot_sha256


def _revision():
    return {
        "id": 41,
        "revision_number": 3,
        "text_syriac": "ܫܠܡܐ",
        "page_id": 12,
        "image_sha256": "a" * 64,
        "license_id": 7,
        "transcription_license_id": 8,
        "baseline": [[0, 10], [100, 10]],
        "polygon": [[0, 0], [100, 0], [100, 20], [0, 20]],
    }


def test_approval_snapshot_digest_is_deterministic():
    revision = _revision()
    assert approval_snapshot_sha256(revision) == approval_snapshot_sha256(dict(revision))


def test_approval_snapshot_digest_binds_exact_syrian_text():
    revision = _revision()
    original = approval_snapshot_sha256(revision)
    revision["text_syriac"] = "ܫܠܡܐ "
    assert approval_snapshot_sha256(revision) != original


def test_approval_snapshot_digest_binds_reviewed_geometry():
    revision = _revision()
    original = approval_snapshot_sha256(revision)
    revision["polygon"] = [[0, 0], [101, 0], [101, 20], [0, 20]]
    assert approval_snapshot_sha256(revision) != original


def test_approval_snapshot_digest_binds_image_and_both_license_records():
    revision = _revision()
    original = approval_snapshot_sha256(revision)
    revision["image_sha256"] = "b" * 64
    assert approval_snapshot_sha256(revision) != original
    revision = _revision()
    revision["transcription_license_id"] = 99
    assert approval_snapshot_sha256(revision) != original



def test_approval_snapshot_digest_accepts_json_text_for_geometry():
    revision = _revision()
    list_digest = approval_snapshot_sha256(revision)
    revision["baseline"] = "[[0, 10], [100, 10]]"
    revision["polygon"] = "[[0, 0], [100, 0], [100, 20], [0, 20]]"
    assert approval_snapshot_sha256(revision) == list_digest
