"""Unit tests for content_service attach paths (Phase 2)."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException

from app.core.content_service import (
    ContentConflictError,
    _org_kms,
    assert_purge_allowed,
    attach_endpoint,
    attach_external_uri,
    attach_inline,
    attach_uploaded,
    detach,
    new_pending_upload_token,
    purge_version_objects,
)


def _version(**kwargs):
    base = dict(
        id="vid-1",
        content_kind="none",
        storage_path=None,
        external_uri=None,
        artifact_id=None,
        inline_content=None,
        endpoint_url=None,
        checksum_sha256=None,
        checksum_verified_at=None,
        file_size=None,
        content_type=None,
        media_type=None,
    )
    base.update(kwargs)
    return SimpleNamespace(**base)


@pytest.mark.asyncio
async def test_org_kms_present_and_missing() -> None:
    db = AsyncMock()
    db.get = AsyncMock(
        side_effect=[
            SimpleNamespace(kms_key_reference="kms://org-key"),
            None,
        ]
    )

    assert await _org_kms(db, "org-1") == "kms://org-key"
    assert await _org_kms(db, "org-2") is None


@pytest.mark.asyncio
async def test_purge_uploaded_object_and_legal_hold() -> None:
    version = _version(content_kind="uploaded", storage_path="models/m1/blob")
    backend = MagicMock()
    with patch("app.core.content_service._backend_for_version", return_value=backend):
        await purge_version_objects(version)
    backend.remove_object.assert_called_once_with("models/m1/blob")

    with patch(
        "app.core.content_service.resource_has_active_legal_hold",
        new_callable=AsyncMock,
        return_value=True,
    ):
        with pytest.raises(HTTPException) as exc:
            await assert_purge_allowed(
                AsyncMock(),
                organization_id="org-1",
                resource_type="model",
                resource_id="model-1",
            )
    assert getattr(exc.value, "status_code", None) == 409


def test_new_pending_upload_token_is_uuid() -> None:
    import uuid

    assert str(uuid.UUID(new_pending_upload_token()))


@pytest.mark.asyncio
async def test_attach_inline_happy():
    v = _version()
    r = await attach_inline(v, "Hello {{x}}")
    assert r.content_kind == "inline"
    assert v.inline_content == "Hello {{x}}"
    assert v.content_kind == "inline"


@pytest.mark.asyncio
async def test_attach_rejects_without_replace():
    v = _version(content_kind="inline", inline_content="old")
    with pytest.raises(ContentConflictError):
        await attach_inline(v, "new")


@pytest.mark.asyncio
async def test_attach_replace_inline():
    v = _version(content_kind="inline", inline_content="old")
    await attach_inline(v, "new", replace=True)
    assert v.inline_content == "new"


@pytest.mark.asyncio
async def test_attach_external_uri_rejects_ssrf():
    v = _version()
    with pytest.raises(ValueError, match="metadata|private|blocked|loopback|link-local"):
        await attach_external_uri(
            v, "http://169.254.169.254/latest/meta-data/", asset_type="dataset"
        )


@pytest.mark.asyncio
async def test_attach_external_uri_s3_ok():
    v = _version()
    r = await attach_external_uri(v, "s3://bucket/path", asset_type="dataset")
    assert r.content_kind == "external_uri"
    assert v.external_uri == "s3://bucket/path"


@pytest.mark.asyncio
async def test_attach_endpoint_happy():
    v = _version()
    with patch("app.core.content_service.validate_outbound_url", return_value="https://svc/x"):
        r = await attach_endpoint(v, "https://svc/x", environment="staging")
    assert r.content_kind == "endpoint"
    assert v.endpoint_url == "https://svc/x"


@pytest.mark.asyncio
async def test_detach_clears_fields():
    v = _version(
        content_kind="inline",
        inline_content="x",
        checksum_sha256="abc",
        file_size=1,
    )
    await detach(v, delete_object=False)
    assert v.content_kind == "none"
    assert v.inline_content is None
    assert v.checksum_sha256 is None


@pytest.mark.asyncio
async def test_attach_uploaded_streams_and_checksums():
    v = _version()
    db = AsyncMock()
    payload = b"abc123checksum"
    stream = MagicMock()
    stream.read = MagicMock(side_effect=[payload, b""])
    upload = MagicMock()
    upload.file = stream
    upload.filename = "w.bin"
    upload.content_type = "application/octet-stream"
    upload.size = len(payload)
    backend = MagicMock()
    backend.put_object_streaming.return_value = (len(payload), "deadbeef")

    with (
        patch("app.core.content_service.ensure_storage_headroom", new_callable=AsyncMock) as headroom,
        patch("app.core.content_service._backend_for_version", return_value=backend),
        patch("app.core.content_service._org_kms", new_callable=AsyncMock, return_value=None),
    ):
        r = await attach_uploaded(
            db,
            v,
            upload,
            org_id="org-1",
            asset_type="model",
            asset_id="mid",
            content_length=len(payload),
        )
    assert r.content_kind == "uploaded"
    assert v.checksum_sha256 == "deadbeef"
    assert v.file_size == len(payload)
    headroom.assert_awaited()
    backend.put_object_streaming.assert_called_once()


@pytest.mark.asyncio
async def test_quota_replace_delta_uses_smaller_reserve():
    v = _version(content_kind="uploaded", storage_path="old/key", file_size=100)
    db = AsyncMock()
    upload = MagicMock()
    upload.file = MagicMock()
    upload.filename = "n.bin"
    upload.content_type = "application/octet-stream"
    upload.size = 120
    backend = MagicMock()
    backend.put_object_streaming.return_value = (120, "aa")

    with (
        patch("app.core.content_service.ensure_storage_headroom", new_callable=AsyncMock) as headroom,
        patch("app.core.content_service._backend_for_version", return_value=backend),
        patch("app.core.content_service._org_kms", new_callable=AsyncMock, return_value=None),
    ):
        await attach_uploaded(
            db,
            v,
            upload,
            org_id="org-1",
            asset_type="model",
            asset_id="mid",
            content_length=120,
            replace=True,
        )
    # First call reserves delta 20
    assert headroom.await_args_list[0].kwargs["delta_bytes"] == 20
    backend.remove_object.assert_called_once_with("old/key")


@pytest.mark.asyncio
async def test_upload_with_unknown_size_reconciles_quota_after_streaming():
    v = _version()
    db = AsyncMock()
    upload = MagicMock(spec=["file", "filename", "content_type"])
    upload.file = MagicMock()
    upload.filename = "unknown.bin"
    upload.content_type = "application/octet-stream"
    backend = MagicMock()
    backend.put_object_streaming.return_value = (37, "bb")

    with (
        patch("app.core.content_service.ensure_storage_headroom", new_callable=AsyncMock) as headroom,
        patch("app.core.content_service._backend_for_version", return_value=backend),
        patch("app.core.content_service._org_kms", new_callable=AsyncMock, return_value=None),
    ):
        await attach_uploaded(
            db,
            v,
            upload,
            org_id="org-1",
            asset_type="model",
            asset_id="mid",
        )

    headroom.assert_awaited_once_with(db, "org-1", delta_bytes=37)


@pytest.mark.asyncio
async def test_verify_endpoint_and_unknown_kind():
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, patch
    from app.core.content_service import verify

    db = AsyncMock()
    with patch("app.core.content_service.record_audit_event", new=AsyncMock()):
        ep = SimpleNamespace(
            id="v1",
            content_kind="endpoint",
            endpoint_url="https://example.com/infer",
            storage_path=None,
            external_uri=None,
            artifact_id=None,
            inline_content=None,
            checksum_sha256=None,
        )
        # May succeed or fail depending on network; must not crash
        with patch(
            "app.core.content_service.fetch_validated_url",
            side_effect=Exception("boom"),
        ):
            r = await verify(db, ep, asset_type="model")
        assert r.ok is False

        unk = SimpleNamespace(id="v2", content_kind="weird", storage_path=None, external_uri=None, artifact_id=None, inline_content=None, endpoint_url=None, checksum_sha256=None)
        r2 = await verify(db, unk, asset_type="model")
        assert r2.ok is False
        assert "unknown" in r2.detail.lower()


@pytest.mark.asyncio
async def test_attach_endpoint_honours_url_guard_allow_private():
    from types import SimpleNamespace
    from unittest.mock import MagicMock, patch
    from app.core.content_service import attach_endpoint

    settings_mock = MagicMock()
    settings_mock.url_guard_allow_private = True
    ver = SimpleNamespace(
        content_kind="none",
        storage_path=None,
        external_uri=None,
        artifact_id=None,
        inline_content=None,
        endpoint_url=None,
        checksum_sha256=None,
        deployment_environment=None,
    )
    validate = MagicMock(return_value="http://webhook:8080/hook")
    with (
        patch("app.core.content_service.get_settings", return_value=settings_mock),
        patch("app.core.content_service.validate_outbound_url", validate),
    ):
        await attach_endpoint(ver, "http://webhook:8080/hook", environment="staging")
    assert ver.content_kind == "endpoint"
    assert ver.endpoint_url == "http://webhook:8080/hook"
    assert validate.call_args.kwargs.get("allow_private") is True


@pytest.mark.asyncio
async def test_verify_endpoint_honours_url_guard_allow_private():
    """Regression: endpoint verify must pass settings.url_guard_allow_private (test stacks need Docker DNS)."""
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, MagicMock, patch
    from app.core.content_service import verify

    db = AsyncMock()
    settings_mock = MagicMock()
    settings_mock.url_guard_allow_private = True
    resp = MagicMock()
    resp.status_code = 200
    fetch = AsyncMock(return_value=resp)
    ep = SimpleNamespace(
        id="v1",
        content_kind="endpoint",
        endpoint_url="http://webhook:8080/hook",
        storage_path=None,
        external_uri=None,
        artifact_id=None,
        inline_content=None,
        checksum_sha256=None,
    )
    with (
        patch("app.core.content_service.record_audit_event", new=AsyncMock()),
        patch("app.core.content_service.fetch_validated_url", fetch),
        patch("app.core.content_service.get_settings", return_value=settings_mock),
    ):
        r = await verify(db, ep, asset_type="tool")
    assert r.ok is True
    assert fetch.await_args.kwargs.get("allow_private") is True


@pytest.mark.asyncio
async def test_verify_inline_and_none_are_ok():
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, patch
    from app.core.content_service import verify

    db = AsyncMock()
    with patch("app.core.content_service.record_audit_event", new=AsyncMock()):
        for kind in ("none", "inline"):
            v = SimpleNamespace(
                id="v",
                content_kind=kind,
                storage_path=None,
                external_uri=None,
                artifact_id=None,
                inline_content="x",
                endpoint_url=None,
                checksum_sha256=None,
            )
            r = await verify(db, v, asset_type="prompt")
            assert r.ok is True
