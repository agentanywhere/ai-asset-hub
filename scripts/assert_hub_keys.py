#!/usr/bin/env python3
"""Fail unless a public-origin Hub key document is configured and verifiable."""
from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


class HubKeysAssertionError(ValueError):
    pass


def assert_hub_keys_document(
    body: bytes,
    *,
    expected_kid: str,
    content_type: str = "application/json",
    location: str | None = None,
) -> dict[str, Any]:
    if location:
        raise HubKeysAssertionError(f"redirect is forbidden (Location: {location})")
    stripped = body.lstrip().lower()
    if "text/html" in content_type.lower() or stripped.startswith((b"<!doctype html", b"<html")):
        raise HubKeysAssertionError("response is HTML, not a Hub key document")
    try:
        document = json.loads(body)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HubKeysAssertionError("response is not valid JSON") from exc
    if not isinstance(document, dict):
        raise HubKeysAssertionError("key document must be a JSON object")
    keys = document.get("keys")
    if not isinstance(keys, list) or not keys:
        raise HubKeysAssertionError("key document contains an empty key list")
    kids: list[str] = []
    for key in keys:
        if not isinstance(key, dict):
            raise HubKeysAssertionError("key list contains a non-object entry")
        kid = key.get("kid")
        if not isinstance(kid, str) or not kid:
            raise HubKeysAssertionError("key entry has no kid")
        kids.append(kid)
        if key.get("dev") is True or kid.startswith("hub-dev-"):
            raise HubKeysAssertionError(f"generated development kid is forbidden: {kid}")
    if expected_kid not in kids:
        raise HubKeysAssertionError(
            f"configured kid {expected_kid!r} not published; got {kids!r}"
        )
    return document


def fetch_without_redirect(url: str) -> tuple[bytes, str, str | None]:
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            return None

    opener = urllib.request.build_opener(NoRedirect)
    try:
        with opener.open(url, timeout=15) as response:
            if response.status != 200:
                raise HubKeysAssertionError(f"expected HTTP 200, got {response.status}")
            return (
                response.read(),
                response.headers.get("Content-Type", ""),
                response.headers.get("Location"),
            )
    except urllib.error.HTTPError as exc:
        if 300 <= exc.code < 400:
            raise HubKeysAssertionError(
                f"redirect is forbidden (HTTP {exc.code}, Location: {exc.headers.get('Location')})"
            ) from exc
        raise HubKeysAssertionError(f"expected HTTP 200, got {exc.code}") from exc


def main() -> int:
    parser = argparse.ArgumentParser()
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--url")
    source.add_argument("--document", type=Path)
    parser.add_argument("--expected-kid", required=True)
    args = parser.parse_args()
    try:
        if args.url:
            body, content_type, location = fetch_without_redirect(args.url)
        else:
            body = args.document.read_bytes()
            content_type = "text/html" if body.lstrip().startswith(b"<") else "application/json"
            location = None
        document = assert_hub_keys_document(
            body,
            expected_kid=args.expected_kid,
            content_type=content_type,
            location=location,
        )
    except (OSError, HubKeysAssertionError) as exc:
        print(f"hub-keys assertion failed: {exc}", file=sys.stderr)
        return 1
    print(
        f"hub-keys assertion passed: kid={args.expected_kid}, "
        f"keys={len(document['keys'])}, content_type={content_type}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
