"""Authentication, global (E.164) phone normalization, OTP, and token utilities."""

from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
import threading
import time
from collections import deque
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .config import BASE_DIR, default_country_code, normalize_country_code

# Legacy Iraqi-mobile pattern, kept for backwards compatibility. New code
# should use normalize_phone() / E164_PHONE_RE: numbers are accepted
# worldwide in E.164, with local-format convenience for the configured
# default country (DARBI_DEFAULT_COUNTRY_CODE, default +964).
IRAQI_PHONE_RE = re.compile(r"^(\+964|0)?7[3-9][0-9]{8}$")
E164_PHONE_RE = re.compile(r"^\+[1-9][0-9]{6,14}$")  # + then 7-15 digits total
_OTP_SECRET_LOCK = threading.Lock()
_CACHED_OTP_SECRET: bytes | None = None
_OTP_SECRET_FILE = BASE_DIR / ".otp_secret"


def _get_otp_secret() -> bytes:
    global _CACHED_OTP_SECRET
    env_pepper = os.environ.get("DARBI_OTP_PEPPER", "").strip()
    if env_pepper:
        return env_pepper.encode("utf-8")

    with _OTP_SECRET_LOCK:
        if _CACHED_OTP_SECRET is not None:
            return _CACHED_OTP_SECRET
        if _OTP_SECRET_FILE.is_file():
            raw = _OTP_SECRET_FILE.read_bytes().strip()
            if len(raw) >= 16:
                _CACHED_OTP_SECRET = raw
                return _CACHED_OTP_SECRET

        generated = secrets.token_hex(32).encode("ascii")
        _OTP_SECRET_FILE.parent.mkdir(parents=True, exist_ok=True)
        try:
            fd = os.open(str(_OTP_SECRET_FILE), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            try:
                os.write(fd, generated)
            finally:
                os.close(fd)
            _CACHED_OTP_SECRET = generated
        except FileExistsError:
            _CACHED_OTP_SECRET = _OTP_SECRET_FILE.read_bytes().strip()
        return _CACHED_OTP_SECRET


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter keyed by endpoint/IP/account."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = {}

    def check_and_record(self, key: str, limit: int, window_seconds: int) -> int | None:
        """Record an event; returns Retry-After seconds (>= 1) if limit exceeded, else None."""
        now = time.monotonic()
        cutoff = now - float(window_seconds)
        with self._lock:
            q = self._buckets.get(key)
            if q is None:
                q = deque()
                self._buckets[key] = q
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= limit:
                retry_after = max(1, int(window_seconds - (now - q[0])) + 1)
                return retry_after
            q.append(now)
            if len(self._buckets) > 10_000:
                stale = [k for k, vals in self._buckets.items() if not vals or vals[-1] <= cutoff]
                for sk in stale:
                    self._buckets.pop(sk, None)
            return None

    def is_limited(self, key: str, limit: int, window_seconds: int) -> int | None:
        """Check whether key has already hit limit without recording a new failure."""
        now = time.monotonic()
        cutoff = now - float(window_seconds)
        with self._lock:
            q = self._buckets.get(key)
            if not q:
                return None
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= limit:
                return max(1, int(window_seconds - (now - q[0])) + 1)
            return None

    def record(self, key: str, window_seconds: int) -> None:
        now = time.monotonic()
        cutoff = now - float(window_seconds)
        with self._lock:
            q = self._buckets.setdefault(key, deque())
            while q and q[0] <= cutoff:
                q.popleft()
            q.append(now)

    def clear(self, key: str) -> None:
        with self._lock:
            self._buckets.pop(key, None)


RATE_LIMITER = SlidingWindowRateLimiter()


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def utc_now_iso() -> str:
    return utc_now().strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(ts: str | None) -> datetime | None:
    if not ts:
        return None
    clean = ts.replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(clean)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return None


def _is_iraqi_mobile_national(national: str) -> bool:
    """Iraqi mobile national number: 7[3-9] + 8 digits (no trunk 0)."""
    return re.fullmatch(r"7[3-9][0-9]{8}", national) is not None


def normalize_phone(phone: str, default_cc: str | None = None) -> str | None:
    """Normalize a phone number to E.164 (+<country><national>), or None.

    Accepted, worldwide:
      * E.164 international: ``+971501234567``, ``+14155552671``,
        ``+442071234567`` (``+`` then 7-15 digits, first non-zero);
        ``00`` international prefix and spaces/-/( ) separators allowed.
      * International digits without ``+`` for the default country,
        e.g. ``9647701234567`` under the +964 default.
      * Local format for the configured default country
        (DARBI_DEFAULT_COUNTRY_CODE, default +964): trunk-0 form
        ``07701234567`` / ``0501234567`` (AE) and bare national form
        ``7701234567`` / ``501234567``. Under the Iraqi default the
        national part must be a valid Iraqi mobile (7[3-9]xxxxxxxx),
        exactly as before; other defaults accept a 7+ digit national
        number whose E.164 total stays within 15 digits.
    Anything else (letters, too short/long, ``+0...``, bare short codes
    such as ``12345``) is rejected.
    """
    raw = re.sub(r"[\s\-().]", "", str(phone or "").strip())
    if not raw:
        return None
    cc = normalize_country_code(default_cc) if default_cc else default_country_code()
    cc_digits = cc[1:]

    if raw.startswith("00"):
        raw = "+" + raw[2:]
    if raw.startswith("+"):
        return raw if E164_PHONE_RE.match(raw) else None
    if not raw.isdigit():
        return None
    digits = raw

    def _with_cc(national: str) -> str | None:
        candidate = cc + national
        return candidate if E164_PHONE_RE.match(candidate) else None

    if digits.startswith("0"):
        # Trunk-0 local format: strip exactly one leading 0.
        national = digits[1:]
        if cc == "+964":
            return _with_cc(national) if _is_iraqi_mobile_national(national) else None
        return _with_cc(national) if len(national) >= 6 else None
    if digits.startswith(cc_digits) and len(digits) > len(cc_digits):
        # International number for the default country written without +.
        national = digits[len(cc_digits):]
        if cc == "+964":
            if _is_iraqi_mobile_national(national):
                return "+" + digits
        elif len(national) >= 7 and E164_PHONE_RE.match("+" + digits):
            return "+" + digits
        # Fall through: it may still be a bare national number that
        # merely starts with the calling-code digits.
    if cc == "+964":
        return _with_cc(digits) if _is_iraqi_mobile_national(digits) else None
    # Bare national number for a non-Iraqi default country. Require 7+
    # digits so short codes / fragments are never promoted to a number.
    return _with_cc(digits) if len(digits) >= 7 else None


def normalize_iraqi_phone(phone: str) -> str | None:
    """Backwards-compatible alias: now global E.164 normalization.

    Iraqi local/intl forms normalize exactly as before under the default
    +964 configuration; other countries' E.164 numbers are also accepted.
    """
    return normalize_phone(phone)


def hash_password(password: str, salt: str | None = None) -> str:
    salt_hex = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_hex.encode("utf-8"), 120_000)
    return f"pbkdf2_sha256${salt_hex}${digest.hex()}"


