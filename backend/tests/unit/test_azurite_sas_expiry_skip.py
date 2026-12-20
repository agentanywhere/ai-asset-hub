"""Prove ``skip_azurite_sas_expiry_relaxed`` can fire (not dead prose).

The matrix run of 12 August saw Azurite refuse an expired SAS (403), so the
skip never executed. Inject the detecting condition (HTTP 200 on Azure) and
assert the named skip raises.
"""

from __future__ import annotations

import pytest

from app.core.storage.azure_blob import AzureBlobBackend
from app.core.storage.s3 import S3Backend
from tests.helpers.azurite_sas_expiry import (
    SKIP_AZURITE_SAS_EXPIRY_RELAXED,
    maybe_skip_azurite_sas_expiry_relaxed,
)


class TestAzuriteSasExpiryRelaxedSkipGuard:
    def test_fires_when_expired_sas_is_accepted(self) -> None:
        """Inject status 200 — the condition the guard exists to detect."""
        backend = AzureBlobBackend(
            container="c",
            account_name="a",
            account_key="k",
        )
        with pytest.raises(pytest.skip.Exception) as ei:
            maybe_skip_azurite_sas_expiry_relaxed(backend, 200)
        msg = str(ei.value)
        assert "skip_azurite_sas_expiry_relaxed" in msg
        assert msg == SKIP_AZURITE_SAS_EXPIRY_RELAXED or SKIP_AZURITE_SAS_EXPIRY_RELAXED in msg

    def test_does_not_fire_when_azure_refuses(self) -> None:
        backend = AzureBlobBackend(
            container="c",
            account_name="a",
            account_key="k",
        )
        maybe_skip_azurite_sas_expiry_relaxed(backend, 403)

    def test_does_not_fire_for_s3(self) -> None:
        maybe_skip_azurite_sas_expiry_relaxed(S3Backend(), 200)
