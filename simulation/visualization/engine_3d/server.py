"""Serve only the viewer's own assets and a bounded set of simulation sessions."""

import json
import mimetypes
import secrets
from collections import OrderedDict
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock

from .runtime import EngineSession

ROOT = Path(__file__).parent
ASSETS = {
    "/": "index.html",
    "/style.css": "style.css",
    "/app.js": "app.js",
    "/model.js": "model.js",
    "/viewer.js": "viewer.js",
    "/vendor/three.min.js": "vendor/three.min.js",
    "/vendor/inter.woff2": "vendor/inter.woff2",
    "/vendor/INTER-LICENSE.txt": "vendor/INTER-LICENSE.txt",
    "/vendor/THREE-LICENSE.txt": "vendor/THREE-LICENSE.txt",
}


class EngineServer(ThreadingHTTPServer):
    """Serialize access to each service and evict old tabs in LRU order."""

    def __init__(self, address: tuple[str, int]) -> None:
        super().__init__(address, ViewerHandler)
        self.sessions: OrderedDict[str, EngineSession] = OrderedDict()
        self.lock = Lock()

    def update(self, data: dict) -> dict:
        with self.lock:
            if data == {"new": True}:
                session = EngineSession()
                key = secrets.token_urlsafe(24)
                self.sessions[key] = session
                if len(self.sessions) > 8:
                    self.sessions.popitem(last=False)[1].close()
                return {"id": key, **session.initial()}
            key = data.pop("id")
            self.sessions.move_to_end(key)
            return self.sessions[key].advance(**data)

    def server_close(self) -> None:
        super().server_close()
        with self.lock:
            for session in self.sessions.values():
                session.close()
            self.sessions.clear()


class ViewerHandler(BaseHTTPRequestHandler):
    server: EngineServer

    def _send(self, content: bytes, mime: str) -> None:
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self) -> None:
        asset = ASSETS.get(self.path.partition("?")[0])
        if not asset:
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        # Windows MIME registries can associate .js with text/plain.
        mime = (
            "text/javascript"
            if asset.endswith(".js")
            else mimetypes.guess_type(asset)[0] or "application/octet-stream"
        )
        self._send((ROOT / asset).read_bytes(), mime)

    def do_POST(self) -> None:
        if self.path != "/api/simulation":
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        if self.headers.get_content_type() != "application/json":
            self.send_error(HTTPStatus.UNSUPPORTED_MEDIA_TYPE)
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 1024:
                raise ValueError
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise TypeError
            payload = self.server.update(data)
        except (ValueError, KeyError, TypeError):
            self.send_error(HTTPStatus.BAD_REQUEST)
            return
        self._send(json.dumps(payload, allow_nan=False).encode(), "application/json")

    def log_request(self, code="-", size="-") -> None:
        if code != HTTPStatus.OK:
            super().log_request(code, size)
