"""Authentication, Iraqi phone normalization, OTP, and token utilities."""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

IRAQI_PHONE_RE = re.compile(r"^(\+964|0)?7[3-9][0-9]{8}$")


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


def normalize_iraqi_phone(phone: str) -> str | None:
    raw = (phone or "").strip()
    if not IRAQI_PHONE_RE.match(raw):
        return None
    digits = re.sub(r"[^0-9]", "", raw)
    if digits.startswith("964"):
        return "+" + digits
    if digits.startswith("07"):
        return "+964" + digits[1:]
    if digits.startswith("7"):
        return "+964" + digits
    return None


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
    return hashlib.sha256(f"{phone}:{role}:{otp}".encode("utf-8")).hexdigest()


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