def verify_password(password: str, stored_hash: str | None) -> bool:
    if not stored_hash or "$" not in stored_hash:
        return False
    parts = stored_hash.split("$", 2)
    if len(parts) != 3 or parts[0] != "pbkdf2_sha256":
        return False
    _, salt_hex, expected_hex = parts
    candidate = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_hex.encode("utf-8"), 120_000).hex()
    return hmac.compare_digest(candidate, expected_hex)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def generate_token() -> tuple[str, str]:
    raw_token = "drb_" + secrets.token_urlsafe(32)
    return raw_token, hash_token(raw_token)


def generate_otp_code() -> str:
    return f"{secrets.randbelow(9000) + 1000:04d}"


def hash_otp(phone: str, role: str, otp: str) -> str:
    msg = f"{phone}:{role}:{otp}".encode("utf-8")
    return hmac.new(_get_otp_secret(), msg, hashlib.sha256).hexdigest()


def verify_otp_hash(phone: str, role: str, otp: str, stored_hash: str | None) -> bool:
    if not stored_hash:
        return False
    expected = hash_otp(phone, role, otp)
    return hmac.compare_digest(expected, str(stored_hash))


def issue_registration_grant(conn: Any, phone: str, role: str = "captain", ttl_seconds: int = 900) -> str:
    raw_grant = "reg_" + secrets.token_urlsafe(32)
    now = utc_now()
    expires = (now + timedelta(seconds=ttl_seconds)).strftime("%Y-%m-%dT%H:%M:%SZ")
    conn.execute(
        """
        INSERT INTO registration_grants (phone, role, token_hash, expires_at, created_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (phone, role, hash_token(raw_grant), expires, now.strftime("%Y-%m-%dT%H:%M:%SZ")),
    )
    return raw_grant


def validate_registration_grant(conn: Any, phone: str, raw_grant: str | None, role: str = "captain") -> bool:
    if not raw_grant or not str(raw_grant).strip():
        return False
    row = conn.execute(
        """
        SELECT id, expires_at, used_at FROM registration_grants
        WHERE token_hash = ? AND phone = ? AND role = ?
        """,
        (hash_token(str(raw_grant).strip()), phone, role),
    ).fetchone()
    if not row or row["used_at"] is not None:
        return False
    exp = parse_iso(row["expires_at"])
    if exp and utc_now() > exp:
        return False
    return True


def consume_registration_grant(conn: Any, phone: str, raw_grant: str | None, role: str = "captain") -> bool:
    if not raw_grant or not str(raw_grant).strip():
        return False
    now_iso = utc_now_iso()
    cur = conn.execute(
        """
        UPDATE registration_grants
        SET used_at = ?
        WHERE token_hash = ? AND phone = ? AND role = ? AND used_at IS NULL AND expires_at >= ?
        """,
        (now_iso, hash_token(str(raw_grant).strip()), phone, role, now_iso),
    )
    return cur.rowcount == 1


def issue_auth_token(conn: Any, user_id: int, role: str, name: str = "api", ttl_days: int = 30) -> str:
    raw_token, token_hash = generate_token()
    now = utc_now()
    expires = (now + timedelta(days=ttl_days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    conn.execute(
        """
        INSERT INTO auth_tokens (user_id, role, name, token_hash, last_used_at, expires_at, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (user_id, role, name, token_hash, utc_now_iso(), expires, utc_now_iso()),
    )
    return raw_token


def resolve_token_user(conn: Any, raw_token: str | None) -> dict[str, Any] | None:
    if not raw_token:
        return None
    token_hash = hash_token(raw_token.strip())
    row = conn.execute(
        """
        SELECT u.*, t.id AS token_id, t.expires_at AS token_expires_at
        FROM auth_tokens t
        JOIN users u ON u.id = t.user_id
        WHERE t.token_hash = ? AND u.deleted_at IS NULL
        """,
        (token_hash,),
    ).fetchone()
    if not row:
        return None
    exp = parse_iso(row["token_expires_at"])
    if exp and utc_now() > exp:
        return None
    if row["status"] != "active":
        return None
    return dict(row)


def revoke_token(conn: Any, raw_token: str | None) -> None:
    if not raw_token:
        return
    conn.execute("DELETE FROM auth_tokens WHERE token_hash = ?", (hash_token(raw_token.strip()),))
