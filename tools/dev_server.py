"""Local dev server: stdlib HTTP -> API Gateway payload-2.0 event -> lambda_handler.

Dev-only, never deployed. Binds to 127.0.0.1. Live mode uses your local AWS_PROFILE.

    python tools/dev_server.py            # http://127.0.0.1:8000
"""

import base64
import os
import sys
import time
import uuid
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlsplit

SRC = Path(__file__).resolve().parents[1] / "src"
MAX_DEV_BODY_BYTES = 1_000_000  # API Gateway allows more; the handler enforces 4 KB itself
LAMBDA_TIMEOUT_MS = 25_000


def build_event(method: str, target: str, headers: dict[str, str], body: bytes) -> dict:
    """Build a minimal HTTP API payload-2.0 event, as API Gateway would."""
    parts = urlsplit(target)
    try:
        text, is_b64 = body.decode("utf-8"), False
    except UnicodeDecodeError:
        text, is_b64 = base64.b64encode(body).decode("ascii"), True
    return {
        "version": "2.0",
        "routeKey": "$default",
        "rawPath": parts.path,
        "rawQueryString": parts.query,
        "headers": {k.lower(): v for k, v in headers.items()},
        "requestContext": {"http": {"method": method, "path": parts.path}},
        "body": text if body else None,
        "isBase64Encoded": is_b64,
    }


class FakeContext:
    def __init__(self) -> None:
        self.aws_request_id = f"local-{uuid.uuid4()}"
        self._started = time.monotonic()

    def get_remaining_time_in_millis(self) -> int:
        return int(LAMBDA_TIMEOUT_MS - (time.monotonic() - self._started) * 1000)


def make_handler_class(lambda_handler):
    class DevHandler(BaseHTTPRequestHandler):
        server_version = "DrishtiRouteDev"
        sys_version = ""

        def _dispatch(self) -> None:
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_DEV_BODY_BYTES:
                self.send_error(413)
                return
            body = self.rfile.read(length) if length else b""
            event = build_event(self.command, self.path, dict(self.headers.items()), body)
            response = lambda_handler(event, FakeContext())
            payload = response.get("body", "").encode("utf-8")
            self.send_response(response["statusCode"])
            for name, value in response.get("headers", {}).items():
                self.send_header(name, value)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        do_GET = _dispatch
        do_POST = _dispatch

        def log_message(self, fmt: str, *args) -> None:
            # Method, path and status only; never bodies or client addresses.
            sys.stderr.write(f"{self.command} {urlsplit(self.path).path} -> {args[1]}\n")

    return DevHandler


def main() -> None:
    sys.path.insert(0, str(SRC))
    from handler import lambda_handler

    port = int(os.environ.get("DEV_SERVER_PORT", "8000"))
    server = HTTPServer(("127.0.0.1", port), make_handler_class(lambda_handler))
    print(f"DrishtiRoute dev server on http://127.0.0.1:{port} (Ctrl+C to stop)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
