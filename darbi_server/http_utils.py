"""Shared HTTP response, validation, and authentication helpers for DARBI handlers."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from .security import resolve_token_user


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


def extract_bearer_token(headers: dict[str, str] | Any, query: dict[str, list[str]] | None = None) -> str | None:
    auth = headers.get("Authorization") or headers.get("authorization") or ""
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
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
    try:
        lat_f = float(lat)
        lng_f = float(lng)
    except (TypeError, ValueError) as exc:
        raise ApiError(422, f"إحداثيات {label} غير صالحة") from exc
    if not (-90.0 <= lat_f <= 90.0 and -180.0 <= lng_f <= 180.0):
        raise ApiError(422, f"إحداثيات {label} خارج النطاق الجغرافي الصحيح")
    return lat_f, lng_f


def parse_positive_float(val: Any, field: str, min_val: float = 0.0, max_val: float = 1e9) -> float:
    try:
        num = float(val)
    except (TypeError, ValueError) as exc:
        raise ApiError(422, f"قيمة {field} غير صالحة") from exc
    if num < min_val or num > max_val:
        raise ApiError(422, f"قيمة {field} يجب أن تكون بين {min_val} و {max_val}")
    return num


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
