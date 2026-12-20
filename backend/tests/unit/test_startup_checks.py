"""Unit tests for startup configuration guards (Phase 0)."""
from __future__ import annotations

import pytest

from app.core.config import Settings
from app.core.startup_checks import (
    DEFAULT_ADMIN_PASSWORD,
    DEFAULT_MINIO_SECRET,
    DEFAULT_MINIO_USER,
    DEFAULT_SECRET_KEY,
    validate_runtime_configuration,
)


def _settings(**overrides) -> Settings:
    base = dict(
        debug=False,
        testing=False,
        allow_insecure_defaults=False,
        secret_key="prod-secret-key-not-default",
        admin_password="prod-admin-password",
        minio_access_key="prod-minio-user",
        minio_secret_key="prod-minio-secret",
        cors_origins="https://hub.example.com",
        edition="community",
        license_enforcement=False,
        # Isolate from a developer .env that may define POSTGRES_PASSWORD.
        postgres_password="",
    )
    base.update(overrides)
    return Settings(**base)


def test_default_secret_key_refused():
    s = _settings(secret_key=DEFAULT_SECRET_KEY)
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        validate_runtime_configuration(s)


def test_default_admin_password_refused():
    s = _settings(admin_password=DEFAULT_ADMIN_PASSWORD)
    with pytest.raises(RuntimeError, match="ADMIN_PASSWORD"):
        validate_runtime_configuration(s)


def test_default_minio_credentials_refused():
    s = _settings(
        minio_access_key=DEFAULT_MINIO_USER,
        minio_secret_key=DEFAULT_MINIO_SECRET,
    )
    with pytest.raises(RuntimeError) as ei:
        validate_runtime_configuration(s)
    msg = str(ei.value)
    assert "MINIO_ACCESS_KEY" in msg
    assert "MINIO_SECRET_KEY" in msg


def test_multiple_defaults_named_once():
    s = _settings(
        secret_key=DEFAULT_SECRET_KEY,
        admin_password=DEFAULT_ADMIN_PASSWORD,
        minio_access_key=DEFAULT_MINIO_USER,
        minio_secret_key=DEFAULT_MINIO_SECRET,
    )
    with pytest.raises(RuntimeError) as ei:
        validate_runtime_configuration(s)
    msg = str(ei.value)
    for name in ("SECRET_KEY", "ADMIN_PASSWORD", "MINIO_ACCESS_KEY", "MINIO_SECRET_KEY"):
        assert name in msg


def test_defaults_with_debug_true_warns(caplog):
    s = _settings(debug=True, secret_key=DEFAULT_SECRET_KEY)
    validate_runtime_configuration(s)
    assert any("Insecure configuration allowed" in r.message for r in caplog.records)


def test_allow_insecure_defaults_escape_hatch(caplog):
    s = _settings(allow_insecure_defaults=True, secret_key=DEFAULT_SECRET_KEY)
    validate_runtime_configuration(s)
    assert any("ALLOW_INSECURE_DEFAULTS" in r.message or "allow_insecure_defaults" in r.message.lower() or "Insecure configuration allowed" in r.message for r in caplog.records)


def test_wildcard_cors_with_credentials_refused():
    s = _settings(cors_origins="*")
    with pytest.raises(RuntimeError, match="CORS_ORIGINS"):
        validate_runtime_configuration(s, allow_credentials=True)


def test_enterprise_enforcement_without_license_refused():
    s = _settings(
        edition="enterprise",
        license_enforcement=True,
        license_key=None,
        license_jwt_secret=None,
    )
    with pytest.raises(RuntimeError, match="LICENSE_KEY"):
        validate_runtime_configuration(s)


def test_all_values_correct_passes_silently():
    validate_runtime_configuration(_settings())


def test_cors_credentials_disabled_allows_wildcard():
    s = _settings(cors_origins="*")
    validate_runtime_configuration(s, allow_credentials=False)


def test_license_invalid_jwt_refused():
    from jose import jwt

    secret = "unit-test-license-secret"
    # Wrong secret → JWTError → LICENSE_KEY offender
    bad = jwt.encode({"sub": "x"}, "other-secret", algorithm="HS256")
    s = _settings(
        edition="enterprise",
        license_enforcement=True,
        license_key=bad,
        license_jwt_secret=secret,
    )
    with pytest.raises(RuntimeError, match="LICENSE_KEY"):
        validate_runtime_configuration(s)


def test_license_valid_jwt_passes():
    from jose import jwt

    secret = "unit-test-license-secret"
    good = jwt.encode({"sub": "licensed"}, secret, algorithm="HS256")
    s = _settings(
        edition="enterprise",
        license_enforcement=True,
        license_key=good,
        license_jwt_secret=secret,
        secret_key="prod-secret-key-not-default",
        admin_password="prod-admin-password",
        minio_access_key="prod-minio-user",
        minio_secret_key="prod-minio-secret",
    )
    validate_runtime_configuration(s)


