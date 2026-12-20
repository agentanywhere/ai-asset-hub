"""Guard the public response-schema contract across all seven asset types."""
from __future__ import annotations

import pytest
from app.schemas.applications_schema import ApplicationRead, ApplicationVersionRead
from app.schemas.artifacts_schema import ArtifactRead, ArtifactVersionRead
from app.schemas.datasets_schema import DatasetRead, DatasetVersionRead
from app.schemas.models_schema import ModelRead, ModelVersionRead
from app.schemas.module_hub_schema import ModuleRead, ModuleVersionRead
from app.schemas.prompts_schema import PromptRead, PromptVersionRead
from app.schemas.tools_schema import ToolRead, ToolVersionRead

pytestmark = pytest.mark.integration

ASSET_READ_SCHEMAS = [
    pytest.param(ModelRead, id="model"),
    pytest.param(DatasetRead, id="dataset"),
    pytest.param(PromptRead, id="prompt"),
    pytest.param(ApplicationRead, id="application"),
    pytest.param(ToolRead, id="tool"),
    pytest.param(ArtifactRead, id="artifact"),
    pytest.param(ModuleRead, id="module"),
]

VERSION_READ_SCHEMAS = [
    pytest.param(ModelVersionRead, id="model"),
    pytest.param(DatasetVersionRead, id="dataset"),
    pytest.param(PromptVersionRead, id="prompt"),
    pytest.param(ApplicationVersionRead, id="application"),
    pytest.param(ToolVersionRead, id="tool"),
    pytest.param(ArtifactVersionRead, id="artifact"),
    pytest.param(ModuleVersionRead, id="module"),
]

REQUIRED_ASSET_FIELDS = {
    "archived_at",
    "archived_by_user_id",
    "archive_reason",
    "approval_status",
}
REQUIRED_VERSION_FIELDS = {"content_kind", "lifecycle_status"}


@pytest.mark.parametrize("schema", ASSET_READ_SCHEMAS)
def test_asset_read_schema_exposes_governance_fields(schema):
    missing = REQUIRED_ASSET_FIELDS - schema.model_fields.keys()
    assert not missing, f"{schema.__name__} is missing {sorted(missing)}"


@pytest.mark.parametrize("schema", VERSION_READ_SCHEMAS)
def test_version_read_schema_exposes_content_and_lifecycle_fields(schema):
    missing = REQUIRED_VERSION_FIELDS - schema.model_fields.keys()
    assert not missing, f"{schema.__name__} is missing {sorted(missing)}"
