"""Shared HTTP, SSE, auth, and Chrome CDP helpers for DARBI QA test suite."""

from __future__ import annotations

import base64
import hashlib
import http.client
import json
import os
import queue
import random
import socket
import struct
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

WORKSPACE_DIR = Path(__file__).resolve().parent.parent
WEB_PREVIEW_DIR = WORKSPACE_DIR / "web_preview"
TESTS_DIR = Path(__file__).resolve().parent
SCREENSHOTS_DIR = TESTS_DIR / "screenshots"

DEFAULT_BASE_URL = os.environ.get("DARBI_BASE_URL", "http://127.0.0.1:8085").rstrip("/")
ADMIN_EMAIL = os.environ.get("DARBI_ADMIN_EMAIL", "admin@darbi.iq")
ADMIN_PASSWORD = os.environ.get("DARBI_ADMIN_PASSWORD", "darbi2026")
CHROME_PATH = Path(os.environ.get(
    "DARBI_CHROME_PATH",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe" if os.name == "nt" else "/usr/bin/google-chrome",
))

# Realistic Baghdad coordinates (Al-Karrada <-> Al-Mansour <-> Al-Jadriya)
KARRADA_COORDS = (33.3050, 44.4250)
MANSOUR_COORDS = (33.3150, 44.3500)
JADRIYA_COORDS = (33.2750, 44.3800)


def unique_iraqi_phone() -> str:
    """Generate a unique valid Iraqi mobile number in 077/078/079 range."""
    prefix = random.choice(["077", "078", "079"])
    suffix = f"{random.randint(10000000, 99999999)}"
    return f"{prefix}{suffix}"


def api_request(
    method: str,
    path: str,
    *,
    base_url: str = DEFAULT_BASE_URL,
    token: str | None = None,
    json_body: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = 10.0,
) -> tuple[int, dict[str, Any] | str, dict[str, str]]:
    """Perform an HTTP request against the DARBI server and return (status, body, headers)."""
    url = path if path.startswith("http") else f"{base_url}{path}"
    req_headers: dict[str, str] = {
        "Accept": "application/json",
    }
    if token:
        req_headers["Authorization"] = f"Bearer {token}"
    if headers:
        req_headers.update(headers)

    data: bytes | None = None
    if json_body is not None:
        req_headers.setdefault("Content-Type", "application/json")
        data = json.dumps(json_body).encode("utf-8")

    req = urllib.request.Request(url, data=data, headers=req_headers, method=method.upper())
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            resp_headers = {k.lower(): v for k, v in resp.headers.items()}
            try:
                parsed: dict[str, Any] | str = json.loads(raw) if raw else {}
            except json.JSONDecodeError:
                parsed = raw
            return resp.status, parsed, resp_headers
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        resp_headers = {k.lower(): v for k, v in exc.headers.items()}
        try:
            parsed = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            parsed = raw
        return exc.code, parsed, resp_headers


def wait_for_server(base_url: str = DEFAULT_BASE_URL, timeout_sec: float = 10.0) -> bool:
    """Poll /api/v1/health until server responds HTTP 200 or timeout expires."""
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        try:
            status, body, _ = api_request("GET", "/api/v1/health", base_url=base_url, timeout=2.0)
            if status == 200 and isinstance(body, dict) and body.get("success") is True:
                return True
        except Exception:
            pass
        time.sleep(0.25)
    return False


def extract_otp(resp_body: Any, fallback: str = "1234") -> str:
    """Extract sandbox OTP from request-otp response payload if provided."""
    if isinstance(resp_body, dict):
        data = resp_body.get("data")
        if isinstance(data, dict):
            for key in ("demo_otp", "otp", "sandbox_otp", "code"):
                if data.get(key):
                    return str(data[key])
        for key in ("demo_otp", "otp"):
            if resp_body.get(key):
                return str(resp_body[key])
    return fallback


