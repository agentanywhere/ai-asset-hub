#!/usr/bin/env python3
"""Prove the six formerly vacuous functional runners can return Fail."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from run_functional_test_cases import build_runners


class Response:
    def __init__(
        self,
        status_code: int,
        payload: Any = None,
        *,
        text: str | None = None,
        content_type: str = "application/json",
    ) -> None:
        self.status_code = status_code
        self._payload = payload
        self.text = text if text is not None else json.dumps(payload)
        self.headers = {"content-type": content_type}

    def json(self) -> Any:
        return self._payload


class Client:
    def __init__(self, responses: list[Response]) -> None:
        self.responses = responses

    def _next(self) -> Response:
        if not self.responses:
            raise AssertionError("negative control exhausted its fake responses")
        return self.responses.pop(0)

    def get(self, *_args: Any, **_kwargs: Any) -> Response:
        return self._next()

    def post(self, *_args: Any, **_kwargs: Any) -> Response:
        return self._next()


class Context:
    def __init__(self, responses: list[Response]) -> None:
        self.client = Client(responses)
        self.admin_headers = {"Authorization": "Bearer control"}
        self.editor_headers = {"Authorization": "Bearer control"}
        self.viewer_headers = {"Authorization": "Bearer control"}
        self.suffix = "negative-control"
        self.edition = "enterprise"
        self.created: dict[str, Any] = {}

    def ensure_admin(self) -> None:
        return None

    def ensure_editor(self) -> None:
        return None

    def ensure_viewer(self) -> None:
        return None


def _run(case_id: str, responses: list[Response]) -> tuple[str, str]:
    return build_runners(Context(responses))[case_id]()


def main() -> int:
    controls: list[tuple[str, tuple[str, str]]] = []
    with tempfile.TemporaryDirectory() as tmp:
        evidence = Path(tmp) / "plt006.json"
        evidence.write_text(
            json.dumps(
                {"pass": "control", "metrics_enabled": False, "status": 200}
            )
        )
        previous = os.environ.get("AHUB_PLT006_DISABLED_EVIDENCE")
        os.environ["AHUB_PLT006_DISABLED_EVIDENCE"] = str(evidence)
        try:
            controls.append(("PLT-006", _run("PLT-006", [])))
        finally:
            if previous is None:
                os.environ.pop("AHUB_PLT006_DISABLED_EVIDENCE", None)
            else:
                os.environ["AHUB_PLT006_DISABLED_EVIDENCE"] = previous

    controls.extend(
        [
            (
                "NEG-001",
                _run(
                    "NEG-001",
                    [
                        Response(201, {"id": "first"}),
                        Response(201, {"id": "duplicate"}),
                    ],
                ),
            ),
            (
                "NEG-002",
                _run(
                    "NEG-002",
                    [
                        Response(200, [{"id": "empty-q"}]),
                        Response(200, [{"id": "omitted-q"}]),
                    ],
                ),
            ),
            (
                "DOC-002",
                _run(
                    "DOC-002",
                    [
                        Response(
                            500,
                            text="<html>Swagger UI</html>",
                            content_type="text/html",
                        )
                    ],
                ),
            ),
            (
                "SAML-001",
                _run(
                    "SAML-001",
                    [
                        Response(
                            200,
                            text="<EntityDescriptor />",
                            content_type="text/html",
                        )
                    ],
                ),
            ),
            (
                "SRCH-003",
                _run(
                    "SRCH-003",
                    [
                        Response(201, {"id": "seed-model"}),
                        Response(
                            200,
                            [{"id": "seed-model", "asset_type": "dataset"}],
                        ),
                    ],
                ),
            ),
        ]
    )

    failed = False
    for case_id, (status, detail) in controls:
        print(f"CONTROL {case_id}: {status} — {detail}")
        if status != "Fail":
            failed = True
    if failed:
        raise AssertionError("a negative control did not make its runner fail")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
