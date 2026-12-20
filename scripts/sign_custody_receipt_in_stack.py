#!/usr/bin/env python3
"""Sign an uploaded checksum inside the running test-stack API image."""

from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("receipt", type=Path)
    args = parser.parse_args()
    receipt = json.loads(args.receipt.read_text())
    checksum = receipt["checksum_sha256"]
    code = (
        "import json;"
        "from app.core.custody import sign_checksum;"
        f"signature,kid=sign_checksum({checksum!r});"
        "print(json.dumps({'signature_b64':signature,'signing_key_id':kid}))"
    )
    process = subprocess.run(
        [
            "docker",
            "compose",
            "-p",
            "aihub-test",
            "-f",
            "docker-compose.test.yml",
            "exec",
            "-T",
            "api",
            "python",
            "-c",
            code,
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    signed = json.loads(process.stdout)
    receipt.update(signed)
    args.receipt.write_text(json.dumps(receipt, indent=2) + "\n")
    print(f"Signed custody receipt with {signed['signing_key_id']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
