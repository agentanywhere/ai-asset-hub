"""Named skip for Azurite accepting expired SAS (matrix / real-Azure gap).

``skip_azurite_sas_expiry_relaxed`` must be injectable: a conditional that has
never fired is not a guard. Unit tests inject HTTP 200 to prove it raises.
"""

from __future__ import annotations

import pytest

from app.core.storage.azure_blob import AzureBlobBackend
from app.core.storage.base import StorageBackend

SKIP_AZURITE_SAS_EXPIRY_RELAXED = (
    "skip_azurite_sas_expiry_relaxed: Azurite does not reliably refuse "
    "expired SAS tokens. Expiry refusal must be proven against a real "
    "Azure Storage account (see backend/tests/integration/test_storage_backend_matrix.py)."
)


def maybe_skip_azurite_sas_expiry_relaxed(backend: StorageBackend, status_code: int) -> None:
    """Skip when Azurite accepts an expired SAS (status 200) instead of refusing it."""
    if status_code == 200 and isinstance(backend, AzureBlobBackend):
        pytest.skip(SKIP_AZURITE_SAS_EXPIRY_RELAXED)
