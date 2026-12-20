#!/usr/bin/env python3
"""Capture the metrics-disabled preflight used by the functional release gate."""

from __future__ import annotations

import argparse
import json
import urllib.error
import urllib.request
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://localhost:19001/metrics")
    parser.add_argument("--pass-label", default="community")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    try:
        with urllib.request.urlopen(args.url, timeout=10) as response:
            status = response.status
    except urllib.error.HTTPError as exc:
        status = exc.code

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(
            {
                "pass": args.pass_label,
                "metrics_enabled": False,
                "status": status,
            },
            indent=2,
        )
        + "\n"
    )
    print(f"Disabled-metrics evidence: HTTP {status} -> {args.output}")
    return 0 if status == 404 else 1


if __name__ == "__main__":
    raise SystemExit(main())
