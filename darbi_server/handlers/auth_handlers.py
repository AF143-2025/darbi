"""Authentication, OTP, Captain registration, and public config handlers."""

from __future__ import annotations

import sqlite3
from datetime import timedelta
from typing import Any

from ..config import OTP_MAX_ATTEMPTS, OTP_RATE_LIMIT_MAX, OTP_RATE_LIMIT_WINDOW_SECONDS, OTP_TTL_SECONDS, is_production, service_area_bbox
from ..db import get_setting, log_audit, resolved_currency, resolved_currency_symbol, resolved_default_country_code, resolved_locale, write_tx
from ..events import BROKER, TICKET_MANAGER
from ..http_utils import ApiError, extract_bearer_token, ok, parse_int, require_auth, validate_document_url
from ..pricing import ensure_wallet
from ..providers import ProviderDeliveryError, ProviderNotConfigured, otp_provider_configured, send_otp
from ..security import (
    RATE_LIMITER,
    consume_registration_grant,
    generate_otp_code,
    hash_otp,
    issue_auth_token,
    issue_registration_grant,
    normalize_phone,
    parse_iso,
    revoke_token,
    utc_now,
    utc_now_iso,
    validate_registration_grant,
    verify_otp_hash,
    verify_password,
)
from ..serializers import create_notification, format_captain, format_user_summary


def sandbox_enabled(conn: sqlite3.Connection) -> bool:
    """Sandbox OTP/demo access can never be enabled in production."""
    return (not is_production()) and get_setting(conn, "sandbox_otp_enabled", "1") == "1"


def handle_health(conn: sqlite3.Connection) -> tuple[int, dict[str, Any]]:
    conn.execute("SELECT 1").fetchone()
    return ok({"status": "healthy", "timestamp": utc_now_iso()}, "DARBI Central Server OK")


def handle_public_config(conn: sqlite3.Connection) -> tuple[int, dict[str, Any]]:
    cats = conn.execute("SELECT * FROM vehicle_categories WHERE is_active = 1 ORDER BY sort_order, id").fetchall()
    zones = conn.execute("SELECT id, name_ar, name_en, center_lat, center_lng, radius_km, surge_multiplier FROM zones WHERE is_active = 1 ORDER BY id").fetchall()
    bbox = service_area_bbox()
    return ok({
        # Global by default; bbox is [min_lat, min_lng, max_lat, max_lng]
        # only when the operator restricted DARBI_SERVICE_AREA.
        "service_area": {"mode": "global" if bbox is None else "bbox", "bbox": list(bbox) if bbox else None},
        "app_name": get_setting(conn, "app_name", "DARBI | دَرْبي"),
        "support_phone": get_setting(conn, "support_phone", "+9647800000000"),
        # Global phone/currency/locale contract (env > admin setting >
        # Iraqi defaults). Clients format money and local phone input
        # from these; E.164 numbers from any country are accepted.
        "default_country_code": resolved_default_country_code(conn),
        "currency": resolved_currency(conn),
        "currency_symbol": resolved_currency_symbol(conn),
        "locale": resolved_locale(conn),
        "captain_commission_rate": float(get_setting(conn, "captain_commission_rate", "15")),
        "free_waiting_minutes": int(float(get_setting(conn, "free_waiting_minutes", "5"))),
        "waiting_fee_per_min": float(get_setting(conn, "waiting_fee_per_min", "250")),
        "sandbox_otp_enabled": sandbox_enabled(conn),
        "trip_search_timeout_seconds": int(float(get_setting(conn, "trip_search_timeout_seconds", "90"))),
        "trip_statuses": [
            "pending", "accepted", "arriving", "arrived", "waiting",
            "in_progress", "completed", "payment_confirmed", "cancelled", "no_driver_found",
        ],
        "categories": [dict(c) for c in cats],
        "zones": [dict(z) for z in zones],
    })


