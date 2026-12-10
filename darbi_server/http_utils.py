"""Shared HTTP response, validation, and authentication helpers for DARBI handlers."""

from __future__ import annotations

import base64
import binascii
import ipaddress
import json
import math
import os
import re
import sqlite3
import urllib.parse
from typing import Any

from .config import in_service_area, is_production
from .security import resolve_token_user

_SAFE_DATA_URI_RE = re.compile(
    r"^data:(image/(?:png|jpeg|jpg|webp)|application/pdf);base64,([A-Za-z0-9+/=\s]+)$",
    re.IGNORECASE,
)
_SAFE_SANDBOX_DOC_RE = re.compile(r"^sandbox://verified/[A-Za-z0-9_.\-]+$")
_FORBIDDEN_DOC_FRAGMENTS = ("javascript:", "vbscript:", "data:text/", "data:image/svg", "<svg", "<script", "file://")


class ApiError(Exception):
    def __init__(self, status: int, message: str, code: str | None = None, data: Any = None, errors: Any = None) -> None:
        super().__init__(message)
        self.status = status
        self.message = message
        self.code = code
        self.data = data
        self.errors = errors


def ok(data: Any = None, message: str = "OK", status: int = 200) -> tuple[int, dict[str, Any]]:
    payload: dict[str, Any] = {"success": True, "message": message}
    if data is not None:
        payload["data"] = data
    return status, payload


def fail(status: int, message: str, code: str | None = None, data: Any = None, errors: Any = None) -> tuple[int, dict[str, Any]]:
    payload: dict[str, Any] = {"success": False, "message": message}
    if code:
        payload["code"] = code
    if data is not None:
        payload["data"] = data
    if errors is not None:
        payload["errors"] = errors
    return status, payload


def extract_bearer_token(headers: dict[str, str] | Any, query: dict[str, list[str]] | None = None,
                         allow_query_token: bool = True) -> str | None:
    auth = headers.get("Authorization") or headers.get("authorization") or ""
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    if allow_query_token and os.environ.get("DARBI_ALLOW_LEGACY_SSE_TOKEN", "0" if is_production() else "1") == "1":
        if query and "token" in query and query["token"]:
            return query["token"][0].strip()
    return None


def require_auth(conn: sqlite3.Connection, headers: dict[str, str] | Any, *roles: str,
                 query: dict[str, list[str]] | None = None) -> dict[str, Any]:
    token = extract_bearer_token(headers, query)
    user = resolve_token_user(conn, token)
    if not user:
        raise ApiError(401, "غير مصرح بالوصول، يرجى تسجيل الدخول", code="UNAUTHENTICATED")
    if roles and user["role"] not in roles:
        raise ApiError(403, "ليس لديك صلاحية تنفيذ هذا الإجراء", code="FORBIDDEN")
    return user


def require_captain(conn: sqlite3.Connection, user: dict[str, Any], require_approved: bool = False) -> dict[str, Any]:
    cap = conn.execute("SELECT * FROM captains WHERE user_id = ?", (user["id"],)).fetchone()
    if not cap:
        raise ApiError(403, "ملف الكابتن غير موجود", code="CAPTAIN_NOT_FOUND")
    if not cap["is_active"]:
        raise ApiError(403, "تم إيقاف حساب الكابتن", code="CAPTAIN_SUSPENDED")
    if require_approved and cap["verification_status"] != "approved":
        raise ApiError(403, "حساب الكابتن بانتظار موافقة الإدارة على الوثائق", code="KYC_NOT_APPROVED")
    return dict(cap)


def validate_lat_lng(lat: Any, lng: Any, label: str = "location") -> tuple[float, float]:
    """Validate a global WGS84 coordinate pair.

    Accepts numbers and numeric strings (query params); rejects booleans,
    None, non-numeric values, NaN/infinity, and anything outside
    lat -90..90 / lng -180..180. No country restriction is applied here;
    see require_in_service_area for the optional operator-configured area.
    """
    if isinstance(lat, bool) or isinstance(lng, bool) or lat is None or lng is None:
        raise ApiError(422, f"إحداثيات {label} غير صالحة", code="INVALID_COORDINATES")
    try:
        lat_f = float(lat)
        lng_f = float(lng)
    except (TypeError, ValueError) as exc:
        raise ApiError(422, f"إحداثيات {label} غير صالحة", code="INVALID_COORDINATES") from exc
    if not (math.isfinite(lat_f) and math.isfinite(lng_f)):
        raise ApiError(422, f"إحداثيات {label} غير صالحة", code="INVALID_COORDINATES")
    if not (-90.0 <= lat_f <= 90.0 and -180.0 <= lng_f <= 180.0):
        raise ApiError(422, f"إحداثيات {label} خارج النطاق الجغرافي الصحيح", code="INVALID_COORDINATES")
    return lat_f, lng_f


def require_in_service_area(lat: float, lng: float) -> None:
    """Reject a service request outside the operator-configured area.

    Global by default (DARBI_SERVICE_AREA unset/'global'); only rejects
    when the operator configured a bbox and the point lies outside it.
    """
    if not in_service_area(lat, lng):
        raise ApiError(422, "الموقع خارج منطقة خدمة داربي حالياً", code="OUTSIDE_SERVICE_AREA")


