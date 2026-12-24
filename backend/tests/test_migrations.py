from app import migrations


def test_migrations_prefer_direct_database_url(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://pooled.example/db")
    monkeypatch.setenv("DIRECT_DATABASE_URL", "postgresql://direct.example/db")

    assert migrations._database_url() == "postgresql://direct.example/db"


def test_migrations_fall_back_to_database_url(monkeypatch):
    monkeypatch.delenv("DIRECT_DATABASE_URL", raising=False)
    monkeypatch.setenv("DATABASE_URL", "postgresql://local.example/db")

    assert migrations._database_url() == "postgresql://local.example/db"


def test_migrations_require_a_database_url(monkeypatch):
    monkeypatch.delenv("DIRECT_DATABASE_URL", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)

    try:
        migrations._database_url()
    except RuntimeError as exc:
        assert str(exc) == "DIRECT_DATABASE_URL or DATABASE_URL is not set"
    else:
        raise AssertionError("Expected missing database URL to fail")