def login_admin(
    base_url: str = DEFAULT_BASE_URL,
    email: str = ADMIN_EMAIL,
    password: str = ADMIN_PASSWORD,
) -> tuple[str, dict[str, Any]]:
    """Authenticate as admin and return (token, user_data)."""
    status, body, _ = api_request(
        "POST",
        "/api/v1/admin/auth/login",
        base_url=base_url,
        json_body={"email": email, "password": password},
    )
    assert status == 200, f"Admin login failed ({status}): {body}"
    assert isinstance(body, dict) and body.get("success") is True, f"Unexpected admin login payload: {body}"
    data = body["data"]
    token = data["token"]
    assert token, "Admin login did not return a Bearer token"
    return token, data


def login_customer(
    phone: str | None = None,
    name: str = "اختبار زبون",
    base_url: str = DEFAULT_BASE_URL,
) -> tuple[str, dict[str, Any]]:
    """Register/login a customer via OTP and return (token, auth_data)."""
    target_phone = phone or unique_iraqi_phone()
    s1, b1, _ = api_request(
        "POST",
        "/api/v1/customer/auth/request-otp",
        base_url=base_url,
        json_body={"phone": target_phone},
    )
    assert s1 == 200, f"Customer request-otp failed ({s1}): {b1}"
    otp = extract_otp(b1)

    s2, b2, _ = api_request(
        "POST",
        "/api/v1/customer/auth/verify-otp",
        base_url=base_url,
        json_body={"phone": target_phone, "otp": otp, "name": name},
    )
    assert s2 == 200, f"Customer verify-otp failed ({s2}): {b2}"
    assert isinstance(b2, dict) and b2.get("success") is True, f"Unexpected verify-otp payload: {b2}"
    return b2["data"]["token"], b2["data"]


def register_and_approve_captain(
    admin_token: str,
    *,
    base_url: str = DEFAULT_BASE_URL,
    vehicle_category_id: int = 1,
    name: str = "كابتن اختبار",
    phone: str | None = None,
    plate_number: str | None = None,
    lat: float = KARRADA_COORDS[0],
    lng: float = KARRADA_COORDS[1],
    go_online: bool = True,
) -> tuple[str, int, dict[str, Any]]:
    """Register a new captain, approve KYC as admin, authenticate via OTP, and optionally go online."""
    cap_phone = phone or unique_iraqi_phone()
    plate = plate_number or f"{random.randint(10000, 99999)} ب"
    s_otp, b_otp, _ = api_request(
        "POST", "/api/v1/captain/auth/request-otp", base_url=base_url, json_body={"phone": cap_phone}
    )
    assert s_otp == 200, f"Captain request-otp failed ({s_otp}): {b_otp}"
    reg_payload = {
        "otp": extract_otp(b_otp),
        "national_id_number": "199001010000",
        "license_number": "BG-100000",
        "gender": "male",
        "name": name,
        "phone": cap_phone,
        "vehicle_category_id": vehicle_category_id,
        "brand": "تويوتا",
        "make": "تويوتا",
        "model": "كامري",
        "year": 2023,
        "color": "أبيض",
        "plate_number": plate,
        "documents": {
            "national_id": "data:image/png;base64,iVBORw0KGgo=",
            "driver_license": "data:image/png;base64,iVBORw0KGgo=",
            "vehicle_registration": "data:image/png;base64,iVBORw0KGgo=",
            "profile_photo": "data:image/png;base64,iVBORw0KGgo=",
        },
    }
    s_reg, b_reg, _ = api_request(
        "POST",
        "/api/v1/captain/auth/register",
        base_url=base_url,
        json_body=reg_payload,
    )
    assert s_reg in (200, 201), f"Captain register failed ({s_reg}): {b_reg}"
    reg_data = b_reg["data"] if isinstance(b_reg, dict) else {}

    # Resolve captain_id
    captain_id = (
        reg_data.get("captain_id")
        or (reg_data.get("captain") or {}).get("id")
        or reg_data.get("id")
    )
    if not captain_id:
        _, kyc_body, _ = api_request("GET", "/api/v1/admin/kyc", base_url=base_url, token=admin_token)
        for item in kyc_body.get("data", []):
            if cap_phone[-8:] in str(item.get("phone", "")) or item.get("name") == name:
                captain_id = item.get("captain_id") or item.get("id")
                break
    assert captain_id, f"Could not resolve captain_id from register/kyc: {b_reg}"

    # Admin approves KYC
    s_dec, b_dec, _ = api_request(
        "POST",
        f"/api/v1/admin/kyc/{captain_id}/decision",
        base_url=base_url,
        token=admin_token,
        json_body={"decision": "approved", "reason": "QA verification approved"},
    )
    assert s_dec == 200, f"Admin KYC approval failed ({s_dec}): {b_dec}"

    # Captain login via OTP (or use token from register if returned and valid after approval)
    s_req, b_req, _ = api_request(
        "POST",
        "/api/v1/captain/auth/request-otp",
        base_url=base_url,
        json_body={"phone": cap_phone},
    )
    assert s_req == 200, f"Captain request-otp failed ({s_req}): {b_req}"
    otp = extract_otp(b_req)

    s_ver, b_ver, _ = api_request(
        "POST",
        "/api/v1/captain/auth/verify-otp",
        base_url=base_url,
        json_body={"phone": cap_phone, "otp": otp},
    )
    assert s_ver == 200, f"Captain verify-otp failed ({s_ver}): {b_ver}"
    cap_token = b_ver["data"]["token"]

    if go_online:
        s_on, b_on, _ = api_request(
            "POST",
            "/api/v1/captain/status",
            base_url=base_url,
            token=cap_token,
            json_body={"is_online": True, "lat": lat, "lng": lng},
        )
        assert s_on == 200, f"Captain go_online failed ({s_on}): {b_on}"

    return cap_token, int(captain_id), {"phone": cap_phone, "plate": plate, "auth": b_ver["data"]}