def test_enterprise_without_enforcement_skips_license():
    s = _settings(edition="enterprise", license_enforcement=False, license_key=None)
    validate_runtime_configuration(s)


def test_testing_flag_warns_instead_of_raising(caplog):
    s = _settings(testing=True, secret_key=DEFAULT_SECRET_KEY)
    validate_runtime_configuration(s)
    assert any("Insecure configuration allowed" in r.message for r in caplog.records)


# --- Phase C2/C4: demo mode and CHANGE_ME hard checks ---


def test_demo_mode_missing_email_refused():
    from app.core.startup_checks import collect_demo_offenders

    s = _settings(demo_mode=True, demo_email=None, demo_password="demo-pass")
    assert "DEMO_EMAIL" in collect_demo_offenders(s)
    with pytest.raises(RuntimeError, match="DEMO_EMAIL"):
        validate_runtime_configuration(s)


def test_demo_mode_missing_password_refused():
    from app.core.startup_checks import collect_demo_offenders

    s = _settings(demo_mode=True, demo_email="demo@localhost", demo_password=None)
    assert "DEMO_PASSWORD" in collect_demo_offenders(s)
    with pytest.raises(RuntimeError, match="DEMO_PASSWORD"):
        validate_runtime_configuration(s)


def test_demo_email_equals_admin_refused():
    from app.core.startup_checks import collect_demo_offenders

    s = _settings(
        demo_mode=True,
        admin_email="Admin@LocalHost",
        demo_email="admin@localhost",
        demo_password="demo-pass",
    )
    assert "DEMO_EMAIL" in collect_demo_offenders(s)
    with pytest.raises(RuntimeError, match="DEMO_EMAIL"):
        validate_runtime_configuration(s)


def test_demo_mode_correct_configuration_passes():
    from app.core.startup_checks import collect_demo_offenders

    s = _settings(
        demo_mode=True,
        admin_email="admin@localhost",
        demo_email="demo@localhost",
        demo_password="demo-pass",
    )
    assert collect_demo_offenders(s) == []
    validate_runtime_configuration(s)


def test_demo_mode_off_ignores_missing_demo_fields():
    from app.core.startup_checks import collect_demo_offenders

    s = _settings(demo_mode=False, demo_email=None, demo_password=None)
    assert collect_demo_offenders(s) == []
    validate_runtime_configuration(s)


def test_demo_offenders_honour_escape_hatches(caplog):
    s = _settings(
        demo_mode=True,
        demo_email=None,
        demo_password=None,
        allow_insecure_defaults=True,
    )
    validate_runtime_configuration(s)
    assert any("Insecure configuration allowed" in r.message for r in caplog.records)


@pytest.mark.parametrize(
    ("field", "expected"),
    [
        ("secret_key", "SECRET_KEY"),
        ("admin_password", "ADMIN_PASSWORD"),
        ("minio_access_key", "MINIO_ACCESS_KEY"),
        ("minio_secret_key", "MINIO_SECRET_KEY"),
        ("postgres_password", "POSTGRES_PASSWORD"),
    ],
)
def test_each_placeholder_secret_is_refused(field, expected):
    from app.core.startup_checks import collect_placeholder_secrets

    s = _settings(**{field: "cHaNgE_Me-individual-placeholder"})
    assert expected in collect_placeholder_secrets(s)
    with pytest.raises(RuntimeError, match=expected):
        validate_runtime_configuration(s)


def test_multiple_placeholder_secrets_are_refused_together():
    s = _settings(
        secret_key="CHANGE_ME-use-openssl-rand-hex-32-example",
        admin_password="CHANGE_ME-admin-bootstrap-password",
    )
    with pytest.raises(RuntimeError) as ei:
        validate_runtime_configuration(s)
    message = str(ei.value)
    assert "SECRET_KEY" in message
    assert "ADMIN_PASSWORD" in message


@pytest.mark.parametrize(
    "escape_hatch",
    ["debug", "allow_insecure_defaults", "testing"],
)
def test_placeholder_secrets_honour_existing_escape_hatches(escape_hatch, caplog):
    s = _settings(
        secret_key="CHANGE_ME-local-only",
        **{escape_hatch: True},
    )
    validate_runtime_configuration(s)
    assert any(
        "Insecure configuration allowed" in record.message
        and "SECRET_KEY" in record.message
        for record in caplog.records
    )


def test_placeholder_secrets_clean_set_reports_nothing():
    from app.core.startup_checks import collect_placeholder_secrets

    s = _settings()
    assert collect_placeholder_secrets(s) == []


def test_placeholder_postgres_password_from_database_url():
    from app.core.startup_checks import collect_placeholder_secrets

    s = _settings(
        database_url="postgresql+asyncpg://aihub:CHANGE_ME-db-pass@db:5432/aihub",
    )
    assert "POSTGRES_PASSWORD" in collect_placeholder_secrets(s)
    with pytest.raises(RuntimeError, match="POSTGRES_PASSWORD"):
        validate_runtime_configuration(s)


