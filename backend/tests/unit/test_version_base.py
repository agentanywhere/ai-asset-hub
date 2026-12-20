"""Unit tests for content block validation and lifecycle transitions (Phase 1)."""
from __future__ import annotations

import pytest

from app.core.content_block import (
    classify_legacy_storage_path,
    validate_content_block_fields,
    validate_lifecycle_transition,
)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"content_kind": "uploaded", "storage_path": "org/a.bin"},
        {"content_kind": "external_uri", "external_uri": "https://example.com/m"},
        {"content_kind": "artifact_ref", "artifact_id": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"},
        {"content_kind": "inline", "inline_content": "Hello {{name}}"},
        {"content_kind": "endpoint", "endpoint_url": "https://svc.example/v1"},
        {"content_kind": "none"},
    ],
)
def test_content_kind_happy_path(kwargs):
    validate_content_block_fields(**kwargs)


def test_uploaded_requires_storage_path():
    with pytest.raises(ValueError, match="storage_path"):
        validate_content_block_fields(content_kind="uploaded")


def test_uploaded_rejects_multiple_sources():
    with pytest.raises(ValueError, match="only storage_path"):
        validate_content_block_fields(
            content_kind="uploaded",
            storage_path="a",
            external_uri="https://x",
        )


def test_external_uri_valid():
    validate_content_block_fields(
        content_kind="external_uri", external_uri="s3://bucket/key"
    )


def test_artifact_ref_valid():
    validate_content_block_fields(
        content_kind="artifact_ref", artifact_id="aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
    )


def test_inline_valid():
    validate_content_block_fields(content_kind="inline", inline_content="x")


def test_endpoint_valid():
    validate_content_block_fields(
        content_kind="endpoint", endpoint_url="https://api.example/infer"
    )


def test_none_rejects_any_source():
    with pytest.raises(ValueError, match="must not set a source"):
        validate_content_block_fields(content_kind="none", storage_path="x")


def test_unknown_content_kind():
    with pytest.raises(ValueError, match="Unknown content_kind"):
        validate_content_block_fields(content_kind="blob")


@pytest.mark.parametrize(
    "current,target",
    [
        ("draft", "published"),
        ("published", "deprecated"),
        ("deprecated", "retired"),
        ("deprecated", "published"),
    ],
)
def test_lifecycle_allowed(current, target):
    validate_lifecycle_transition(current, target)


@pytest.mark.parametrize(
    "current,target",
    [
        ("draft", "retired"),
        ("retired", "published"),
        ("published", "draft"),
        ("draft", "draft"),
        ("published", "published"),
    ],
)
def test_lifecycle_forbidden(current, target):
    with pytest.raises(ValueError):
        validate_lifecycle_transition(current, target)


@pytest.mark.parametrize(
    "path,kind,storage,uri",
    [
        (None, "none", None, None),
        ("", "none", None, None),
        ("datasets/a/v1", "uploaded", "datasets/a/v1", None),
        ("s3://bucket/k", "external_uri", None, "s3://bucket/k"),
        ("https://ex/m", "external_uri", None, "https://ex/m"),
    ],
)
def test_classify_legacy_storage_path(path, kind, storage, uri):
    assert classify_legacy_storage_path(path) == (kind, storage, uri)
