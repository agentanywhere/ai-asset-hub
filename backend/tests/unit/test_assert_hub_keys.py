"""Unit controls for public Hub key document validation."""
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
SPEC = importlib.util.spec_from_file_location(
    "assert_hub_keys", ROOT / "scripts" / "assert_hub_keys.py"
)
assert SPEC and SPEC.loader
hub_keys = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(hub_keys)


def _body(kid: str = "hub-aihub-test-2026") -> bytes:
    return json.dumps({"keys": [{"kid": kid, "publicKeyB64Url": "fixture"}]}).encode()


def test_configured_key_document_passes():
    result = hub_keys.assert_hub_keys_document(
        _body(), expected_kid="hub-aihub-test-2026"
    )
    assert result["keys"][0]["kid"] == "hub-aihub-test-2026"


@pytest.mark.parametrize(
    ("body", "content_type", "message"),
    [
        (b"<!doctype html><html></html>", "text/html", "response is HTML"),
        (b'{"keys":[]}', "application/json", "empty key list"),
        (_body("hub-dev-abc123"), "application/json", "generated development kid"),
    ],
)
def test_wrong_200_responses_fail(body, content_type, message):
    with pytest.raises(hub_keys.HubKeysAssertionError, match=message):
        hub_keys.assert_hub_keys_document(
            body,
            expected_kid="hub-aihub-test-2026",
            content_type=content_type,
        )


def test_redirect_fails_even_with_valid_body():
    with pytest.raises(hub_keys.HubKeysAssertionError, match="redirect is forbidden"):
        hub_keys.assert_hub_keys_document(
            _body(),
            expected_kid="hub-aihub-test-2026",
            location="http://api:8000/.well-known/hub-keys",
        )
