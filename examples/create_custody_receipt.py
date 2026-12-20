"""Create uploaded content and save its Hub custody receipt."""

from __future__ import annotations

import argparse
import json
import os
import uuid
from pathlib import Path

import httpx


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--hub-url", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--email", default=os.environ.get("AHUB_ADMIN_EMAIL", "admin@localhost"))
    parser.add_argument("--password", default=os.environ.get("AHUB_ADMIN_PASSWORD"))
    args = parser.parse_args()
    if not args.password:
        parser.error("set AHUB_ADMIN_PASSWORD or pass --password")

    with httpx.Client(base_url=args.hub_url.rstrip("/"), timeout=30) as client:
        login = client.post(
            "/api/v1/auth/login",
            data={"username": args.email, "password": args.password},
        )
        login.raise_for_status()
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        suffix = uuid.uuid4().hex[:8]
        module = client.post(
            "/api/v1/modules",
            headers=headers,
            json={"name": f"custody-example-{suffix}", "tags": ["custody"]},
        )
        module.raise_for_status()
        module_id = module.json()["id"]
        version = client.post(
            f"/api/v1/modules/{module_id}/versions",
            headers=headers,
            json={"version": "1.0.0"},
        )
        version.raise_for_status()
        version_id = version.json()["id"]
        upload = client.post(
            f"/api/v1/modules/{module_id}/versions/{version_id}/upload",
            headers=headers,
            files={
                "file": (
                    "custody.zip",
                    b"PK\x05\x06" + b"\x00" * 18,
                    "application/zip",
                )
            },
        )
        upload.raise_for_status()
        body = upload.json()

    receipt = {
        "checksum_sha256": body["checksum_sha256"],
        "signature_b64": body["signature_b64"],
        "signing_key_id": body["signing_key_id"],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, indent=2) + "\n")
    print(f"Custody receipt written to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