def parse_positive_float(val: Any, field: str, min_val: float = 0.0, max_val: float = 1e9) -> float:
    if isinstance(val, bool) or val is None:
        raise ApiError(422, f"قيمة {field} غير صالحة")
    try:
        num = float(val)
    except (TypeError, ValueError) as exc:
        raise ApiError(422, f"قيمة {field} غير صالحة") from exc
    if math.isnan(num) or math.isinf(num) or num < min_val or num > max_val:
        raise ApiError(422, f"قيمة {field} يجب أن تكون بين {min_val} و {max_val}")
    return num


def parse_int(val: Any, field: str, min_val: int | None = None, max_val: int | None = None) -> int:
    if isinstance(val, bool) or val is None:
        raise ApiError(422, f"قيمة {field} غير صالحة")
    try:
        if isinstance(val, int):
            num = val
        elif isinstance(val, str):
            clean = val.strip()
            if not re.fullmatch(r"-?\d+", clean):
                raise ValueError("not an integer string")
            num = int(clean)
        else:
            raise ValueError("unsupported int type")
    except (TypeError, ValueError) as exc:
        raise ApiError(422, f"قيمة {field} يجب أن تكون رقماً صحيحاً") from exc
    if min_val is not None and num < min_val:
        raise ApiError(422, f"قيمة {field} يجب أن لا تقل عن {min_val}")
    if max_val is not None and num > max_val:
        raise ApiError(422, f"قيمة {field} يجب أن لا تتجاوز {max_val}")
    return num


def _is_forbidden_ssrf_host(host: str) -> bool:
    h = host.strip().lower().rstrip(".")
    if not h or h == "localhost" or h.endswith((".localhost", ".local", ".internal", ".arpa")):
        return True
    try:
        ip = ipaddress.ip_address(h)
    except ValueError:
        return "." not in h
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def validate_document_url(raw_url: Any) -> str:
    if not isinstance(raw_url, str):
        raise ApiError(422, "رابط الوثيقة غير صالح")
    url = raw_url.strip()
    if not url or len(url) > 2_000_000:
        raise ApiError(422, "حجم أو رابط الوثيقة غير صالح")
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in url):
        raise ApiError(422, "رابط الوثيقة يحتوي على محارف غير مسموحة")

    lowered = url.lower()
    if any(bad in lowered for bad in _FORBIDDEN_DOC_FRAGMENTS):
        raise ApiError(422, "صيغة أو رابط الوثيقة غير آمن ومرفوض")

    if _SAFE_SANDBOX_DOC_RE.fullmatch(url):
        return url

    m_data = _SAFE_DATA_URI_RE.fullmatch(url)
    if m_data:
        mime = m_data.group(1).lower()
        b64_data = re.sub(r"\s+", "", m_data.group(2))
        try:
            decoded = base64.b64decode(b64_data, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ApiError(422, "بيانات ملف الوثيقة المشفر غير صالحة") from exc
        if len(decoded) < 4:
            raise ApiError(422, "حجم ملف الوثيقة غير صالح")
        if mime == "image/png" and not decoded.startswith(b"\x89PNG"):
            raise ApiError(422, "ترويسة ملف PNG غير صالحة")
        if mime in ("image/jpeg", "image/jpg") and not decoded.startswith(b"\xff\xd8\xff"):
            raise ApiError(422, "ترويسة ملف JPEG غير صالحة")
        if mime == "image/webp" and not (len(decoded) >= 12 and decoded[:4] == b"RIFF" and decoded[8:12] == b"WEBP"):
            raise ApiError(422, "ترويسة ملف WebP غير صالحة")
        if mime == "application/pdf" and not decoded.startswith(b"%PDF-"):
            raise ApiError(422, "ترويسة ملف PDF غير صالحة")
        return url

    parsed = urllib.parse.urlparse(url)
    if parsed.scheme == "https" and parsed.hostname:
        if parsed.username or parsed.password:
            raise ApiError(422, "لا يسمح ببيانات اعتماد مضمنة في رابط الوثيقة")
        if _is_forbidden_ssrf_host(parsed.hostname):
            raise ApiError(422, "عنوان الخادم في رابط الوثيقة محظور أمنياً")
        return url

    raise ApiError(422, "يُسمح فقط بصور PNG/JPEG/WebP أو PDF أو روابط HTTPS عامة آمنة")


def parse_json_body(raw_bytes: bytes) -> dict[str, Any]:
    if not raw_bytes:
        return {}
    try:
        parsed = json.loads(raw_bytes.decode("utf-8"))
        if isinstance(parsed, dict):
            return parsed
        raise ApiError(400, "صيغة البيانات يجب أن تكون JSON Object")
    except UnicodeDecodeError as exc:
        raise ApiError(400, "ترميز UTF-8 غير صالح") from exc
    except json.JSONDecodeError as exc:
        raise ApiError(400, "صيغة JSON غير صالحة") from exc
