"""Static HTML, DOM, JS handler, and anti-mock audit tests for DARBI web_preview apps."""

from __future__ import annotations

import re
from html.parser import HTMLParser
from pathlib import Path

import pytest

from helpers import WEB_PREVIEW_DIR, WORKSPACE_DIR

pytestmark = pytest.mark.static

HTML_FILES = [
    ("index.html", "darbi_customer_token"),
    ("captain.html", "darbi_captain_token"),
    ("admin.html", "darbi_admin_token"),
]

VOID_TAGS = {
    "area", "base", "br", "col", "embed", "hr", "img", "input",
    "link", "meta", "param", "source", "track", "wbr",
}

OBSOLETE_PATCH_SCRIPTS = [
    "add_captain_onboarding.py",
    "apply_complete_transformation.py",
    "apply_customer_taxi_steps.py",
    "apply_real_google_map.py",
    "clean_captain_app.py",
    "enhance_admin_features.py",
    "enhance_captain_features.py",
    "enhance_customer_features.py",
    "fix_real_map_display.py",
    "unify_icons_gold.py",
    "update_desktop.py",
]

BANNED_PATTERNS = [
    (r"BroadcastChannel\s*\(", "Single-device BroadcastChannel must be removed"),
    (r"darbi_bus", "darbi_bus localStorage bus must be removed"),
    (r"darbi_active_booking", "localStorage darbi_active_booking hack must be removed"),
    (r"darbi_ride_status", "localStorage darbi_ride_status hack must be removed"),
    (r"simulateInstantAdminApproval", "Fake instant KYC approval must be removed"),
    (r"triggerPassengerReply", "Fake hardcoded chat reply simulator must be removed"),
    (r"addDemoPendingRide", "Demo pending ride generator must be removed"),
    (r"simulateTripStep", "Customer trip stage simulator must be removed"),
    (r"captain-radar-canvas", "Fake radar canvas must be replaced with real Leaflet map"),
    (r"captain-nav-canvas", "Fake nav canvas must be replaced with real Leaflet map"),
    (r"admin-map-canvas", "Fake admin radar canvas must be replaced with real Leaflet map"),
    (r"active-map-canvas", "Unused/broken active map canvas must be replaced with real Leaflet map"),
]


class _TagBalanceParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.stack: list[tuple[str, int]] = []
        self.errors: list[str] = []
        self.ids: set[str] = set()
        self.scripts: list[str] = []
        self.inline_handlers: list[tuple[int, str, str]] = []
        self._in_script = False
        self._script_buf: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        line = self.getpos()[0]
        attr_map = dict(attrs)
        if "id" in attr_map and attr_map["id"]:
            self.ids.add(attr_map["id"])
        for k, v in attrs:
            if k.lower().startswith("on") and v:
                self.inline_handlers.append((line, k.lower(), v))
        if t == "script" and not attr_map.get("src"):
            self._in_script = True
            self._script_buf = []
        if t not in VOID_TAGS:
            self.stack.append((t, line))

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        line = self.getpos()[0]
        if t == "script" and self._in_script:
            self.scripts.append("".join(self._script_buf))
            self._script_buf = []
            self._in_script = False
        if t in VOID_TAGS:
            return
        if not self.stack:
            self.errors.append(f"Unexpected closing </{t}> at line {line}")
            return
        top, open_line = self.stack[-1]
        if top == t:
            self.stack.pop()
        else:
            self.errors.append(f"Mismatched </{t}> at line {line}; expected </{top}> opened at {open_line}")

    def handle_data(self, data: str) -> None:
        if self._in_script:
            self._script_buf.append(data)


def test_workspace_cleanup_no_bak_or_obsolete_patch_scripts() -> None:
    """Stage 2 cleanup: no leftover .bak* files in web_preview or obsolete root patch scripts."""
    bak_files = [p.name for p in WEB_PREVIEW_DIR.glob("*.bak*")]
    assert not bak_files, f"Leftover backup files found in web_preview/: {bak_files}"

    leftover_scripts = [name for name in OBSOLETE_PATCH_SCRIPTS if (WORKSPACE_DIR / name).exists()]
    assert not leftover_scripts, f"Obsolete patch scripts still present in D:\\DARBI: {leftover_scripts}"


@pytest.mark.parametrize("filename,token_key", HTML_FILES)
def test_html_tag_balance_and_no_banned_mocks(filename: str, token_key: str) -> None:
    """Validate balanced HTML, absence of banned mock hacks, and required real-time/map primitives."""
    path = WEB_PREVIEW_DIR / filename
    assert path.exists(), f"Missing {path}"
    content = path.read_text(encoding="utf-8")

    parser = _TagBalanceParser()
    parser.feed(content)
    parser.close()

    assert not parser.errors, f"{filename} HTML tag errors: {parser.errors[:10]}"
    assert not parser.stack, f"{filename} unclosed HTML tags: {parser.stack[:10]}"

    for pattern, reason in BANNED_PATTERNS:
        matches = re.findall(pattern, content)
        assert not matches, f"{filename}: {reason} (found {pattern})"

    if filename == "admin.html":
        assert "darbi2026" not in content, "admin.html must NOT embed hardcoded admin password darbi2026"
        assert "fillDemoCredentials" not in content, "admin.html must NOT embed fillDemoCredentials()"

    assert token_key in content, f"{filename} must use isolated token storage key '{token_key}'"
    assert "leaflet" in content.lower(), f"{filename} must include Leaflet map library"
    assert "EventSource" in content or "/events/stream" in content, f"{filename} must subscribe to SSE stream"
    if filename in ("index.html", "captain.html"):
        assert "navigator.geolocation" in content, f"{filename} must integrate browser navigator.geolocation"


@pytest.mark.parametrize("filename,_token_key", HTML_FILES)
def test_inline_event_handlers_reference_declared_functions(filename: str, _token_key: str) -> None:
    """Verify every inline onclick/onsubmit/onchange function call resolves to a declared JS function."""
    path = WEB_PREVIEW_DIR / filename
    content = path.read_text(encoding="utf-8")
    parser = _TagBalanceParser()
    parser.feed(content)
    parser.close()

    script_text = "\n".join(parser.scripts)
    declared: set[str] = set()
    declared.update(re.findall(r"(?:async\s+)?function\s+([A-Za-z_$][\w$]*)\s*\(", script_text))
    declared.update(re.findall(r"(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?\(", script_text))
    declared.update(re.findall(r"(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?function\b", script_text))
    declared.update(re.findall(r"window\.([A-Za-z_$][\w$]*)\s*=", script_text))

    builtins = {
        "if", "for", "while", "switch", "return", "alert", "confirm", "prompt",
        "console", "event", "this", "window", "document", "history", "location",
        "parseInt", "parseFloat", "Number", "String", "Boolean", "Math", "Date",
        "JSON", "Array", "Object", "setTimeout", "clearTimeout", "encodeURIComponent",
    }

    missing: list[str] = []
    for line, attr, code in parser.inline_handlers:
        for fn in re.findall(r"(?<![.\w$])([A-Za-z_$][\w$]*)\s*\(", code):
            if fn in builtins:
                continue
            if fn not in declared:
                missing.append(f"L{line} {attr}: {fn}()")

    assert not missing, f"{filename} has inline handlers calling undeclared functions: {missing[:15]}"
