"""Lightweight local HTTP server for Vite dev mode (/api/genesis/auth/*)."""

from __future__ import annotations

import argparse
import json
import logging
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from jiuwenswarm.genesis_auth.router import dispatch_genesis_auth_request
from jiuwenswarm.genesis_models.proxy_state import register_local_proxy
from jiuwenswarm.genesis_models.router import dispatch_genesis_models_request
from jiuwenswarm.genesis_skills.router import dispatch_genesis_skills_request

logger = logging.getLogger(__name__)


class _GenesisAuthDevHandler(BaseHTTPRequestHandler):
    """Minimal BaseHTTPRequestHandler delegating to genesis_auth.router."""

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        logger.debug("[genesis_auth.dev] " + format, *args)

    def _write_json(self, status: int, payload: dict | None) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def _handle(self) -> None:
        parsed = urlparse(self.path)
        if dispatch_genesis_auth_request(self, parsed):
            return
        if dispatch_genesis_models_request(self, parsed):
            return
        if dispatch_genesis_skills_request(self, parsed):
            return
        self._write_json(404, {"code": "NOT_FOUND", "error": "not_found"})

    def do_GET(self) -> None:  # noqa: N802
        self._handle()

    def do_POST(self) -> None:  # noqa: N802
        self._handle()

    def do_PUT(self) -> None:  # noqa: N802
        self._handle()

    def do_PATCH(self) -> None:  # noqa: N802
        self._handle()

    def do_DELETE(self) -> None:  # noqa: N802
        self._handle()

    def do_HEAD(self) -> None:  # noqa: N802
        self._handle()


def main() -> None:
    parser = argparse.ArgumentParser(description="Genesis Auth local dev server.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=19199)
    args = parser.parse_args()
    server = ThreadingHTTPServer((args.host, args.port), _GenesisAuthDevHandler)
    register_local_proxy(args.host, args.port)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
