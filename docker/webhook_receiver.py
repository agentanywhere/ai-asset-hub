"""Minimal webhook receiver for MODULE_WEBHOOK_URL / Alertmanager harness cases."""
from __future__ import annotations

import pathlib
from http.server import BaseHTTPRequestHandler, HTTPServer

LOG = pathlib.Path("/tmp/webhook.log")


class Handler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length)
        sig = self.headers.get("X-Hub-Signature-256", "")
        line = f"PATH={self.path} SIG={sig} BODY={body.decode('utf-8', 'replace')}\n"
        with LOG.open("a", encoding="utf-8") as fh:
            fh.write(line)
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"ok")

    def do_GET(self) -> None:  # noqa: N802
        self.send_response(200)
        self.end_headers()
        data = LOG.read_text(encoding="utf-8") if LOG.exists() else ""
        self.wfile.write(data.encode("utf-8"))

    def do_HEAD(self) -> None:  # noqa: N802
        # Content-block endpoint verify probes with HEAD (see content_service._verify_endpoint).
        self.send_response(200)
        self.end_headers()

    def log_message(self, format: str, *args) -> None:  # noqa: A003
        return


if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