def test_demo_email_equals_admin_with_whitespace_and_case():
    """Surrounding whitespace must not bypass the DEMO_EMAIL == ADMIN_EMAIL check."""
    from app.core.startup_checks import collect_demo_offenders

    s = _settings(
        demo_mode=True,
        admin_email="  Admin@LocalHost  ",
        demo_email="\tadmin@localhost\n",
        demo_password="demo-pass",
    )
    assert "DEMO_EMAIL" in collect_demo_offenders(s)
    with pytest.raises(RuntimeError, match="DEMO_EMAIL"):
        validate_runtime_configuration(s)


def test_demo_email_whitespace_only_treated_as_missing():
    from app.core.startup_checks import collect_demo_offenders

    s = _settings(demo_mode=True, demo_email="   ", demo_password="demo-pass")
    assert "DEMO_EMAIL" in collect_demo_offenders(s)
    with pytest.raises(RuntimeError, match="DEMO_EMAIL"):
        validate_runtime_configuration(s)


# --- S4: demo_credentials publication refuses production-shaped deployments ---


def test_deployment_looks_like_production_on_public_frontend():
    from app.core.startup_checks import deployment_looks_like_production

    s = _settings(
        frontend_base_url="https://hub.example.com",
        api_public_url="http://localhost:9001",
    )
    assert deployment_looks_like_production(s) is True


def test_deployment_looks_like_development_on_loopback():
    from app.core.startup_checks import deployment_looks_like_production

    s = _settings(
        frontend_base_url="http://localhost:9000",
        api_public_url="http://127.0.0.1:9001",
        edition="enterprise",
    )
    assert deployment_looks_like_production(s) is False


def test_demo_credentials_refused_when_production_shaped():
    from app.core.startup_checks import demo_credentials_for_public_edition

    s = _settings(
        demo_mode=True,
        demo_email="demo@localhost",
        demo_password="demo-pass-visible-if-leaked",
        frontend_base_url="https://hub.example.com",
        api_public_url="https://api.hub.example.com",
        edition="community",
    )
    assert demo_credentials_for_public_edition(s) is None


def test_demo_credentials_published_when_development_shaped():
    from app.core.startup_checks import demo_credentials_for_public_edition

    s = _settings(
        demo_mode=True,
        demo_email="demo@localhost",
        demo_password="demo-pass",
        frontend_base_url="http://localhost:9000",
        api_public_url="http://localhost:9001",
        edition="enterprise",
    )
    assert demo_credentials_for_public_edition(s) == {
        "email": "demo@localhost",
        "password": "demo-pass",
    }


def test_demo_credentials_null_when_demo_mode_off():
    from app.core.startup_checks import demo_credentials_for_public_edition

    s = _settings(
        demo_mode=False,
        demo_email="demo@localhost",
        demo_password="demo-pass",
        frontend_base_url="http://localhost:9000",
    )
    assert demo_credentials_for_public_edition(s) is None


def test_startup_warns_when_demo_mode_publishes(caplog):
    import logging

    from app.core.startup_checks import warn_demo_credentials_publication

    s = _settings(
        demo_mode=True,
        demo_email="demo@localhost",
        demo_password="demo-pass",
        frontend_base_url="http://localhost:9000",
        api_public_url="http://localhost:9001",
    )
    with caplog.at_level(logging.WARNING, logger="app.core.startup_checks"):
        warn_demo_credentials_publication(s)
    assert any(
        "DEMO_MODE is enabled" in r.message and "ARE published" in r.message
        for r in caplog.records
    )


def test_startup_warns_when_demo_mode_refused_on_production(caplog):
    import logging

    from app.core.startup_checks import warn_demo_credentials_publication

    s = _settings(
        demo_mode=True,
        demo_email="demo@localhost",
        demo_password="demo-pass",
        frontend_base_url="https://hub.example.com",
        api_public_url="https://api.hub.example.com",
    )
    with caplog.at_level(logging.WARNING, logger="app.core.startup_checks"):
        warn_demo_credentials_publication(s)
    assert any(
        "DEMO_MODE is enabled" in r.message and "will NOT be published" in r.message
        for r in caplog.records
    )


def test_validate_runtime_logs_demo_warning_even_when_config_clean(caplog):
    import logging

    s = _settings(
        demo_mode=True,
        demo_email="demo@localhost",
        demo_password="demo-pass",
        admin_email="admin@localhost",
        frontend_base_url="http://localhost:9000",
        api_public_url="http://localhost:9001",
        testing=True,
    )
    with caplog.at_level(logging.WARNING, logger="app.core.startup_checks"):
        validate_runtime_configuration(s)
    assert any("DEMO_MODE is enabled" in r.message for r in caplog.records)

