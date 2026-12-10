"""Threaded HTTP/REST/SSE + Static Web Preview server for DARBI."""

from __future__ import annotations

import json
import mimetypes
import queue
import socket
import threading
import urllib.parse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from .config import WEB_PREVIEW_DIR, cors_allowed_origins, is_production, map_country_codes, service_area_bbox, trust_proxy_headers, validate_global_config
from .db import connect, init_db
from .dispatch import start_timeout_sweeper
from .events import BROKER, TICKET_MANAGER
from .http_utils import ApiError, fail, parse_json_body, require_auth
from .router import dispatch_api


class DarbiHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, server_address: tuple[str, int], db_path: str | None = None, web_dir: Path | None = None) -> None:
        self.db_path = db_path
        self.web_dir = (web_dir or WEB_PREVIEW_DIR).resolve()
        self.stop_event = threading.Event()
        super().__init__(server_address, DarbiRequestHandler)


class DarbiRequestHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def setup(self) -> None:
        super().setup()
        # Slowloris protection for header/body reads
        self.connection.settimeout(15.0)

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        pass

    def _send_cors_headers(self) -> None:
        origin = (self.headers.get("Origin") or "").strip().rstrip("/")
        allowed = cors_allowed_origins()
        if "*" in allowed:
            self.send_header("Access-Control-Allow-Origin", "*")
        elif origin and origin in allowed:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type, Accept, Accept-Language, X-App-Locale, Idempotency-Key, Last-Event-ID")
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Permissions-Policy", "geolocation=(self), camera=(), microphone=()")
        if is_production():
            self.send_header("Strict-Transport-Security", "max-age=31536000; includeSubDomains")

    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        try:
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            if status == 429 and isinstance(payload.get("data"), dict) and payload["data"].get("retry_after"):
                self.send_header("Retry-After", str(payload["data"]["retry_after"]))
            self._send_cors_headers()
            self.end_headers()
            self.wfile.write(raw)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            pass

    def do_OPTIONS(self) -> None:  # noqa: N802
        self.send_response(HTTPStatus.NO_CONTENT)
        self.send_header("Content-Length", "0")
        self._send_cors_headers()
        self.end_headers()

    def do_GET(self) -> None:  # noqa: N802
        self._handle_request("GET")

    def do_HEAD(self) -> None:  # noqa: N802
        self._handle_request("HEAD")

    def do_POST(self) -> None:  # noqa: N802
        self._handle_request("POST")

    def do_PUT(self) -> None:  # noqa: N802
        self._handle_request("PUT")

    def do_DELETE(self) -> None:  # noqa: N802
        self._handle_request("DELETE")

    def _handle_request(self, method: str) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)

        if path.rstrip("/") == "/api/v1/events/stream" and method == "GET":
            self._handle_sse(query)
            return

        if path.startswith("/api/"):
            body: dict[str, Any] = {}
            if method in ("POST", "PUT", "DELETE"):
                try:
                    length = int(self.headers.get("Content-Length", "0") or "0")
                except ValueError:
                    self._send_json(400, fail(400, "ترويسة Content-Length غير صالحة")[1])
                    return
                if length < 0:
                    self._send_json(400, fail(400, "ترويسة Content-Length غير صالحة")[1])
                    return
                if length > 5_000_000:
                    self._send_json(413, fail(413, "حجم الطلب كبير جداً")[1])
                    return
                try:
                    raw = self.rfile.read(length) if length > 0 else b""
                except (socket.timeout, TimeoutError, OSError):
                    self._send_json(408, fail(408, "انتهت مهلة قراءة الطلب", code="REQUEST_TIMEOUT")[1])
                    return
                try:
                    body = parse_json_body(raw)
                except ApiError as err:
                    self._send_json(err.status, fail(err.status, err.message)[1])
                    return

            client_ip = self.client_address[0] if self.client_address else "127.0.0.1"
            if trust_proxy_headers():
                forwarded = (self.headers.get("X-Forwarded-For") or "").split(",")[0].strip()
                if forwarded:
                    client_ip = forwarded
            conn = connect(self.server.db_path)
            try:
                status, payload = dispatch_api(conn, method, path, query, self.headers, body, client_ip=client_ip)
                self._send_json(status, payload)
            finally:
                conn.close()
            return

        if method in ("GET", "HEAD"):
            self._serve_static(path, head_only=(method == "HEAD"))
        else:
            self._send_json(405, fail(405, "Method Not Allowed")[1])

    def _handle_sse(self, query: dict[str, list[str]]) -> None:
        ticket_str = (query.get("ticket") or [None])[0]
        user_id: int
        user_role: str
        cap_id: int | None = None

        if ticket_str:
            ticket_info = TICKET_MANAGER.consume(ticket_str)
            if not ticket_info:
                self._send_json(401, fail(401, "تذكرة البث المباشر غير صالحة أو منتهية الصلاحية", code="UNAUTHENTICATED")[1])
                return
            user_id, user_role, cap_id = ticket_info
        else:
            conn = connect(self.server.db_path)
            try:
                user = require_auth(conn, self.headers, query=query)
                user_id = int(user["id"])
                user_role = user["role"]
                if user_role == "captain":
                    cap = conn.execute("SELECT id FROM captains WHERE user_id = ?", (user_id,)).fetchone()
                    cap_id = int(cap["id"]) if cap else None
            except ApiError as err:
                self._send_json(err.status, fail(err.status, err.message, code=err.code)[1])
                return
            finally:
                conn.close()

        self.connection.settimeout(30.0)
        last_id_raw = self.headers.get("Last-Event-ID") or (query.get("last_event_id") or [None])[0]
        last_id = int(last_id_raw) if last_id_raw and str(last_id_raw).isdigit() else None

        sub = BROKER.subscribe(user_id, user_role, captain_id=cap_id, last_event_id=last_id)
        try:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "keep-alive")
            self.send_header("X-Accel-Buffering", "no")
            self._send_cors_headers()
            self.end_headers()

            connected_frame = f"event: connected\ndata: {json.dumps({'user_id': user_id, 'role': user_role})}\n\n"
            self.wfile.write(connected_frame.encode("utf-8"))
            self.wfile.flush()

            while not self.server.stop_event.is_set():
                try:
                    frame = sub.q.get(timeout=15.0)
                    self.wfile.write(frame.encode("utf-8"))
                    self.wfile.flush()
                except queue.Empty:
                    self.wfile.write(b": keepalive\n\n")
                    self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            pass
        finally:
            BROKER.unsubscribe(sub.client_id)

    def _serve_static(self, path: str, head_only: bool = False) -> None:
        rel = path.lstrip("/") or "index.html"
        target = (self.server.web_dir / rel).resolve()
        if not target.is_relative_to(self.server.web_dir):
            self._send_json(403, fail(403, "Forbidden")[1])
            return
        if target.is_dir():
            target = target / "index.html"
        if not target.is_file():
            self._send_json(404, fail(404, "File not found")[1])
            return

        ctype, _ = mimetypes.guess_type(str(target))
        if target.suffix == ".html":
            ctype = "text/html; charset=utf-8"
        elif not ctype:
            ctype = "application/octet-stream"

        data = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self._send_cors_headers()
        if target.suffix == ".html":
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; script-src 'self' 'unsafe-inline' https://cdn.tailwindcss.com https://unpkg.com; "
                "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://unpkg.com; "
                "font-src 'self' data: https://fonts.gstatic.com; img-src 'self' data: blob: https:; "
                "connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'",
            )
        self.end_headers()
        if not head_only:
            self.wfile.write(data)


def create_server(host: str = "0.0.0.0", port: int = 8085, db_path: str | None = None) -> tuple[DarbiHTTPServer, threading.Thread]:
    # Fail closed on a malformed service-area / map-country config instead
    # of silently serving or rejecting the wrong geography.
    service_area_bbox()
    map_country_codes()
    validate_global_config()
    init_db(db_path)
    srv = DarbiHTTPServer((host, port), db_path=db_path)
    sweeper = start_timeout_sweeper(srv.stop_event, db_path=db_path)
    return srv, sweeper
