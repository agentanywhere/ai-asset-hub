"""Verify a custody receipt using only the hub's published key document."""
import argparse
import base64
import json
import urllib.request
from pathlib import Path

from cryptography.hazmat.primitives import serialization


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("receipt")
    parser.add_argument("--hub-url", required=True)
    args = parser.parse_args()

    receipt = json.loads(Path(args.receipt).read_text())
    with urllib.request.urlopen(
        f"{args.hub_url.rstrip('/')}/.well-known/hub-keys", timeout=15
    ) as response:
        document = json.load(response)

    key = next(item for item in document["keys"] if item["kid"] == receipt["signing_key_id"])
    public_key = serialization.load_pem_public_key(key["publicKeyPem"].encode("utf-8"))
    public_key.verify(
        base64.b64decode(receipt["signature_b64"]),
        f"sha256:{receipt['checksum_sha256']}".encode(),
    )
    print("Custody receipt verified")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