class SSEStreamClient:
    """Background SSE listener using Python stdlib http.client."""

    def __init__(
        self,
        token: str,
        base_url: str = DEFAULT_BASE_URL,
        last_event_id: str | None = None,
    ) -> None:
        self.token = token
        self.base_url = base_url
        self.last_event_id = last_event_id
        self.events: queue.Queue[dict[str, Any]] = queue.Queue()
        self.connected = threading.Event()
        self.error: Exception | None = None
        self._stop = threading.Event()
        self._conn: http.client.HTTPConnection | http.client.HTTPSConnection | None = None
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self, wait_connected: float = 3.0) -> "SSEStreamClient":
        self._thread.start()
        if not self.connected.wait(timeout=wait_connected):
            raise TimeoutError(f"SSE stream did not connect within {wait_connected}s (err={self.error})")
        return self

    def stop(self) -> None:
        self._stop.set()
        if self._conn is not None:
            try:
                self._conn.close()
            except Exception:
                pass
        self._thread.join(timeout=2.0)

    def _run(self) -> None:
        parsed = urllib.parse.urlparse(self.base_url)
        host = parsed.hostname or "127.0.0.1"
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        path = f"{parsed.path}/api/v1/events/stream"
        headers = {
            "Accept": "text/event-stream",
            "Cache-Control": "no-cache",
            "Authorization": f"Bearer {self.token}",
        }
        if self.last_event_id:
            headers["Last-Event-ID"] = self.last_event_id

        try:
            conn_cls = (
                http.client.HTTPSConnection
                if parsed.scheme == "https"
                else http.client.HTTPConnection
            )
            self._conn = conn_cls(host, port, timeout=10.0)
            self._conn.request("GET", path, headers=headers)
            resp = self._conn.getresponse()
            if resp.status != 200:
                self.error = RuntimeError(f"SSE HTTP {resp.status}")
                return
            self.connected.set()

            event_name = "message"
            event_id = None
            data_lines: list[str] = []

            while not self._stop.is_set():
                raw_line = resp.readline()
                if not raw_line:
                    break
                line = raw_line.decode("utf-8", errors="replace").rstrip("\r\n")
                if line == "":
                    if data_lines:
                        raw_data = "\n".join(data_lines)
                        try:
                            payload = json.loads(raw_data)
                        except json.JSONDecodeError:
                            payload = raw_data
                        self.events.put({"id": event_id, "event": event_name, "data": payload})
                        event_name = "message"
                        event_id = None
                        data_lines = []
                    continue
                if line.startswith(":"):
                    continue
                if line.startswith("id:"):
                    event_id = line[3:].strip()
                elif line.startswith("event:"):
                    event_name = line[6:].strip()
                elif line.startswith("data:"):
                    data_lines.append(line[5:].strip())
        except Exception as exc:
            if not self._stop.is_set():
                self.error = exc

    def wait_for_event(
        self,
        predicate: Any,
        timeout: float = 6.0,
    ) -> dict[str, Any]:
        deadline = time.time() + timeout
        buffered: list[dict[str, Any]] = []
        while time.time() < deadline:
            remaining = max(0.05, deadline - time.time())
            try:
                ev = self.events.get(timeout=min(0.3, remaining))
                if predicate(ev):
                    for item in buffered:
                        self.events.put(item)
                    return ev
                buffered.append(ev)
            except queue.Empty:
                continue
        for item in buffered:
            self.events.put(item)
        raise TimeoutError(f"Did not receive matching SSE event within {timeout}s; buffered={buffered}")