def _request_otp_for_role(conn: sqlite3.Connection, body: dict[str, Any], role: str) -> tuple[int, dict[str, Any]]:
    phone = normalize_phone(str(body.get("phone", "")), resolved_default_country_code(conn))
    if not phone:
        raise ApiError(422, f"يرجى إدخال رقم هاتف صحيح بصيغة دولية مثل {resolved_default_country_code(conn)}7701234567 أو بصيغة محلية مثل 07701234567")

    sandbox = sandbox_enabled(conn)
    if not sandbox and not otp_provider_configured():
        raise ApiError(
            503,
            "خدمة إرسال رمز التحقق غير مهيأة بعد، يرجى التواصل مع الدعم",
            code="OTP_PROVIDER_NOT_CONFIGURED",
        )

    otp = generate_otp_code()
    now = utc_now()
    expires = (now + timedelta(seconds=OTP_TTL_SECONDS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    cutoff = (now - timedelta(seconds=OTP_RATE_LIMIT_WINDOW_SECONDS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    with write_tx(conn):
        recent = conn.execute(
            "SELECT COUNT(*) AS cnt FROM otp_codes WHERE phone = ? AND role = ? AND created_at >= ?",
            (phone, role, cutoff),
        ).fetchone()["cnt"]
        if recent >= OTP_RATE_LIMIT_MAX:
            raise ApiError(429, "تم تجاوز الحد المسموح لطلبات رمز التحقق، يرجى الانتظار", code="RATE_LIMITED")
        # A new code invalidates every earlier unverified code for this role.
        conn.execute(
            "UPDATE otp_codes SET verified_at = ? WHERE phone = ? AND role = ? AND verified_at IS NULL",
            (now.strftime("%Y-%m-%dT%H:%M:%SZ"), phone, role),
        )
        conn.execute(
            "INSERT INTO otp_codes (phone, role, code_hash, attempts, expires_at, created_at) VALUES (?, ?, ?, 0, ?, ?)",
            (phone, role, hash_otp(phone, role, otp), expires, now.strftime("%Y-%m-%dT%H:%M:%SZ")),
        )

    if not sandbox:
        try:
            send_otp(phone, otp, role, OTP_TTL_SECONDS)
        except (ProviderNotConfigured, ProviderDeliveryError) as exc:
            raise ApiError(503, "تعذر إرسال رمز التحقق حالياً، يرجى المحاولة لاحقاً", code="OTP_DELIVERY_FAILED") from exc

    data: dict[str, Any] = {"phone": phone, "expires_in_seconds": OTP_TTL_SECONDS}
    if sandbox:
        data["demo_otp"] = otp
    return ok(data, "تم إرسال رمز التحقق بنجاح إلى هاتفك")

def _verify_otp_row(conn: sqlite3.Connection, phone: str, otp: str, role: str) -> None:
    if not otp or len(otp) != 4 or not otp.isdigit():
        raise ApiError(422, "رمز التحقق يجب أن يتكون من 4 أرقام")

    # BEGIN IMMEDIATE makes attempt counting and single-use consumption atomic,
    # so parallel guesses cannot exceed the attempt budget or replay a code.
    error: ApiError | None = None
    with write_tx(conn):
        row = conn.execute(
            "SELECT * FROM otp_codes WHERE phone = ? AND role = ? AND verified_at IS NULL ORDER BY id DESC LIMIT 1",
            (phone, role),
        ).fetchone()
        if not row:
            error = ApiError(400, "لا يوجد رمز تحقق صالح، يرجى طلب رمز جديد")
        else:
            exp = parse_iso(row["expires_at"])
            if exp and utc_now() > exp:
                error = ApiError(400, "رمز التحقق منتهي الصلاحية، يرجى طلب رمز جديد")
            elif int(row["attempts"]) >= OTP_MAX_ATTEMPTS:
                error = ApiError(429, "تم استنفاد محاولات التحقق، يرجى طلب رمز جديد", code="RATE_LIMITED")
            elif not verify_otp_hash(phone, role, otp, row["code_hash"]):
                # Commit the failed attempt (raising inside write_tx would roll it back).
                conn.execute("UPDATE otp_codes SET attempts = attempts + 1 WHERE id = ?", (row["id"],))
                error = ApiError(400, "رمز التحقق غير صحيح، يرجى المحاولة مرة أخرى")
            else:
                cur = conn.execute(
                    "UPDATE otp_codes SET verified_at = ? WHERE id = ? AND verified_at IS NULL",
                    (utc_now_iso(), row["id"]),
                )
                if cur.rowcount != 1:
                    error = ApiError(400, "رمز التحقق مستخدم مسبقاً، يرجى طلب رمز جديد")
    if error is not None:
        raise error

def handle_customer_request_otp(conn: sqlite3.Connection, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    return _request_otp_for_role(conn, body, "customer")


def handle_customer_verify_otp(conn: sqlite3.Connection, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    phone = normalize_phone(str(body.get("phone", "")), resolved_default_country_code(conn))
    if not phone:
        raise ApiError(422, "رقم الهاتف غير صحيح")
    otp = str(body.get("otp", "")).strip()
    _verify_otp_row(conn, phone, otp, "customer")

    name = str(body.get("name") or "").strip()
    fcm_token = body.get("fcm_token")

    with write_tx(conn):
        user = conn.execute("SELECT * FROM users WHERE phone = ? AND deleted_at IS NULL", (phone,)).fetchone()
        if user:
            if user["role"] != "customer":
                raise ApiError(403, "رقم الهاتف مسجل لدور مختلف في المنصة")
            if user["status"] != "active":
                raise ApiError(403, "الحساب موقوف أو غير نشط")
            updates = ["phone_verified_at = ?", "updated_at = ?"]
            params: list[Any] = [utc_now_iso(), utc_now_iso()]
            if name:
                updates.append("name = ?")
                params.append(name)
            if fcm_token:
                updates.append("fcm_token = ?")
                params.append(str(fcm_token))
            params.append(user["id"])
            conn.execute(f"UPDATE users SET {', '.join(updates)} WHERE id = ?", params)
            user_id = int(user["id"])
        else:
            now = utc_now_iso()
            cur = conn.execute(
                """
                INSERT INTO users (name, phone, role, status, rating, locale, fcm_token, phone_verified_at, created_at, updated_at)
                VALUES (?, ?, 'customer', 'active', 5.0, 'ar', ?, ?, ?, ?)
                """,
                (name or "زبون داربي", phone, fcm_token, now, now, now),
            )
            user_id = int(cur.lastrowid)

        ensure_wallet(conn, user_id)
        token = issue_auth_token(conn, user_id, "customer", "darbi_customer_token")
        user_row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()

    return ok({
        "token": token,
        "user": format_user_summary(conn, user_row),
    }, "تم تسجيل الدخول بنجاح، مرحباً بك في دَرْبي")


def handle_captain_request_otp(conn: sqlite3.Connection, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    return _request_otp_for_role(conn, body, "captain")


def handle_captain_verify_otp(conn: sqlite3.Connection, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    phone = normalize_phone(str(body.get("phone", "")), resolved_default_country_code(conn))
    if not phone:
        raise ApiError(422, "رقم الهاتف غير صحيح")
    otp = str(body.get("otp", "")).strip()
    _verify_otp_row(conn, phone, otp, "captain")

    user = conn.execute("SELECT * FROM users WHERE phone = ? AND deleted_at IS NULL", (phone,)).fetchone()
    if not user:
        with write_tx(conn):
            reg_token = issue_registration_grant(conn, phone, "captain", ttl_seconds=900)
        return 404, {
            "success": False,
            "code": "CAPTAIN_NOT_REGISTERED",
            "message": "رقم الهاتف غير مسجل ككابتن، يرجى إكمال استمارة تسجيل الكابتن",
            "data": {"phone": phone, "needs_registration": True, "registration_token": reg_token},
        }
    if user["role"] != "captain":
        raise ApiError(403, "رقم الهاتف مسجل لدور مختلف في المنصة")
    if user["status"] != "active":
        raise ApiError(403, "حساب الكابتن موقوف")

    cap = conn.execute("SELECT * FROM captains WHERE user_id = ?", (user["id"],)).fetchone()
    if not cap:
        with write_tx(conn):
            reg_token = issue_registration_grant(conn, phone, "captain", ttl_seconds=900)
        raise ApiError(
            404,
            "ملف الكابتن غير مكتمل، يرجى إكمال التسجيل",
            code="CAPTAIN_NOT_REGISTERED",
            data={"phone": phone, "needs_registration": True, "registration_token": reg_token},
        )

    with write_tx(conn):
        ensure_wallet(conn, int(user["id"]))
        token = issue_auth_token(conn, int(user["id"]), "captain", "darbi_captain_token")

    return ok({
        "token": token,
        "needs_registration": False,
        "user": format_user_summary(conn, user),
        "captain": format_captain(conn, cap),
    }, "تم تسجيل دخول الكابتن بنجاح")


def handle_captain_register(conn: sqlite3.Connection, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    name = str(body.get("name", "")).strip()
    phone = normalize_phone(str(body.get("phone", "")), resolved_default_country_code(conn))
    if len(name) < 2 or len(name) > 100:
        raise ApiError(422, "يرجى إدخال اسم الكابتن الكامل")
    if not phone:
        raise ApiError(422, "يرجى إدخال رقم هاتف صحيح بصيغة دولية أو محلية")

    otp_code = str(body.get("otp") or "").strip()
    reg_token = str(body.get("registration_token") or "").strip()
    if not otp_code and not reg_token:
        raise ApiError(422, "يرجى التحقق من رقم الهاتف عبر رمز OTP أو إرفاق registration_token صالح")

    veh = body.get("vehicle") if isinstance(body.get("vehicle"), dict) else {}
    raw_cat_id = body.get("vehicle_category_id") or veh.get("vehicle_category_id")
    cat_id: int | None = parse_int(raw_cat_id, "فئة المركبة", 1) if raw_cat_id is not None and str(raw_cat_id).strip() != "" else None
    cat_code = body.get("category_code") or veh.get("category_code")
    if not cat_id and cat_code:
        cat_row = conn.execute("SELECT id FROM vehicle_categories WHERE code = ?", (str(cat_code),)).fetchone()
        cat_id = int(cat_row["id"]) if cat_row else None
    if not cat_id:
        cat_row = conn.execute("SELECT id FROM vehicle_categories WHERE is_active = 1 ORDER BY sort_order LIMIT 1").fetchone()
        cat_id = int(cat_row["id"]) if cat_row else None

    cat_exists = conn.execute("SELECT id FROM vehicle_categories WHERE id = ?", (cat_id,)).fetchone()
    if not cat_exists:
        raise ApiError(422, "فئة المركبة غير صالحة")

    make = str(body.get("brand") or body.get("make") or veh.get("brand") or veh.get("make") or "").strip()
    model = str(body.get("model") or veh.get("model") or "").strip()
    plate_number = str(body.get("plate_number") or veh.get("plate_number") or "").strip()
    color = str(body.get("color") or veh.get("color") or "أبيض").strip()
    plate_letter = str(body.get("plate_letter") or veh.get("plate_letter") or "").strip() or None
    plate_gov = str(body.get("plate_governorate") or veh.get("plate_governorate") or "بغداد").strip()
    raw_year = body.get("year") or veh.get("year") or 2022
    year = parse_int(raw_year, "سنة الصنع", 1980, 2035)

    if not make or not model or not plate_number:
        raise ApiError(422, "يرجى إدخال نوع المركبة وموديلها ورقم اللوحة")

    raw_city_id = body.get("city_id")
    if raw_city_id is not None and str(raw_city_id).strip() != "":
        city_id: int | None = parse_int(raw_city_id, "المدينة", 1)
    else:
        c_row = conn.execute("SELECT id FROM cities WHERE name_en = 'Baghdad'").fetchone()
        city_id = int(c_row["id"]) if c_row else None

    raw_docs = body.get("documents")
    doc_items: list[tuple[str, str]] = []
    allowed_doc_types = {"national_id", "driver_license", "vehicle_registration", "vehicle_photo", "profile_photo"}
    if isinstance(raw_docs, list):
        for item in raw_docs:
            if isinstance(item, dict) and item.get("doc_type") in allowed_doc_types and item.get("file_url"):
                url = validate_document_url(item["file_url"])
                doc_items.append((item["doc_type"], url))
    elif isinstance(raw_docs, dict):
        for k, v in raw_docs.items():
            if k in allowed_doc_types and v:
                url = validate_document_url(v)
                doc_items.append((k, url))

    required_docs = {"national_id", "driver_license", "vehicle_registration", "profile_photo"}
    if not required_docs.issubset({dtype for dtype, _ in doc_items}):
        raise ApiError(422, "يرجى إرفاق وثائق التوثيق الأربعة المطلوبة: الهوية، الإجازة، السنوية، والصورة الشخصية")
    if not str(body.get("national_id_number") or "").strip() or not str(body.get("license_number") or "").strip():
        raise ApiError(422, "رقم الهوية الوطنية ورقم إجازة السوق مطلوبان")

    # Verify phone proof (OTP or unused single-use registration_token) before creating account
    if otp_code:
        _verify_otp_row(conn, phone, otp_code, "captain")
    elif not validate_registration_grant(conn, phone, reg_token, "captain"):
        raise ApiError(422, "رمز التسجيل غير صالح أو منتهي الصلاحية، يرجى إعادة التحقق من OTP")

    now = utc_now_iso()
    with write_tx(conn):
        existing = conn.execute("SELECT id, role FROM users WHERE phone = ? AND deleted_at IS NULL", (phone,)).fetchone()
        if existing:
            raise ApiError(409, "رقم الهاتف مسجل مسبقاً في المنصة")
        if not otp_code:
            if not consume_registration_grant(conn, phone, reg_token, "captain"):
                raise ApiError(422, "تم استخدام رمز التسجيل مسبقاً أو انتهت صلاحيته")

        cur_u = conn.execute(
            """
            INSERT INTO users (name, phone, role, status, rating, locale, phone_verified_at, created_at, updated_at)
            VALUES (?, ?, 'captain', 'active', 5.0, 'ar', ?, ?, ?)
            """,
            (name, phone, now, now, now),
        )
        user_id = int(cur_u.lastrowid)
        ensure_wallet(conn, user_id)

        cur_c = conn.execute(
            """
            INSERT INTO captains (
                user_id, city_id, national_id_number, license_number, gender, is_active, is_online,
                verification_status, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, 1, 0, 'pending', ?, ?)
            """,
            (user_id, city_id, str(body.get("national_id_number")).strip(), str(body.get("license_number")).strip(),
             body.get("gender") if body.get("gender") in ("female", "male") else None, now, now),
        )
        cap_id = int(cur_c.lastrowid)

        conn.execute(
            """
            INSERT INTO captain_vehicles (
                captain_id, vehicle_category_id, make, model, year, color,
                plate_number, plate_letter, plate_governorate, is_active, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
            """,
            (cap_id, int(cat_id), make, model, year, color, plate_number, plate_letter, plate_gov, now, now),
        )

        for dtype, furl in doc_items:
            conn.execute(
                """
                INSERT OR REPLACE INTO captain_documents (captain_id, doc_type, file_url, status, created_at, updated_at)
                VALUES (?, ?, ?, 'pending', ?, ?)
                """,
                (cap_id, dtype, furl, now, now),
            )

        token = issue_auth_token(conn, user_id, "captain", "darbi_captain_token")
        log_audit(conn, user_id, "captain.registered", "captain", cap_id, {"plate_number": plate_number})
        user_row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        cap_row = conn.execute("SELECT * FROM captains WHERE id = ?", (cap_id,)).fetchone()
        cap_payload = format_captain(conn, cap_row)

        admins = conn.execute("SELECT id FROM users WHERE role = 'admin' AND status = 'active'").fetchall()
        for adm in admins:
            create_notification(
                conn,
                int(adm["id"]),
                "طلب توثيق كابتن جديد",
                "New Captain KYC Submission",
                f"تقدم الكابتن {name} ({make} {model}) للمراجعة والموافقة.",
                f"Captain {name} ({make} {model}) submitted KYC for review.",
                "kyc.submitted",
                {"captain_id": cap_id},
                emit_sse=False,
            )

    BROKER.publish("kyc.updated", {"action": "submitted", "captain": cap_payload}, roles=["admin"])
    return ok({
        "token": token,
        "user": format_user_summary(conn, user_row),
        "captain": cap_payload,
    }, "تم تسجيل حساب الكابتن بنجاح وهو الآن قيد مراجعة الإدارة (KYC)", status=201)


def _issue_admin_session(conn: sqlite3.Connection, user: sqlite3.Row, audit_action: str, message: str) -> tuple[int, dict[str, Any]]:
    if user["status"] != "active":
        raise ApiError(403, "حساب الإدارة غير نشط")

    with write_tx(conn):
        token = issue_auth_token(conn, int(user["id"]), user["role"], "darbi_admin_token")
        log_audit(conn, int(user["id"]), audit_action, "user", int(user["id"]))

    return ok({
        "token": token,
        "user": format_user_summary(conn, user),
    }, message)


def handle_admin_login(conn: sqlite3.Connection, body: dict[str, Any], client_ip: str = "127.0.0.1") -> tuple[int, dict[str, Any]]:
    email = str(body.get("email", "")).strip().lower()
    password = str(body.get("password", ""))
    if not email or not password:
        raise ApiError(422, "البريد الإلكتروني وكلمة المرور مطلوبان")

    fail_key = f"admin_login_fail:{client_ip}:{email}"
    retry = RATE_LIMITER.is_limited(fail_key, limit=5, window_seconds=300)
    if retry is not None:
        raise ApiError(
            429,
            "تم تجاوز عدد محاولات تسجيل الدخول الفاشلة، يرجى الانتظار",
            code="RATE_LIMITED",
            data={"retry_after": retry},
        )

    user = conn.execute(
        "SELECT * FROM users WHERE LOWER(email) = ? AND role IN ('admin', 'dispatcher') AND deleted_at IS NULL",
        (email,),
    ).fetchone()
    if not user or not verify_password(password, user["password_hash"]):
        RATE_LIMITER.record(fail_key, window_seconds=300)
        raise ApiError(401, "بيانات الدخول غير صحيحة")

    RATE_LIMITER.clear(fail_key)
    return _issue_admin_session(conn, user, "admin.login", "تم تسجيل دخول الإدارة بنجاح")


def handle_issue_sse_ticket(conn: sqlite3.Connection, headers: Any) -> tuple[int, dict[str, Any]]:
    user = require_auth(conn, headers)
    cap_id = None
    if user["role"] == "captain":
        cap = conn.execute("SELECT id FROM captains WHERE user_id = ?", (user["id"],)).fetchone()
        cap_id = int(cap["id"]) if cap else None
    ticket, expires_in = TICKET_MANAGER.issue(int(user["id"]), user["role"], captain_id=cap_id)
    return ok({"ticket": ticket, "expires_in_seconds": expires_in})


def handle_admin_demo_login(conn: sqlite3.Connection) -> tuple[int, dict[str, Any]]:
    if not sandbox_enabled(conn):
        raise ApiError(403, "تسجيل الدخول التجريبي معطّل في وضع الإنتاج", code="SANDBOX_DISABLED")

    user = conn.execute(
        "SELECT * FROM users WHERE LOWER(email) = 'admin@darbi.iq' AND role = 'admin' AND deleted_at IS NULL"
    ).fetchone()
    if not user:
        raise ApiError(404, "حساب الإدارة التجريبي غير موجود")

    return _issue_admin_session(conn, user, "admin.demo_login", "تم تسجيل الدخول التجريبي للإدارة بنجاح")


def handle_logout(conn: sqlite3.Connection, headers: Any) -> tuple[int, dict[str, Any]]:
    token = extract_bearer_token(headers)
    if token:
        with write_tx(conn):
            revoke_token(conn, token)
    return ok(message="تم تسجيل الخروج بنجاح")
