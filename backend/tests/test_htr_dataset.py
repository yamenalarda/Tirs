"""Dataset split assignment invariants for HTR snapshots."""
from app.htr import _assign_manuscript_splits


def test_manuscript_split_assignment_is_deterministic_and_complete():
    manuscript_ids = [91, 12, 74, 33, 58, 101, 4, 82, 19, 44]
    first = _assign_manuscript_splits(manuscript_ids)
    second = _assign_manuscript_splits(list(reversed(manuscript_ids)))
    assert first == second
    assert set(first) == set(manuscript_ids)
    assert set(first.values()) == {"train", "validation", "test"}


def test_three_manuscripts_always_populate_each_split():
    result = _assign_manuscript_splits([3, 1, 2])
    assert sorted(result.values()) == ["test", "train", "validation"]


def test_manuscript_split_assignment_rejects_fewer_than_three_manuscripts():
    try:
        _assign_manuscript_splits([1, 2, 2])
    except ValueError as error:
        assert "three distinct manuscripts" in str(error)
    else:
        raise AssertionError("Expected split assignment to reject fewer than three manuscripts")