# ======================== Minimal Pure-Python Chrome CDP Driver ========================

class _CDPWebSocket:
    """Minimal RFC 6455 WebSocket client over stdlib socket for Chrome DevTools Protocol."""

    def __init__(self, ws_url: str, timeout: float = 15.0) -> None:
        parsed = urllib.parse.urlparse(ws_url)
        host = parsed.hostname or "127.0.0.1"
        port = parsed.port or 80
        path = parsed.path + (f"?{parsed.query}" if parsed.query else "")

        self.sock = socket.create_connection((host, port), timeout=timeout)
        key = base64.b64encode(os.urandom(16)).decode("ascii")
        handshake = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {host}:{port}\r\n"
            f"Upgrade: websocket\r\n"
            f"Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            f"Sec-WebSocket-Version: 13\r\n\r\n"
        )
        self.sock.sendall(handshake.encode("ascii"))
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise ConnectionError("WebSocket handshake closed prematurely")
            buf += chunk
        status_line = buf.split(b"\r\n", 1)[0].decode("ascii", errors="replace")
        if "101" not in status_line:
            raise ConnectionError(f"WebSocket upgrade failed: {status_line}")
        self._extra = buf.split(b"\r\n\r\n", 1)[1]

    def _recv_exact(self, n: int) -> bytes:
        chunks = []
        if self._extra:
            take = self._extra[:n]
            self._extra = self._extra[n:]
            chunks.append(take)
            n -= len(take)
        while n > 0:
            chunk = self.sock.recv(n)
            if not chunk:
                raise ConnectionError("WebSocket EOF")
            chunks.append(chunk)
            n -= len(chunk)
        return b"".join(chunks)

    def send_text(self, text: str) -> None:
        payload = text.encode("utf-8")
        mask = os.urandom(4)
        length = len(payload)
        header = bytearray([0x81])
        if length < 126:
            header.append(0x80 | length)
        elif length < 65536:
            header.append(0x80 | 126)
            header.extend(struct.pack("!H", length))
        else:
            header.append(0x80 | 127)
            header.extend(struct.pack("!Q", length))
        header.extend(mask)
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        self.sock.sendall(bytes(header) + masked)

    def recv_text(self, timeout: float | None = None) -> str | None:
        if timeout is not None:
            self.sock.settimeout(timeout)
        fragments: list[bytes] = []
        while True:
            b1, b2 = self._recv_exact(2)
            fin = (b1 & 0x80) != 0
            opcode = b1 & 0x0F
            masked = (b2 & 0x80) != 0
            length = b2 & 0x7F
            if length == 126:
                length = struct.unpack("!H", self._recv_exact(2))[0]
            elif length == 127:
                length = struct.unpack("!Q", self._recv_exact(8))[0]
            mask = self._recv_exact(4) if masked else b""
            data = self._recv_exact(length)
            if masked:
                data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
            if opcode == 0x8:  # Close
                return None
            if opcode == 0x9:  # Ping -> Pong
                self._send_pong(data)
                continue
            if opcode == 0xA:  # Pong
                continue
            fragments.append(data)
            if fin:
                return b"".join(fragments).decode("utf-8", errors="replace")

    def _send_pong(self, payload: bytes) -> None:
        mask = os.urandom(4)
        header = bytearray([0x8A, 0x80 | len(payload)])
        header.extend(mask)
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        self.sock.sendall(bytes(header) + masked)

    def close(self) -> None:
        try:
            self.sock.close()
        except Exception:
            pass


