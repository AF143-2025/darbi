"""Start an isolated DARBI server for the test session when none is running.

This prevents false-green CI runs where every API test silently skips.
External map providers are pointed at a dead local address so tests are
deterministic and never depend on Nominatim/OSRM/Google availability;
the server's documented fallback paths are exercised instead.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE_URL = os.environ.get("DARBI_BASE_URL", "http://127.0.0.1:18086").rstrip("/")
os.environ.setdefault("DARBI_BASE_URL", BASE_URL)


def _healthy() -> bool:
    try:
        with urllib.request.urlopen(f"{BASE_URL}/api/v1/health", timeout=2) as resp:
            return resp.status == 200
    except Exception:
        return False


_proc: subprocess.Popen | None = None
_tmpdir: tempfile.TemporaryDirectory | None = None


def pytest_sessionstart(session) -> None:  # noqa: ANN001
    global _proc, _tmpdir
    if _healthy():
        return
    from urllib.parse import urlparse

    port = urlparse(BASE_URL).port or 18086
    _tmpdir = tempfile.TemporaryDirectory(prefix="darbi-test-")
    env = dict(os.environ)
    env.update({
        "DARBI_ENV": "development",
        "DARBI_OTP_PEPPER": "test-only-pepper",
        "OSRM_BASE_URL": "http://127.0.0.1:9",
        "NOMINATIM_BASE_URL": "http://127.0.0.1:9",
        "PHOTON_BASE_URL": "http://127.0.0.1:9",
    })
    env.pop("GOOGLE_MAPS_API_KEY", None)
    _proc = subprocess.Popen(
        [sys.executable, "-m", "darbi_server", "--host", "127.0.0.1",
         "--port", str(port), "--db", str(Path(_tmpdir.name) / "darbi_test.db")],
        cwd=ROOT, env=env,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    deadline = time.time() + 20
    while time.time() < deadline:
        if _healthy():
            return
        if _proc.poll() is not None:
            break
        time.sleep(0.25)
    raise RuntimeError(f"Isolated DARBI test server failed to start at {BASE_URL}")


def pytest_sessionfinish(session, exitstatus) -> None:  # noqa: ANN001
    if _proc is not None:
        _proc.terminate()
        try:
            _proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            _proc.kill()
    if _tmpdir is not None:
        _tmpdir.cleanup()
