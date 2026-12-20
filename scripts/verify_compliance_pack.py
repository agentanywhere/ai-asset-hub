#!/usr/bin/env python3
"""Verify AI Asset Hub compliance-pack ZIP (HMAC manifest + optional Ed25519).

Requires backend dependencies (cryptography). Typical usage from repo root:

  cd backend && pip install -r requirements.txt
  python ../scripts/verify_compliance_pack.py ../bundle.zip \\
    --hmac-secret \"$COMPLIANCE_MANIFEST_HMAC_SECRET\" \\
    --public-key /path/to/signing.pub.pem

If COMPLIANCE_MANIFEST_HMAC_SECRET is unset, falls back to verifying HMAC with SECRET_KEY
when provided via --hmac-secret or env SECRET_KEY.

Ed25519 verification uses --public-key when set; otherwise the PEM embedded in
manifest.signature.asymmetric.json (pinning with --public-key is recommended).
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core.compliance_pack_verify import verify_compliance_pack_zip


def main() -> int:
    p = argparse.ArgumentParser(description="Verify compliance-pack ZIP manifest integrity.")
    p.add_argument("zip_path", type=Path, help="Path to compliance-pack .zip")
    p.add_argument(
        "--hmac-secret",
        help="Secret for HMAC-SHA256 over manifest.json (else COMPLIANCE_MANIFEST_HMAC_SECRET or SECRET_KEY)",
    )
    p.add_argument("--public-key", type=Path, help="Expected Ed25519 public key PEM (optional pinning)")
    p.add_argument(
        "--skip-hmac",
        action="store_true",
        help="Do not verify HMAC (e.g. air-gapped Ed25519-only check)",
    )
    args = p.parse_args()

    data = args.zip_path.read_bytes()
    secret = args.hmac_secret or os.environ.get("COMPLIANCE_MANIFEST_HMAC_SECRET") or os.environ.get("SECRET_KEY")
    pub_pem = None
    if args.public_key:
        pub_pem = args.public_key.read_text(encoding="utf-8")

    ok, errors = verify_compliance_pack_zip(
        data,
        hmac_secret=secret,
        public_key_pem=pub_pem,
        skip_hmac=args.skip_hmac,
    )
    if ok:
        print("OK: compliance pack verification passed.")
        return 0
    for line in errors:
        print(line, file=sys.stderr)
    print("FAILED.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
