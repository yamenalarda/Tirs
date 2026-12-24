import pytest

from app.htr_storage import export_root, purge_export, resolve_export_key


def test_htr_export_paths_are_confined_to_private_root(tmp_path, monkeypatch):
    monkeypatch.setenv("TIRS_HTR_EXPORT_ROOT", str(tmp_path / "private-htr"))
    root = export_root()
    assert resolve_export_key("dataset-42") == root / "dataset-42"
    with pytest.raises(ValueError):
        resolve_export_key("../outside")
    with pytest.raises(ValueError):
        resolve_export_key(str(tmp_path / "outside"))


def test_revocation_purge_removes_only_the_selected_export(tmp_path, monkeypatch):
    monkeypatch.setenv("TIRS_HTR_EXPORT_ROOT", str(tmp_path / "private-htr"))
    root = export_root()
    first = root / "dataset-1"
    second = root / "dataset-2"
    first.mkdir()
    second.mkdir()
    (first / "manifest.json").write_text("fixture", encoding="utf-8")
    (second / "manifest.json").write_text("fixture", encoding="utf-8")

    purge_export("dataset-1")

    assert not first.exists()
    assert second.exists()