class ChromePage:
    """Lightweight CDP page controller for E2E testing and screenshots."""

    def __init__(
        self,
        browser: "HeadlessChromeBrowser",
        target_id: str,
        ws_url: str,
        browser_context_id: str | None = None,
    ) -> None:
        self.browser = browser
        self.target_id = target_id
        self.browser_context_id = browser_context_id
        self.ws = _CDPWebSocket(ws_url, timeout=20.0)
        self._seq = 0
        self.console_errors: list[str] = []
        self.exceptions: list[str] = []
        self.failed_responses: list[dict[str, Any]] = []

        self.call("Page.enable")
        self.call("Runtime.enable")
        self.call("Log.enable")
        self.call("Network.enable")

    def call(self, method: str, params: dict[str, Any] | None = None, timeout: float = 15.0) -> dict[str, Any]:
        self._seq += 1
        cmd_id = self._seq
        self.ws.send_text(json.dumps({"id": cmd_id, "method": method, "params": params or {}}))
        deadline = time.time() + timeout
        while time.time() < deadline:
            raw = self.ws.recv_text(timeout=max(0.2, deadline - time.time()))
            if raw is None:
                raise ConnectionError("CDP target closed")
            msg = json.loads(raw)
            if "id" not in msg:
                self._handle_event(msg)
                continue
            if msg["id"] == cmd_id:
                if "error" in msg:
                    raise RuntimeError(f"CDP {method} error: {msg['error']}")
                return msg.get("result", {})
        raise TimeoutError(f"CDP call {method} timed out after {timeout}s")

    def _handle_event(self, msg: dict[str, Any]) -> None:
        m = msg.get("method", "")
        p = msg.get("params", {})
        if m == "Runtime.exceptionThrown":
            details = p.get("exceptionDetails", {})
            desc = details.get("exception", {}).get("description") or details.get("text", "Exception")
            self.exceptions.append(str(desc))
        elif m == "Runtime.consoleAPICalled" and p.get("type") == "error":
            args = [str(a.get("value", a.get("description", ""))) for a in p.get("args", [])]
            self.console_errors.append(" ".join(args))
        elif m == "Network.responseReceived":
            resp = p.get("response", {})
            if resp.get("status", 200) >= 500:
                self.failed_responses.append({"url": resp.get("url"), "status": resp.get("status")})

    def drain_events(self, wait_ms: int = 250) -> None:
        deadline = time.time() + (wait_ms / 1000.0)
        while time.time() < deadline:
            try:
                raw = self.ws.recv_text(timeout=0.08)
                if raw is None:
                    break
                msg = json.loads(raw)
                if "id" not in msg:
                    self._handle_event(msg)
            except (TimeoutError, socket.timeout):
                break

    def set_viewport(self, width: int, height: int, mobile: bool = False) -> None:
        self.call(
            "Emulation.setDeviceMetricsOverride",
            {
                "width": width,
                "height": height,
                "deviceScaleFactor": 2 if mobile else 1,
                "mobile": mobile,
            },
        )

    def set_geolocation(self, lat: float, lng: float, accuracy: float = 10.0) -> None:
        gp_params: dict[str, Any] = {"permissions": ["geolocation"], "origin": DEFAULT_BASE_URL}
        if self.browser_context_id:
            gp_params["browserContextId"] = self.browser_context_id
        self.call("Browser.grantPermissions", gp_params)
        self.call(
            "Emulation.setGeolocationOverride",
            {"latitude": lat, "longitude": lng, "accuracy": accuracy},
        )

    def clear_geolocation(self) -> None:
        rp_params: dict[str, Any] = {}
        if self.browser_context_id:
            rp_params["browserContextId"] = self.browser_context_id
        self.call("Browser.resetPermissions", rp_params)
        self.call("Emulation.clearGeolocationOverride")

    def goto(self, url: str, wait_sec: float = 1.5) -> None:
        self.call("Page.navigate", {"url": url})
        time.sleep(wait_sec)
        self.drain_events(300)

    def eval_js(self, expr: str, await_promise: bool = True) -> Any:
        res = self.call(
            "Runtime.evaluate",
            {
                "expression": expr,
                "returnByValue": True,
                "awaitPromise": await_promise,
            },
        )
        if "exceptionDetails" in res:
            raise RuntimeError(f"JS eval error: {res['exceptionDetails']}")
        return res.get("result", {}).get("value")

    def wait_until(self, js_predicate: str, timeout: float = 10.0, poll: float = 0.25) -> Any:
        deadline = time.time() + timeout
        last_val = None
        while time.time() < deadline:
            self.drain_events(50)
            last_val = self.eval_js(js_predicate)
            if last_val:
                return last_val
            time.sleep(poll)
        raise TimeoutError(f"Condition not met within {timeout}s: {js_predicate}; last={last_val}")

    def screenshot(self, path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        res = self.call("Page.captureScreenshot", {"format": "png"})
        path.write_bytes(base64.b64decode(res["data"]))
        return path

    def close(self) -> None:
        self.ws.close()
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{self.browser.port}/json/close/{self.target_id}", timeout=2)
        except Exception:
            pass


class HeadlessChromeBrowser:
    """Launch and manage an isolated headless Google Chrome instance for CDP E2E tests."""

    def __init__(self) -> None:
        if not CHROME_PATH.exists():
            raise FileNotFoundError(f"Chrome executable not found at {CHROME_PATH}")
        self._tmpdir = tempfile.TemporaryDirectory(prefix="darbi_chrome_")
        self.port = self._free_port()
        self.proc = subprocess.Popen(
            [
                str(CHROME_PATH),
                "--headless=new",
                "--no-sandbox",
                f"--remote-debugging-port={self.port}",
                f"--user-data-dir={self._tmpdir.name}",
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-gpu",
                "--disable-background-networking",
                "about:blank",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        deadline = time.time() + 20.0
        while time.time() < deadline:
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/json/version", timeout=1) as r:
                    if r.status == 200:
                        return
            except Exception:
                time.sleep(0.2)
        raise TimeoutError("Chrome CDP endpoint did not start in time")

    @staticmethod
    def _free_port() -> int:
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            return int(s.getsockname()[1])

    def new_page(self, incognito: bool = True) -> ChromePage:
        # Use separate BrowserContext when incognito=True so localStorage never leaks across apps
        ctx_id: str | None = None
        if incognito:
            with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/json/version", timeout=2) as r:
                browser_ws = json.loads(r.read().decode())["webSocketDebuggerUrl"]
            bws = _CDPWebSocket(browser_ws)
            try:
                bws.send_text(json.dumps({"id": 1, "method": "Target.createBrowserContext"}))
                ctx_msg = json.loads(bws.recv_text(timeout=5) or "{}")
                ctx_id = ctx_msg["result"]["browserContextId"]
                bws.send_text(
                    json.dumps(
                        {
                            "id": 2,
                            "method": "Target.createTarget",
                            "params": {"url": "about:blank", "browserContextId": ctx_id},
                        }
                    )
                )
                t_msg = json.loads(bws.recv_text(timeout=5) or "{}")
                target_id = t_msg["result"]["targetId"]
            finally:
                bws.close()
        else:
            req = urllib.request.Request(
                f"http://127.0.0.1:{self.port}/json/new?about:blank",
                method="PUT",
            )
            with urllib.request.urlopen(req, timeout=5) as r:
                target_id = json.loads(r.read().decode())["id"]

        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/json/list", timeout=5) as r:
            targets = json.loads(r.read().decode())
        match = next((t for t in targets if t.get("id") == target_id), None)
        assert match and match.get("webSocketDebuggerUrl"), f"Target {target_id} missing ws URL"
        return ChromePage(self, target_id, match["webSocketDebuggerUrl"], browser_context_id=ctx_id)

    def close(self) -> None:
        try:
            self.proc.terminate()
            self.proc.wait(timeout=5)
        except Exception:
            try:
                self.proc.kill()
            except Exception:
                pass
        self._tmpdir.cleanup()
