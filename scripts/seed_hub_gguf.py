#!/usr/bin/env python3
"""Seed a GGUF into the Hub so a runtime can pull Hub-held bytes.

Ingest may use Hugging Face. The Hub stores the file via multipart content/upload.
Idempotent on (model name, version label) when the checksum still matches.

Local:
  ./scripts/seed_hub_gguf.py
  ./scripts/seed_hub_gguf.py --url 'https://…/file.gguf'

Against a deployed Hub, with an existing editor or admin API key:

    ./scripts/seed_hub_gguf.py \\
      --base-url https://hub.example.com \\
      --api-key \"ahub_…\" \\
      --via-api-download
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

DEFAULT_URL = (
    "https://huggingface.co/bartowski/SmolLM2-135M-Instruct-GGUF/resolve/main/"
    "SmolLM2-135M-Instruct-Q4_K_M.gguf"
)
DEFAULT_MODEL_NAME = "SmolLM2-135M-Instruct-GGUF"
DEFAULT_VERSION = "q4_k_m"
DEFAULT_BASE_URL = os.environ.get("AHUB_BASE_URL", "http://localhost:9001").rstrip("/")
STATE_DIR = Path(".aihub")
STATE_FILE = STATE_DIR / "sovereign-local.env"
CACHE_DIR = STATE_DIR / "seed-cache"
API_KEY_NAME = "sovereign-local"


class HubError(RuntimeError):
    pass


def _load_dotenv_keys(path: Path) -> dict[str, str]:
    """Minimal KEY=VALUE loader for local .env (no export, no interpolation)."""
    if not path.is_file():
        return {}
    out: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        raw = line.strip()
        if not raw or raw.startswith("#") or "=" not in raw:
            continue
        raw = raw.removeprefix("export ")
        k, _, v = raw.partition("=")
        k = k.strip()
        v = v.strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in {'"', "'"}:
            v = v[1:-1]
        out[k] = v
    return out


def _log(msg: str) -> None:
    print(msg, flush=True)


def _request(
    method: str,
    url: str,
    *,
    headers: dict[str, str] | None = None,
    data: bytes | None = None,
    timeout: float = 120.0,
) -> tuple[int, dict | list | str]:
    req = urllib.request.Request(url, data=data, method=method)
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read()
            ctype = resp.headers.get("Content-Type", "")
            if "application/json" in ctype or body[:1] in (b"{", b"["):
                return resp.status, json.loads(body.decode("utf-8"))
            return resp.status, body.decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            payload = raw
        raise HubError(f"{method} {url} -> {exc.code}: {payload}") from exc


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def download_gguf(url: str, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.is_file() and dest.stat().st_size > 0:
        print(f"Using cached download: {dest} ({dest.stat().st_size} bytes)")
        return dest
    print(f"Downloading {url}")
    tmp = dest.with_suffix(dest.suffix + ".partial")
    req = urllib.request.Request(url, headers={"User-Agent": "ai-asset-hub-seed/1.0"})
    with urllib.request.urlopen(req, timeout=600) as resp, tmp.open("wb") as out:
        while True:
            chunk = resp.read(1024 * 1024)
            if not chunk:
                break
            out.write(chunk)
    tmp.replace(dest)
    print(f"Saved {dest} ({dest.stat().st_size} bytes)")
    return dest


def login(base: str, email: str, password: str) -> str:
    body = urllib.parse.urlencode({"username": email, "password": password}).encode()
    status, data = _request(
        "POST",
        f"{base}/api/v1/auth/login",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        data=body,
    )
    if status != 200 or not isinstance(data, dict) or "access_token" not in data:
        raise HubError(f"login failed: {data}")
    return str(data["access_token"])


def load_state() -> dict[str, str]:
    if not STATE_FILE.is_file():
        return {}
    out: dict[str, str] = {}
    for line in STATE_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, _, v = line.partition("=")
        out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def save_state(values: dict[str, str]) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Local Hub wiring written by scripts/seed_hub_gguf.py (gitignored).",
        f"AHUB_BASE_URL={values['AHUB_BASE_URL']}",
        f"AHUB_API_KEY={values['AHUB_API_KEY']}",
        f"HUB_MODEL_ID={values['HUB_MODEL_ID']}",
        f"HUB_VERSION_ID={values['HUB_VERSION_ID']}",
        f"hubAssetVersionId={values['HUB_VERSION_ID']}",
        f"HUB_MODEL_NAME={values.get('HUB_MODEL_NAME', '')}",
        f"HUB_CHECKSUM_SHA256={values.get('HUB_CHECKSUM_SHA256', '')}",
        f"PRESIGNED_URL_HOST={values.get('PRESIGNED_URL_HOST', '')}",
    ]
    STATE_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
    try:
        STATE_FILE.chmod(0o600)
    except OSError:
        pass


def ensure_api_key(base: str, token: str, existing: str | None) -> str:
    if existing:
        try:
            status, _ = _request(
                "GET",
                f"{base}/api/v1/models?limit=1",
                headers={"X-API-Key": existing},
            )
            if status == 200:
                print("Reusing API key from .aihub/sovereign-local.env")
                return existing
        except HubError:
            print("Stored API key rejected; minting a new one")
    status, data = _request(
        "POST",
        f"{base}/api/v1/auth/api-keys",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
        data=json.dumps({"name": API_KEY_NAME}).encode(),
    )
    if status not in (200, 201) or not isinstance(data, dict) or not data.get("key"):
        raise HubError(f"api-key create failed: {data}")
    return str(data["key"])


def find_model(base: str, api_key: str, name: str) -> dict | None:
    status, data = _request(
        "GET",
        f"{base}/api/v1/models?limit=200&q={urllib.parse.quote(name)}",
        headers={"X-API-Key": api_key},
    )
    if status != 200 or not isinstance(data, dict):
        raise HubError(f"list models failed: {data}")
    for item in data.get("items") or []:
        if isinstance(item, dict) and item.get("name") == name:
            return item
    return None


def ensure_model_and_version(
    base: str,
    api_key: str,
    *,
    name: str,
    version_label: str,
) -> tuple[str, str, dict | None]:
    """Return (model_id, version_id, existing_version_or_none)."""
    found = find_model(base, api_key, name)
    headers = {"X-API-Key": api_key, "Content-Type": "application/json"}
    if found is None:
        status, data = _request(
            "POST",
            f"{base}/api/v1/models",
            headers=headers,
            data=json.dumps(
                {
                    "name": name,
                    "description": "Local Hub seed (Hub-held GGUF weights)",
                    "owner": "sovereign-local",
                    "tags": ["sovereign", "gguf", "local-seed"],
                    "initial_version": {
                        "version": version_label,
                        "framework": "gguf",
                        "task": "text-generation",
                        "changelog": "Seeded by scripts/seed_hub_gguf.py",
                    },
                }
            ).encode(),
        )
        if status not in (200, 201) or not isinstance(data, dict):
            raise HubError(f"create model failed: {data}")
        model_id = str(data["id"])
        versions = data.get("versions") or []
        if not versions:
            status, vdata = _request(
                "GET",
                f"{base}/api/v1/models/{model_id}/versions?limit=200",
                headers={"X-API-Key": api_key},
            )
            if status != 200 or not isinstance(vdata, dict):
                raise HubError(f"list versions after create failed: {vdata}")
            versions = vdata.get("items") or []
        if not versions:
            raise HubError("create model returned no versions")
        version_id = str(versions[0]["id"])
        print(f"Created model {model_id} version {version_id}")
        return model_id, version_id, None

    model_id = str(found["id"])
    status, data = _request(
        "GET",
        f"{base}/api/v1/models/{model_id}/versions?limit=200",
        headers={"X-API-Key": api_key},
    )
    if status != 200 or not isinstance(data, dict):
        raise HubError(f"list versions failed: {data}")
    for ver in data.get("items") or []:
        if isinstance(ver, dict) and ver.get("version") == version_label:
            print(f"Reusing model {model_id} version {ver['id']}")
            return model_id, str(ver["id"]), ver

    status, data = _request(
        "POST",
        f"{base}/api/v1/models/{model_id}/versions",
        headers=headers,
        data=json.dumps(
            {
                "version": version_label,
                "framework": "gguf",
                "task": "text-generation",
                "changelog": "Seeded by scripts/seed_hub_gguf.py",
            }
        ).encode(),
    )
    if status not in (200, 201) or not isinstance(data, dict):
        raise HubError(f"create version failed: {data}")
    version_id = str(data["id"])
    print(f"Created version {version_id} on existing model {model_id}")
    return model_id, version_id, None


def upload_if_needed(
    base: str,
    api_key: str,
    model_id: str,
    version_id: str,
    file_path: Path,
    checksum: str,
    existing: dict | None,
) -> dict:
    if (
        existing
        and existing.get("content_kind") == "uploaded"
        and (existing.get("checksum_sha256") or "").lower() == checksum.lower()
    ):
        print("Content already uploaded with matching checksum; skipping upload")
        return existing

    boundary = "----HubSeedBoundary7f3a9c"
    filename = file_path.name
    preamble = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
        f"Content-Type: application/octet-stream\r\n\r\n"
    ).encode()
    epilogue = f"\r\n--{boundary}--\r\n".encode()
    file_bytes = file_path.read_bytes()
    body = preamble + file_bytes + epilogue
    print(f"Uploading {len(file_bytes)} bytes to Hub (multipart)…")
    status, data = _request(
        "POST",
        f"{base}/api/v1/models/{model_id}/versions/{version_id}/content/upload?replace=true",
        headers={
            "X-API-Key": api_key,
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        },
        data=body,
        timeout=600.0,
    )
    if status not in (200, 201) or not isinstance(data, dict):
        raise HubError(f"upload failed: {data}")
    if (data.get("checksum_sha256") or "").lower() != checksum.lower():
        raise HubError(
            f"upload checksum mismatch: hub={data.get('checksum_sha256')} local={checksum}"
        )
    if data.get("content_kind") != "uploaded":
        raise HubError(
            f"expected content_kind=uploaded, got {data.get('content_kind')}"
        )
    print("Upload complete; Hub holds the bytes")
    return data


def verify_consumer_path(
    base: str,
    api_key: str,
    model_id: str,
    version_id: str,
    expected_checksum: str,
    *,
    via_api_download: bool = False,
) -> tuple[str, str, bool]:
    """Return (presigned_host_or_api, reachability_note, bytes_ok)."""
    headers = {"X-API-Key": api_key}

    status, models = _request(
        "GET",
        f"{base}/api/v1/models?limit=200",
        headers=headers,
    )
    if status != 200 or not isinstance(models, dict):
        raise HubError(f"GET /models failed: {models}")
    ids = {str(i.get("id")) for i in (models.get("items") or []) if isinstance(i, dict)}
    if model_id not in ids:
        raise HubError("seeded model id missing from GET /models?limit=200")

    status, versions = _request(
        "GET",
        f"{base}/api/v1/models/{model_id}/versions?limit=200",
        headers=headers,
    )
    if status != 200 or not isinstance(versions, dict):
        raise HubError(f"GET /models/…/versions failed: {versions}")
    vids = {
        str(i.get("id")) for i in (versions.get("items") or []) if isinstance(i, dict)
    }
    if version_id not in vids:
        raise HubError("seeded version id missing from GET …/versions")

    if via_api_download:
        print("Verifying via Hub streaming GET …/content/download (cross-host path)")
        req = urllib.request.Request(
            f"{base}/api/v1/models/{model_id}/versions/{version_id}/content/download",
            headers=headers,
            method="GET",
        )
        with urllib.request.urlopen(req, timeout=600) as resp:
            raw = resp.read()
        digest = hashlib.sha256(raw).hexdigest()
        if digest.lower() != expected_checksum.lower():
            raise HubError(f"downloaded bytes checksum {digest} != {expected_checksum}")
        note = (
            "Fetched via Hub API streaming download (TLS). "
            "Prefer a published object-store hostname for large weights; "
            "this path pipes every byte through the Hub."
        )
        print(f"Downloaded {len(raw)} bytes; checksum matches")
        print(f"Reachability: {note}")
        return "api-download", note, True

    status, dl = _request(
        "GET",
        f"{base}/api/v1/models/{model_id}/versions/{version_id}/content/download-url",
        headers=headers,
    )
    if status != 200 or not isinstance(dl, dict) or not dl.get("url"):
        raise HubError(f"download-url failed: {dl}")
    url = str(dl["url"])
    host = urllib.parse.urlparse(url).hostname or ""
    print(f"Presigned download-url host: {host!r}")
    print(f"Presigned download-url (truncated): {url[:120]}…")

    note = (
        f"hostname {host!r} is Docker-internal (compose object store). "
        "Not reachable from the laptop host or a remote consumer without joining "
        "the Hub network or publishing a public object endpoint. "
        "Byte check uses `docker compose exec api` on that URL. "
        "Cross-host clients should use GET …/content/download instead."
    )
    if host and ("." in host) and host not in {"localhost", "seaweedfs", "minio"}:
        note = f"hostname {host!r} looks externally named; host-side fetch attempted."

    raw = _fetch_presigned_bytes(url, host)
    digest = hashlib.sha256(raw).hexdigest()
    if digest.lower() != expected_checksum.lower():
        raise HubError(f"downloaded bytes checksum {digest} != {expected_checksum}")
    print(f"Downloaded {len(raw)} bytes; checksum matches")
    print(f"Reachability: {note}")
    return host, note, True


def _fetch_presigned_bytes(url: str, host: str) -> bytes:
    """GET the presigned URL without breaking its Host signature."""
    docker_internal = host in {"seaweedfs", "minio", "localhost"} or (host and "." not in host)
    if docker_internal:
        print(
            "Fetching presigned URL via docker compose exec api (same network as the object store)"
        )
        proc = subprocess.run(
            [
                "docker",
                "compose",
                "exec",
                "-T",
                "-e",
                f"SEED_PRESIGNED_URL={url}",
                "api",
                "python",
                "-c",
                (
                    "import os,sys,urllib.request;"
                    "u=os.environ['SEED_PRESIGNED_URL'];"
                    "sys.stdout.buffer.write(urllib.request.urlopen(u, timeout=600).read())"
                ),
            ],
            check=False,
            capture_output=True,
        )
        if proc.returncode != 0:
            err = (proc.stderr or b"").decode("utf-8", errors="replace")[:500]
            raise HubError(
                f"docker compose exec fetch failed ({proc.returncode}): {err}"
            )
        return proc.stdout

    req = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(req, timeout=600) as resp:
        return resp.read()


def main() -> int:
    dotenv = _load_dotenv_keys(Path(".env"))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default=os.environ.get("HUB_SEED_URL", DEFAULT_URL))
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    parser.add_argument("--model-name", default=DEFAULT_MODEL_NAME)
    parser.add_argument("--version", default=DEFAULT_VERSION)
    parser.add_argument(
        "--admin-email",
        default=os.environ.get("ADMIN_EMAIL")
        or dotenv.get("ADMIN_EMAIL")
        or "admin@localhost",
    )
    parser.add_argument(
        "--admin-password",
        default=os.environ.get("ADMIN_PASSWORD")
        or dotenv.get("ADMIN_PASSWORD")
        or "admin-change-me",
    )
    parser.add_argument(
        "--verify-only",
        action="store_true",
        help="Skip download/upload; verify consumer path using .aihub/sovereign-local.env",
    )
    parser.add_argument(
        "--api-key",
        default=os.environ.get("AHUB_API_KEY"),
        help="Editor/admin X-API-Key; skips login when set (production-friendly)",
    )
    parser.add_argument(
        "--via-api-download",
        action="store_true",
        help="Verify bytes via GET …/content/download (cross-host) instead of the presigned object-store URL",
    )
    args = parser.parse_args()
    base = args.base_url.rstrip("/")

    # Line-buffer stdout so ERROR on stderr does not appear before earlier prints.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(line_buffering=True)  # type: ignore[attr-defined]

    try:
        state = load_state()
        if args.verify_only:
            api_key = (
                args.api_key
                or state.get("AHUB_API_KEY")
                or os.environ.get("AHUB_API_KEY")
            )
            model_id = state.get("HUB_MODEL_ID")
            version_id = state.get("HUB_VERSION_ID") or state.get("hubAssetVersionId")
            checksum = state.get("HUB_CHECKSUM_SHA256")
            if not all([api_key, model_id, version_id, checksum]):
                raise HubError(
                    "verify-only needs a prior seed (.aihub/sovereign-local.env)"
                )
            host, note, _ = verify_consumer_path(
                base,
                api_key,
                model_id,
                version_id,
                checksum,
                via_api_download=args.via_api_download,
            )
            print(
                json.dumps(
                    {
                        "AHUB_BASE_URL": base,
                        "hubAssetVersionId": version_id,
                        "PRESIGNED_URL_HOST": host,
                        "reachability": note,
                    },
                    indent=2,
                )
            )
            return 0

        filename = Path(urllib.parse.urlparse(args.url).path).name or "model.gguf"
        local_file = download_gguf(args.url, CACHE_DIR / filename)
        checksum = _sha256_file(local_file)
        _log(f"Local SHA-256: {checksum}")

        if args.api_key:
            api_key = args.api_key
            _log("Using --api-key (no admin login)")
        else:
            token = login(base, args.admin_email, args.admin_password)
            api_key = ensure_api_key(base, token, state.get("AHUB_API_KEY"))
        model_id, version_id, existing = ensure_model_and_version(
            base,
            api_key,
            name=args.model_name,
            version_label=args.version,
        )
        upload_if_needed(
            base, api_key, model_id, version_id, local_file, checksum, existing
        )
        host, note, _ = verify_consumer_path(
            base,
            api_key,
            model_id,
            version_id,
            checksum,
            via_api_download=args.via_api_download,
        )

        values = {
            "AHUB_BASE_URL": base,
            "AHUB_API_KEY": api_key,
            "HUB_MODEL_ID": model_id,
            "HUB_VERSION_ID": version_id,
            "HUB_MODEL_NAME": args.model_name,
            "HUB_CHECKSUM_SHA256": checksum,
            "PRESIGNED_URL_HOST": host,
        }
        save_state(values)

        _log("")
        _log("=== Hub wiring ===")
        _log(f"AHUB_BASE_URL={base}")
        _log(f"AHUB_API_KEY={api_key}")
        _log(f"HUB_MODEL_ID={model_id}")
        _log(f"HUB_VERSION_ID={version_id}")
        _log(f"hubAssetVersionId={version_id}")
        _log(f"PRESIGNED_URL_HOST={host}")
        _log(f"Wrote {STATE_FILE}")
        _log(note)
        return 0
    except HubError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:  # noqa: BLE001 — surface unexpected failures clearly
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
