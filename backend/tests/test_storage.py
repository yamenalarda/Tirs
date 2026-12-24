import pytest

from app.storage import get_storage_backend


def test_disabled_storage_backend_fails_closed() -> None:
    storage = get_storage_backend("disabled")

    with pytest.raises(RuntimeError, match="not been configured"):
        storage.put(b"not-a-real-image", ".png")

    with pytest.raises(RuntimeError, match="not been configured"):
        storage.read("manuscripts/missing.png")

    with pytest.raises(RuntimeError, match="not been configured"):
        storage.delete("manuscripts/missing.png")
