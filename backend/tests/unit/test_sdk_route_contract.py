"""Every route the Python SDK calls exists in the API's OpenAPI schema (D1).

SDK 0.5.0 called POST ``content/presign-download`` and POST ``content/detach``,
which the API never had. This test calls every public ``Client`` method against
a recording transport and checks each (method, path) it sends against
``app.openapi()``, so a renamed or removed route fails here instead of in a
user's pipeline.
"""
from __future__ import annotations

import inspect
import re
import sys
from pathlib import Path

import httpx
import pytest

from tests.repository_root import find_repository_root

ROOT = find_repository_root(Path(__file__).resolve()) or Path(__file__).resolve().parents[3]
SDK_SRC = ROOT / "sdk" / "python" / "src"

pytest.importorskip("yaml")  # the SDK's CLI output helper imports PyYAML


@pytest.fixture(scope="module")
def sdk_client_module():
    if not SDK_SRC.is_dir():
        pytest.skip("sdk/python/src not present in this tree")
    sys.path.insert(0, str(SDK_SRC))
    try:
        import ai_asset_hub.client as client_module
    finally:
        sys.path.remove(str(SDK_SRC))
    return client_module


@pytest.fixture(scope="module")
def api_routes() -> list[tuple[str, re.Pattern[str]]]:
    from app.main import app

    routes = []
    for path, ops in app.openapi()["paths"].items():
        pattern = re.compile("^" + re.sub(r"\{[^/]+\}", "[^/]+", path) + "$")
        for method in ops:
            routes.append((method.upper(), pattern))
    return routes


def _route_exists(routes, method: str, path: str) -> bool:
    return any(m == method and p.match(path) for m, p in routes)


def _dummy(name: str, tmp_path: Path):
    if name == "file_path":
        f = tmp_path / "payload.bin"
        f.write_bytes(b"x")
        return f
    if name == "dest":
        return tmp_path / "out.bin"
    if name.endswith("_id") or name in {"object_key", "version", "name", "status"}:
        return "x1" if name != "status" else "published"
    if name in {"email", "password"}:
        return "x"
    if name == "params":
        return {}
    raise AssertionError(f"no dummy value for required parameter {name!r}")


def _record_calls(client_module, tmp_path: Path) -> list[tuple[str, str, str]]:
    calls: list[tuple[str, str, str]] = []
    current: dict[str, str] = {"method": ""}

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append((current["method"], request.method, request.url.path))
        return httpx.Response(200, json={"items": [], "total": 0, "url": "http://testserver/x"})

    transport = httpx.MockTransport(handler)
    real_client = httpx.Client

    def patched_client(*args, **kwargs):
        kwargs["transport"] = transport
        return real_client(*args, **kwargs)

    client_module.httpx.Client = patched_client  # type: ignore[attr-defined]
    try:
        client = client_module.Client(base_url="http://testserver", api_key="ahub_test")
        for name, fn in inspect.getmembers(client, predicate=inspect.ismethod):
            if name.startswith("_") or name in {"close"}:
                continue
            sig = inspect.signature(fn)
            kwargs = {
                p.name: _dummy(p.name, tmp_path)
                for p in sig.parameters.values()
                if p.default is inspect.Parameter.empty
                and p.kind not in (p.VAR_KEYWORD, p.VAR_POSITIONAL)
            }
            current["method"] = name
            result = fn(**kwargs)
            if inspect.isgenerator(result):
                list(result)
    finally:
        client_module.httpx.Client = real_client  # type: ignore[attr-defined]
    return calls


def test_every_sdk_call_targets_an_api_route(sdk_client_module, api_routes, tmp_path):
    calls = _record_calls(sdk_client_module, tmp_path)
    called_methods = {c[0] for c in calls}
    # Floor so an introspection bug that calls nothing cannot pass.
    assert len(called_methods) >= 80, sorted(called_methods)
    missing = sorted(
        {
            f"{sdk_name}: {method} {path}"
            for sdk_name, method, path in calls
            if not _route_exists(api_routes, method, path)
        }
    )
    assert not missing, "SDK methods call routes the API does not have:\n" + "\n".join(missing)


def test_presign_model_upload_sends_filename_and_replace(sdk_client_module, tmp_path):
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"upload_url": "u", "object_key": "k", "expires_seconds": 1})

    client = sdk_client_module.Client(base_url="http://testserver", api_key="ahub_test")
    client._session = httpx.Client(transport=httpx.MockTransport(handler))
    client.presign_model_upload("m1", "v1", filename="weights.safetensors", replace=True)
    params = dict(seen[0].url.params)
    assert params == {"filename": "weights.safetensors", "replace": "true"}
