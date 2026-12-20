"""Product version setting (Phase U1)."""
from app.core.config import Settings


def test_app_version_defaults_to_dev_when_env_absent(monkeypatch):
    """Guard against a plausible-looking but wrong version on untagged boots."""
    monkeypatch.delenv("APP_VERSION", raising=False)
    fresh = Settings(_env_file=None)
    assert fresh.app_version == "dev"


def test_app_version_reads_environment(monkeypatch):
    monkeypatch.setenv("APP_VERSION", "v9.9.9-test")
    fresh = Settings(_env_file=None)
    assert fresh.app_version == "v9.9.9-test"
