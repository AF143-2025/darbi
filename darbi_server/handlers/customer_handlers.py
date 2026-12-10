"""Customer REST API handlers (Profile, Home, Addresses, Taxi, Wallet, Complaints, Food/Market/Delivery)."""

from __future__ import annotations

import secrets
import sqlite3
from typing import Any

from ..config import ACTIVE_TRIP_STATUSES, ALLOWED_GATEWAYS, ALLOWED_PAYMENT_METHODS, CANCELLABLE_TRIP_STATUSES, is_production
from ..db import get_setting, log_audit, resolved_currency, resolved_currency_symbol, resolved_default_country_code, write_tx
from ..dispatch import find_nearby_captains
from ..events import BROKER
from ..http_utils import ApiError, ok, parse_int, parse_positive_float, require_auth, require_in_service_area, validate_lat_lng
from ..maps import compute_route
from ..pricing import (
    calculate_commission_split,
    calculate_delivery_fare,
    calculate_taxi_fare,
    ensure_wallet,
    haversine_km,
    extract_idempotency_key,
    idempotency_claim,
    idempotency_complete,
    idempotency_release,
    validate_and_calc_coupon,
    wallet_credit,
    wallet_debit,
)
from ..providers import online_payment_configured
from ..security import normalize_phone, parse_iso, utc_now, utc_now_iso
from ..serializers import create_notification, format_trip, format_user_summary


def _sandbox(conn: sqlite3.Connection) -> bool:
    return (not is_production()) and get_setting(conn, "sandbox_otp_enabled", "1") == "1"


def _require_online_payment(payment_method: str, conn: sqlite3.Connection) -> None:
    if payment_method in ("zain_cash", "qi_card") and not online_payment_configured() and not _sandbox(conn):
        raise ApiError(503, "الدفع الإلكتروني غير مفعّل بعد، يرجى اختيار النقد أو المحفظة", code="PAYMENT_PROVIDER_NOT_CONFIGURED")


def _idem_key(body: dict[str, Any], headers: Any) -> str | None:
    try:
        return extract_idempotency_key(body, headers)
    except ValueError as exc:
        raise ApiError(422, "مفتاح Idempotency غير صالح") from exc


def handle_get_profile(conn: sqlite3.Connection, headers: Any) -> tuple[int, dict[str, Any]]:
    user = require_auth(conn, headers, "customer")
    wallet = ensure_wallet(conn, int(user["id"]))
    summary = format_user_summary(conn, user)
    summary["wallet"] = {
        "balance": float(wallet["balance"]),
        "currency": wallet["currency"],
        "points": int(wallet["points"]),
    }
    return ok(summary)


def handle_update_profile(conn: sqlite3.Connection, headers: Any, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    user = require_auth(conn, headers, "customer")
    name = body.get("name")
    email = body.get("email")
    locale = body.get("locale")
    updates: list[str] = []
    params: list[Any] = []

    if name is not None:
        clean_name = str(name).strip()
        if len(clean_name) < 2 or len(clean_name) > 100:
            raise ApiError(422, "الاسم يجب أن يكون بين 2 و 100 حرف")
        updates.append("name = ?")
        params.append(clean_name)
    if email is not None:
        clean_email = str(email).strip().lower()
        if not clean_email:
            updates.append("email = NULL")
        elif "@" not in clean_email or "." not in clean_email.rsplit("@", 1)[-1] or len(clean_email) > 254 or " " in clean_email:
            raise ApiError(422, "صيغة البريد الإلكتروني غير صالحة")
        else:
            dup = conn.execute("SELECT id FROM users WHERE LOWER(email) = ? AND id != ?", (clean_email, user["id"])).fetchone()
            if dup:
                raise ApiError(422, "البريد الإلكتروني مستخدم مسبقاً")
            updates.append("email = ?")
            params.append(clean_email)
    if locale is not None:
        if locale not in ("ar", "en"):
            raise ApiError(422, "اللغة المدعومة هي ar أو en فقط")
        updates.append("locale = ?")
        params.append(locale)

    if updates:
        updates.append("updated_at = ?")
        params.append(utc_now_iso())
        params.append(user["id"])
        with write_tx(conn):
            conn.execute(f"UPDATE users SET {', '.join(updates)} WHERE id = ?", params)

    fresh = conn.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone()
    return ok(format_user_summary(conn, fresh), "تم تحديث الملف الشخصي بنجاح")


def handle_customer_home(conn: sqlite3.Connection, headers: Any) -> tuple[int, dict[str, Any]]:
    user = require_auth(conn, headers, "customer")
    uid = int(user["id"])
    placeholders = ",".join("?" for _ in ACTIVE_TRIP_STATUSES)
    active_row = conn.execute(
        f"SELECT * FROM trips WHERE customer_id = ? AND status IN ({placeholders}) ORDER BY id DESC LIMIT 1",
        (uid, *ACTIVE_TRIP_STATUSES),
    ).fetchone()
    active_trip = format_trip(conn, active_row) if active_row else None

    order_row = conn.execute(
        """
        SELECT o.*, s.name_ar AS shop_name FROM orders o JOIN shops s ON s.id = o.shop_id
        WHERE o.customer_id = ? AND o.status IN ('pending', 'confirmed', 'preparing', 'ready_for_pickup', 'out_for_delivery')
        ORDER BY o.id DESC LIMIT 1
        """,
        (uid,),
    ).fetchone()
    active_order = {
        "id": int(order_row["id"]),
        "order_number": order_row["order_number"],
        "shop_name": order_row["shop_name"],
        "status": order_row["status"],
        "total_amount": float(order_row["total_amount"]),
        "currency": order_row["currency"],
    } if order_row else None

    recent_rows = conn.execute(
        """
        SELECT DISTINCT dropoff_address, dropoff_lat, dropoff_lng FROM trips
        WHERE customer_id = ? AND status IN ('completed', 'payment_confirmed')
        ORDER BY id DESC LIMIT 5
        """,
        (uid,),
    ).fetchall()
    recent = [
        {
            "title": r["dropoff_address"],
            "address": r["dropoff_address"],
            "lat": float(r["dropoff_lat"]),
            "lng": float(r["dropoff_lng"]),
        }
        for r in recent_rows
    ]

    unread_notifs = conn.execute("SELECT COUNT(*) AS cnt FROM notifications WHERE user_id = ? AND read_at IS NULL", (uid,)).fetchone()["cnt"]

    return ok({
        "user": format_user_summary(conn, user),
        "active_trip": active_trip,
        "active_order": active_order,
        "recent_destinations": recent,
        "unread_notifications": int(unread_notifs),
        "services": [
            {"id": "taxi", "name_ar": "تكسي", "name_en": "Taxi", "is_active": True},
            {"id": "food", "name_ar": "طعام", "name_en": "Food", "is_active": True},
            {"id": "market", "name_ar": "تسوق", "name_en": "Market", "is_active": True},
            {"id": "delivery", "name_ar": "توصيل طرود", "name_en": "Delivery", "is_active": True},
        ],
    })


def handle_list_addresses(conn: sqlite3.Connection, headers: Any) -> tuple[int, dict[str, Any]]:
    user = require_auth(conn, headers, "customer")
    rows = conn.execute("SELECT * FROM saved_addresses WHERE user_id = ? ORDER BY is_default DESC, id DESC", (user["id"],)).fetchall()
    return ok([dict(r) for r in rows])


def handle_create_address(conn: sqlite3.Connection, headers: Any, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    user = require_auth(conn, headers, "customer")
    title = str(body.get("title", "")).strip()
    addr_type = str(body.get("type", "other")).strip()
    address_text = str(body.get("address_text", "")).strip()
    if not title or not address_text:
        raise ApiError(422, "عنوان الموقع والاسم مطلوبان")
    if addr_type not in ("home", "work", "other"):
        raise ApiError(422, "نوع العنوان يجب أن يكون home أو work أو other")
    lat, lng = validate_lat_lng(body.get("lat"), body.get("lng"), "العنوان")
    is_default = 1 if body.get("is_default") else 0
    now = utc_now_iso()

    with write_tx(conn):
        if is_default:
            conn.execute("UPDATE saved_addresses SET is_default = 0 WHERE user_id = ?", (user["id"],))
        cur = conn.execute(
            """
            INSERT INTO saved_addresses (user_id, title, type, address_text, lat, lng, floor_or_apartment, is_default, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (user["id"], title[:50], addr_type, address_text[:255], lat, lng, body.get("floor_or_apartment"), is_default, now, now),
        )
        row = conn.execute("SELECT * FROM saved_addresses WHERE id = ?", (cur.lastrowid,)).fetchone()
    return ok(dict(row), "تم حفظ العنوان بنجاح", status=201)


def handle_update_address(conn: sqlite3.Connection, headers: Any, addr_id: int, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    user = require_auth(conn, headers, "customer")
    uid = int(user["id"])
    with write_tx(conn):
        existing = conn.execute("SELECT * FROM saved_addresses WHERE id = ? AND user_id = ?", (addr_id, uid)).fetchone()
        if not existing:
            raise ApiError(404, "العنوان غير موجود")

        title = str(body.get("title", existing["title"])).strip()
        addr_type = str(body.get("type", existing["type"])).strip()
        address_text = str(body.get("address_text", existing["address_text"])).strip()
        if not title or not address_text:
            raise ApiError(422, "عنوان الموقع والاسم مطلوبان")
        if addr_type not in ("home", "work", "other"):
            raise ApiError(422, "نوع العنوان يجب أن يكون home أو work أو other")

        if "lat" in body or "lng" in body:
            lat, lng = validate_lat_lng(
                body.get("lat", existing["lat"]),
                body.get("lng", existing["lng"]),
                "العنوان",
            )
        else:
            lat, lng = float(existing["lat"]), float(existing["lng"])

        is_default = (1 if body.get("is_default") else 0) if "is_default" in body else int(existing["is_default"])
        floor = body.get("floor_or_apartment", existing["floor_or_apartment"])
        now = utc_now_iso()

        if is_default:
            conn.execute("UPDATE saved_addresses SET is_default = 0 WHERE user_id = ? AND id != ?", (uid, addr_id))
        conn.execute(
            """
            UPDATE saved_addresses
            SET title = ?, type = ?, address_text = ?, lat = ?, lng = ?, floor_or_apartment = ?, is_default = ?, updated_at = ?
            WHERE id = ? AND user_id = ?
            """,
            (title[:50], addr_type, address_text[:255], lat, lng, floor, is_default, now, addr_id, uid),
        )
        updated = conn.execute("SELECT * FROM saved_addresses WHERE id = ?", (addr_id,)).fetchone()
    return ok(dict(updated), "تم تحديث العنوان بنجاح")


def handle_delete_address(conn: sqlite3.Connection, headers: Any, addr_id: int) -> tuple[int, dict[str, Any]]:
    user = require_auth(conn, headers, "customer")
    with write_tx(conn):
        cur = conn.execute("DELETE FROM saved_addresses WHERE id = ? AND user_id = ?", (addr_id, user["id"]))
        if cur.rowcount == 0:
            raise ApiError(404, "العنوان غير موجود")
    return ok(message="تم حذف العنوان بنجاح")


def handle_estimate_fares(conn: sqlite3.Connection, headers: Any, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    require_auth(conn, headers, "customer")
    p_lat, p_lng = validate_lat_lng(body.get("pickup_lat"), body.get("pickup_lng"), "الانطلاق")
    d_lat, d_lng = validate_lat_lng(body.get("dropoff_lat"), body.get("dropoff_lng"), "الوجهة")

    require_in_service_area(p_lat, p_lng); require_in_service_area(d_lat, d_lng)
    route_info = compute_route(conn, p_lat, p_lng, d_lat, d_lng)
    dist_km = max(0.5, float(route_info["distance_km"]))
    dur_mins = max(3, int(route_info["duration_min"]))

    coupon_code = body.get("coupon_code")
    categories = conn.execute("SELECT * FROM vehicle_categories WHERE is_active = 1 ORDER BY sort_order, id").fetchall()
    estimates = []
    coupon_info = None

    for cat in categories:
        fare = calculate_taxi_fare(conn, cat, dist_km, dur_mins, p_lat, p_lng)
        discount = 0.0
        if coupon_code:
            cp_row, disc, err = validate_and_calc_coupon(conn, str(coupon_code), fare["calculated_fare"], "taxi")
            if err and coupon_info is None:
                coupon_info = {"valid": False, "message": err}
            elif cp_row:
                discount = disc
                coupon_info = {"valid": True, "code": cp_row["code"], "discount_amount": disc}

        nearby = find_nearby_captains(conn, p_lat, p_lng, int(cat["id"]), radius_km=12.0, limit=10, dropoff_lat=d_lat, dropoff_lng=d_lng)
        estimates.append({
            "category_id": int(cat["id"]),
            "name_ar": cat["name_ar"],
            "name_en": cat["name_en"],
            "code": cat["code"],
            "capacity": int(cat["capacity"]),
            "description_ar": cat["description_ar"],
            "description_en": cat["description_en"],
            "base_fare": fare["base_fare"],
            "per_km_rate": float(cat["per_km_rate"]),
            "per_minute_rate": float(cat["per_minute_rate"]),
            "minimum_fare": fare["minimum_fare"],
            "cancellation_fee": float(cat["cancellation_fee"]),
            "free_waiting_minutes": int(cat["free_waiting_minutes"]),
            "waiting_fee_per_min": float(cat["waiting_fee_per_min"]),
            "surge_multiplier": fare["surge_multiplier"],
            "discount_amount": discount,
            "estimated_fare": max(0.0, fare["calculated_fare"] - discount),
            "currency": fare["currency"],
            "eta_minutes": nearby[0]["eta_minutes"] if nearby else None,
            "available_nearby": len(nearby),
        })

    return ok({
        "distance_km": dist_km,
        "estimated_duration_mins": dur_mins,
        "coupon": coupon_info,
        "categories": estimates,
        "fare_notice": "تقديرية — قد تتغير الأجرة النهائية حسب المدة ورسوم الانتظار",
    })


def handle_request_trip(conn: sqlite3.Connection, headers: Any, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    user = require_auth(conn, headers, "customer")
    uid = int(user["id"])

    p_lat, p_lng = validate_lat_lng(body.get("pickup_lat"), body.get("pickup_lng"), "الانطلاق")
    d_lat, d_lng = validate_lat_lng(body.get("dropoff_lat"), body.get("dropoff_lng"), "الوجهة")
    p_addr = str(body.get("pickup_address", "")).strip()
    d_addr = str(body.get("dropoff_address", "")).strip()
    if not p_addr or not d_addr or len(p_addr) > 255 or len(d_addr) > 255:
        raise ApiError(422, "عنوان الانطلاق والوجهة مطلوبان")
    require_in_service_area(p_lat, p_lng); require_in_service_area(d_lat, d_lng)

    payment_method = str(body.get("payment_method", "cash"))
    if payment_method not in ALLOWED_PAYMENT_METHODS:
        raise ApiError(422, "طريقة الدفع غير مدعومة")

    _require_online_payment(payment_method, conn)
    cat_id = parse_int(body.get("vehicle_category_id"), "فئة المركبة", 1)
    raw_idem = _idem_key(body, headers)
    # Scope the globally-unique column per customer.
    idem_key = f"{uid}:{raw_idem}" if raw_idem else None

    # Pre-check idempotent replay and compute route OUTSIDE write_tx so external maps I/O & cache writes never nest inside BEGIN IMMEDIATE
    if idem_key:
        existing_pre = conn.execute(
            "SELECT * FROM trips WHERE idempotency_key = ? AND customer_id = ?",
            (idem_key, uid),
        ).fetchone()
        if existing_pre:
            return ok(format_trip(conn, existing_pre), "تم استرجاع طلب الرحلة الحالي")

    cat_pre = conn.execute("SELECT id FROM vehicle_categories WHERE id = ? AND is_active = 1", (cat_id,)).fetchone()
    if not cat_pre:
        raise ApiError(404, "فئة المركبة غير موجودة أو غير مفعلة")

    route_info = compute_route(conn, p_lat, p_lng, d_lat, d_lng)
    dist_km = max(0.5, float(route_info["distance_km"]))
    dur_mins = max(3, int(route_info["duration_min"]))

    with write_tx(conn):
        if idem_key:
            existing = conn.execute(
                "SELECT * FROM trips WHERE idempotency_key = ? AND customer_id = ?",
                (idem_key, uid),
            ).fetchone()
            if existing:
                return ok(format_trip(conn, existing), "تم استرجاع طلب الرحلة الحالي")

        placeholders = ",".join("?" for _ in ACTIVE_TRIP_STATUSES)
        active = conn.execute(
            f"SELECT id FROM trips WHERE customer_id = ? AND status IN ({placeholders}) LIMIT 1",
            (uid, *ACTIVE_TRIP_STATUSES),
        ).fetchone()
        if active:
            raise ApiError(409, "لديك رحلة جارية بالفعل، لا يمكنك طلب رحلة جديدة قبل اكتمال أو إلغاء الحالية")

        cat = conn.execute("SELECT * FROM vehicle_categories WHERE id = ? AND is_active = 1", (cat_id,)).fetchone()
        if not cat:
            raise ApiError(404, "فئة المركبة غير موجودة أو غير مفعلة")

        # Server ALWAYS computes fare & snapshots booking-time rate card + commission_rate on trips row
        fare = calculate_taxi_fare(conn, cat, dist_km, dur_mins, p_lat, p_lng)
        comm_snapshot = calculate_commission_split(conn, fare["calculated_fare"], cat)

        discount = 0.0
        applied_coupon = None
        if body.get("coupon_code"):
            cp, disc, err = validate_and_calc_coupon(conn, str(body.get("coupon_code")), fare["calculated_fare"], "taxi")
            if err:
                raise ApiError(400, err)
            if cp:
                discount = disc
                applied_coupon = cp["code"]
                conn.execute("UPDATE coupons SET uses_count = uses_count + 1, updated_at = ? WHERE id = ?", (utc_now_iso(), cp["id"]))

        estimated_fare = max(0.0, fare["calculated_fare"] - discount)

        wallet_hold = 0.0
        if payment_method == "wallet" and estimated_fare > 0:
            # Hold (debit) the estimate now so the balance cannot be spent
            # elsewhere before settlement; difference is adjusted at payment.
            hold_tx = wallet_debit(
                conn, uid, estimated_fare, "trip_payment",
                "حجز أجرة رحلة داربي", "DARBI trip fare hold", None,
            )
            if not hold_tx:
                raise ApiError(400, "رصيد محفظتك غير كافٍ لإتمام طلب الرحلة، يرجى شحن المحفظة أو اختيار الدفع نقداً")
            wallet_hold = estimated_fare

        now = utc_now_iso()
        trip_number = f"TRP-{utc_now().strftime('%Y%m%d')}-{secrets.token_hex(3).upper()}"
        cur = conn.execute(
            """
            INSERT INTO trips (
                trip_number, idempotency_key, customer_id, vehicle_category_id,
                pickup_lat, pickup_lng, pickup_address, dropoff_lat, dropoff_lng, dropoff_address,
                estimated_distance_km, estimated_duration_mins,
                base_fare, base_fare_rate, per_km_rate, per_minute_rate, minimum_fare,
                free_waiting_minutes, waiting_fee_per_min,
                distance_fare, time_fare, waiting_fee, surge_multiplier,
                coupon_code, discount_amount, estimated_fare, final_fare, wallet_hold_amount,
                commission_rate, currency, payment_method, payment_status, status, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0.0, ?, ?, ?, ?, NULL, ?, ?, ?, ?, 'pending', 'pending', ?, ?)
            """,
            (
                trip_number, idem_key, uid, cat_id,
                p_lat, p_lng, p_addr, d_lat, d_lng, d_addr,
                dist_km, dur_mins,
                fare["base_fare"], fare["base_fare"], fare["per_km_rate"], fare["per_minute_rate"], fare["minimum_fare"],
                fare["free_waiting_minutes"], fare["waiting_fee_per_min"],
                fare["distance_fare"], fare["time_fare"], fare["surge_multiplier"],
                applied_coupon, discount, estimated_fare, wallet_hold,
                comm_snapshot["commission_rate"], fare["currency"], payment_method, now, now,
            ),
        )
        trip_id = int(cur.lastrowid)
        trip_row = conn.execute("SELECT * FROM trips WHERE id = ?", (trip_id,)).fetchone()
        trip_payload = format_trip(conn, trip_row)

        candidates = find_nearby_captains(conn, p_lat, p_lng, cat_id, radius_km=15.0, limit=10, dropoff_lat=d_lat, dropoff_lng=d_lng)
        candidate_cap_ids = [int(c["id"]) for c in candidates]

    # Auto-accept: nearest eligible captain who opted in is assigned atomically.
    auto_cap = next((c for c in candidates if c.get("auto_accept")), None)
    if auto_cap:
        with write_tx(conn):
            cur = conn.execute(
                "UPDATE trips SET captain_id = ?, status = 'accepted', accepted_at = ?, updated_at = ? "
                "WHERE id = ? AND status = 'pending' AND captain_id IS NULL",
                (int(auto_cap["id"]), utc_now_iso(), utc_now_iso(), trip_id),
            )
            if cur.rowcount == 1:
                trip_payload = format_trip(conn, conn.execute("SELECT * FROM trips WHERE id = ?", (trip_id,)).fetchone())
                create_notification(conn, int(auto_cap["user_id"]), "رحلة جديدة مقبولة تلقائياً",
                                    "Auto-accepted trip", f"تم إسناد الرحلة {trip_payload['trip_number']} لك تلقائياً.",
                                    "A trip was auto-assigned to you.", "trip.assigned", {"trip_id": trip_id}, emit_sse=False)
                candidate_cap_ids = [int(auto_cap["id"])]

    # Publish only to eligible nearby candidates -- never to every captain.
    BROKER.publish(
        "trip.created",
        trip_payload,
        user_ids=[uid],
        captain_ids=candidate_cap_ids,
        roles=["admin"],
    )
    return ok(trip_payload, "تم إرسال طلب الرحلة، جاري البحث عن أقرب كابتن", status=201)


def handle_customer_active_trip(conn: sqlite3.Connection, headers: Any) -> tuple[int, dict[str, Any]]:
    user = require_auth(conn, headers, "customer")
    placeholders = ",".join("?" for _ in ACTIVE_TRIP_STATUSES)
    row = conn.execute(
        f"SELECT * FROM trips WHERE customer_id = ? AND status IN ({placeholders}) ORDER BY id DESC LIMIT 1",
        (user["id"], *ACTIVE_TRIP_STATUSES),
    ).fetchone()
    return ok(format_trip(conn, row) if row else None)


def handle_customer_cancel_trip(conn: sqlite3.Connection, headers: Any, trip_id: int, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    user = require_auth(conn, headers, "customer")
    uid = int(user["id"])
    reason = str(body.get("reason") or "ألغيت بواسطة الزبون").strip()[:255]

    with write_tx(conn):
        trip = conn.execute("SELECT * FROM trips WHERE id = ? AND customer_id = ?", (trip_id, uid)).fetchone()
        if not trip:
            raise ApiError(404, "الرحلة غير موجودة")
        if trip["status"] not in CANCELLABLE_TRIP_STATUSES:
            raise ApiError(400, "لا يمكن إلغاء الرحلة في هذه المرحلة بعد انطلاقها")

        cat = conn.execute("SELECT cancellation_fee FROM vehicle_categories WHERE id = ?", (trip["vehicle_category_id"],)).fetchone()
        fee = 0.0
        should_charge = False
        if trip["status"] in ("arrived", "waiting"):
            should_charge = True
        elif trip["status"] == "arriving" and trip["accepted_at"]:
            acc_dt = parse_iso(trip["accepted_at"])
            if acc_dt and (utc_now() - acc_dt).total_seconds() >= 120:
                should_charge = True

        if should_charge and cat:
            fee = float(cat["cancellation_fee"])
            if fee > 0 and trip["payment_method"] == "wallet":
                # Refund the hold first, then collect the fee from it.
                hold = float(trip["wallet_hold_amount"] or 0.0)
                if hold > 0:
                    wallet_credit(conn, uid, hold, "refund",
                                  f"استرداد حجز أجرة الرحلة الملغاة {trip['trip_number']}",
                                  f"Wallet hold refund for cancelled trip {trip['trip_number']}", str(trip_id))
                tx_fee = wallet_debit(
                    conn, uid, fee, "cancellation_fee",
                    f"رسوم إلغاء الرحلة {trip['trip_number']}",
                    f"Cancellation fee for trip {trip['trip_number']}",
                    str(trip_id),
                )
                if not tx_fee:
                    fee = 0.0  # never record a fee that was not collected
            elif trip["wallet_hold_amount"] and float(trip["wallet_hold_amount"]) > 0:
                wallet_credit(conn, uid, float(trip["wallet_hold_amount"]), "refund",
                              f"استرداد حجز أجرة الرحلة الملغاة {trip['trip_number']}",
                              f"Wallet hold refund for cancelled trip {trip['trip_number']}", str(trip_id))
        elif trip["wallet_hold_amount"] and float(trip["wallet_hold_amount"]) > 0:
            wallet_credit(conn, uid, float(trip["wallet_hold_amount"]), "refund",
                          f"استرداد حجز أجرة الرحلة الملغاة {trip['trip_number']}",
                          f"Wallet hold refund for cancelled trip {trip['trip_number']}", str(trip_id))
        if trip["coupon_code"]:
            conn.execute(
                "UPDATE coupons SET uses_count = MAX(0, uses_count - 1) WHERE UPPER(code) = UPPER(?)",
                (trip["coupon_code"],),
            )

        now = utc_now_iso()
        conn.execute(
            """
            UPDATE trips SET status = 'cancelled', cancelled_by = 'customer', wallet_hold_amount = 0,
                cancellation_reason = ?, cancellation_fee_applied = ?, cancelled_at = ?, updated_at = ?
            WHERE id = ?
            """,
            (reason, fee, now, now, trip_id),
        )
        updated = conn.execute("SELECT * FROM trips WHERE id = ?", (trip_id,)).fetchone()
        trip_payload = format_trip(conn, updated)
        cap_id = trip["captain_id"]
        cap_uid = None
        if cap_id:
            cap_row = conn.execute("SELECT user_id FROM captains WHERE id = ?", (cap_id,)).fetchone()
            cap_uid = int(cap_row["user_id"]) if cap_row else None

    BROKER.publish(
        "trip.cancelled",
        trip_payload,
        user_ids=[uid] + ([cap_uid] if cap_uid else []),
        captain_ids=[int(cap_id)] if cap_id else [],
        roles=["admin"],
    )
    return ok({
        "trip": trip_payload,
        "cancellation_fee": fee,
        "currency": resolved_currency(conn),
    }, "تم إلغاء الرحلة بنجاح")


def handle_customer_rate_trip(conn: sqlite3.Connection, headers: Any, trip_id: int, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    user = require_auth(conn, headers, "customer")
    uid = int(user["id"])
    rating = parse_positive_float(body.get("rating"), "التقييم", 1.0, 5.0)
    tip = parse_positive_float(body.get("tip_amount", 0), "الإكرامية", 0.0, 250000.0)
    comment = str(body.get("comment") or "").strip()[:500] or None

    wallet_events: list[tuple[int, float]] = []
    with write_tx(conn):
        trip = conn.execute("SELECT * FROM trips WHERE id = ? AND customer_id = ?", (trip_id, uid)).fetchone()
        if not trip:
            raise ApiError(404, "الرحلة غير موجودة")
        if trip["status"] not in ("completed", "payment_confirmed"):
            raise ApiError(400, "يمكن التقييم فقط بعد اكتمال الرحلة")

        dup = conn.execute(
            "SELECT id FROM reviews WHERE user_id = ? AND reviewable_type = 'trip' AND reviewable_id = ?",
            (uid, trip_id),
        ).fetchone()
        if dup:
            raise ApiError(409, "تم تقييم هذه الرحلة مسبقاً")

        if tip > 0:
            if not trip["captain_id"]:
                raise ApiError(400, "لا يوجد كابتن معين لإرسال الإكرامية")
            cap = conn.execute("SELECT user_id FROM captains WHERE id = ?", (trip["captain_id"],)).fetchone()
            tx_cust = wallet_debit(
                conn, uid, tip, "tip_debit",
                f"إكرامية للكابتن في الرحلة {trip['trip_number']}",
                f"Tip for trip {trip['trip_number']}", str(trip_id),
            )
            if not tx_cust:
                raise ApiError(400, "رصيد محفظتك غير كافٍ لإرسال الإكرامية")
            tx_cap = wallet_credit(
                conn, int(cap["user_id"]), tip, "tip_credit",
                f"إكرامية من الزبون للرحلة {trip['trip_number']}",
                f"Tip from customer for trip {trip['trip_number']}", str(trip_id),
            )
            conn.execute("UPDATE trips SET tip_amount = ?, updated_at = ? WHERE id = ?", (tip, utc_now_iso(), trip_id))
            wallet_events.append((uid, float(tx_cust["balance_after"])))
            wallet_events.append((int(cap["user_id"]), float(tx_cap["balance_after"])))

        conn.execute(
            "INSERT INTO reviews (user_id, reviewable_type, reviewable_id, rating, comment, created_at) VALUES (?, 'trip', ?, ?, ?, ?)",
            (uid, trip_id, rating, comment, utc_now_iso()),
        )

        if trip["captain_id"]:
            avg_row = conn.execute(
                """
                SELECT AVG(r.rating) AS avg_rating
                FROM reviews r JOIN trips t ON t.id = r.reviewable_id AND r.reviewable_type = 'trip'
                WHERE t.captain_id = ?
                """,
                (trip["captain_id"],),
            ).fetchone()
            if avg_row and avg_row["avg_rating"] is not None:
                cap_row = conn.execute("SELECT user_id FROM captains WHERE id = ?", (trip["captain_id"],)).fetchone()
                if cap_row:
                    conn.execute("UPDATE users SET rating = ?, updated_at = ? WHERE id = ?", (round(float(avg_row["avg_rating"]), 2), utc_now_iso(), cap_row["user_id"]))

    for w_uid, bal in wallet_events:
        BROKER.publish("wallet.updated", {"user_id": w_uid, "balance": bal}, user_ids=[w_uid])

    return ok({"trip_id": trip_id, "rating": rating, "tip_amount": tip}, "شكراً لك، تم تسجيل تقييمك بنجاح")


def handle_customer_trip_history(conn: sqlite3.Connection, headers: Any, query: dict[str, list[str]]) -> tuple[int, dict[str, Any]]:
    user = require_auth(conn, headers, "customer")
    page = parse_int((query.get("page") or ["1"])[0], "رقم الصفحة", 1, 100_000)
    per_page = parse_int((query.get("per_page") or ["15"])[0], "عدد النتائج بالصفحة", 1, 50)
    offset = (page - 1) * per_page

    total = conn.execute(
        "SELECT COUNT(*) AS cnt FROM trips WHERE customer_id = ? AND status IN ('completed', 'payment_confirmed', 'cancelled', 'no_driver_found')",
        (user["id"],),
    ).fetchone()["cnt"]
    rows = conn.execute(
        """
        SELECT * FROM trips
        WHERE customer_id = ? AND status IN ('completed', 'payment_confirmed', 'cancelled', 'no_driver_found')
        ORDER BY id DESC LIMIT ? OFFSET ?
        """,
        (user["id"], per_page, offset),
    ).fetchall()

    return ok({
        "items": [format_trip(conn, r) for r in rows],
        "pagination": {"current_page": page, "per_page": per_page, "total": int(total)},
    })


def handle_get_wallet(conn: sqlite3.Connection, headers: Any, query: dict[str, list[str]]) -> tuple[int, dict[str, Any]]:
    user = require_auth(conn, headers, "customer")
    wallet = ensure_wallet(conn, int(user["id"]))
    flt = (query.get("filter") or ["all"])[0]
    sql = "SELECT * FROM wallet_transactions WHERE wallet_id = ?"
    params: list[Any] = [wallet["id"]]
    if flt in ("credit", "debit"):
        sql += " AND type = ?"
        params.append(flt)
    sql += " ORDER BY id DESC LIMIT 50"
    txns = [dict(r) for r in conn.execute(sql, params).fetchall()]
    return ok({
        "balance": float(wallet["balance"]),
        "currency": wallet["currency"],
        "points": int(wallet["points"]),
        "is_active": bool(wallet["is_active"]),
        "transactions": txns,
    })


def handle_wallet_topup(conn: sqlite3.Connection, headers: Any, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    user = require_auth(conn, headers, "customer")
    uid = int(user["id"])
    amount = parse_positive_float(body.get("amount"), "المبلغ", 1000.0, 1_000_000.0)
    gateway = str(body.get("gateway", "")).strip()
    if gateway not in ALLOWED_GATEWAYS:
        raise ApiError(422, "بوابة الشحن غير مدعومة")
    if gateway == "voucher" and len(str(body.get("voucher_code", "")).strip()) < 4:
        raise ApiError(422, "يرجى إدخال رمز كارت الشحن الصحيح")

    if not _sandbox(conn):
        raise ApiError(503, "يلزم تأكيد الدفع من بوابة الدفع في وضع الإنتاج", code="PAYMENT_PROVIDER_NOT_CONFIGURED")

    labels = {
        "zain_cash": ("شحن المحفظة عبر زين كاش", "Wallet top-up via Zain Cash"),
        "qi_card": ("شحن المحفظة عبر بطاقة كي كارد Qi Card", "Wallet top-up via Qi Card"),
        "mastercard": ("شحن المحفظة عبر ماستركارد", "Wallet top-up via Mastercard"),
        "voucher": ("شحن المحفظة عبر كارت شحن داربي", "Wallet top-up via Darbi Voucher"),
    }
    desc_ar, desc_en = labels[gateway]
    points = int(amount // 1000)
    idem = _idem_key(body, headers)
    try:
        replay = idempotency_claim(conn, uid, "wallet_topup", idem)
    except ValueError as exc:
        raise ApiError(409, "طلب شحن مكرر قيد المعالجة") from exc
    if replay is not None:
        return ok(replay, "تم شحن المحفظة بنجاح")
    try:
        with write_tx(conn):
            txn = wallet_credit(conn, uid, amount, f"topup_{gateway}", desc_ar, desc_en, points_delta=points)
            wallet = ensure_wallet(conn, uid)
    except Exception:
        idempotency_release(conn, uid, "wallet_topup", idem)
        raise

    BROKER.publish("wallet.updated", {"user_id": uid, "balance": float(wallet["balance"]), "points": int(wallet["points"])}, user_ids=[uid])
    result = {
        "new_balance": float(wallet["balance"]),
        "balance": float(wallet["balance"]),
        "currency": wallet["currency"],
        "points": int(wallet["points"]),
        "transaction_number": txn["transaction_number"],
    }
    idempotency_complete(conn, uid, "wallet_topup", idem, result)
    return ok(result, f"تم شحن المحفظة بنجاح بمبلغ {int(amount):,} {resolved_currency_symbol(conn)}")


def handle_apply_coupon(conn: sqlite3.Connection, headers: Any, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    require_auth(conn, headers, "customer")
    code = str(body.get("code", "")).strip()
    raw_amt = body.get("fare") if body.get("fare") is not None else body.get("amount", 0)
    amount = parse_positive_float(raw_amt, "المبلغ", 0.0, 100_000_000.0)
    service = str(body.get("service", "taxi"))
    cp, discount, err = validate_and_calc_coupon(conn, code, amount, service)
    if err or not cp:
        raise ApiError(400, err or "كود الخصم غير صالح")
    return ok({
        "code": cp["code"],
        "discount_type": cp["discount_type"],
        "discount_value": float(cp["discount_value"]),
        "discount_amount": discount,
        "final_amount": max(0.0, amount - discount),
        "currency": resolved_currency(conn),
    }, "تم تطبيق كود الخصم بنجاح")


def handle_customer_complaints(conn: sqlite3.Connection, headers: Any, method: str, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    user = require_auth(conn, headers, "customer")
    uid = int(user["id"])
    if method == "GET":
        rows = conn.execute("SELECT * FROM complaints WHERE user_id = ? ORDER BY id DESC LIMIT 50", (uid,)).fetchall()
        return ok([dict(r) for r in rows])

    subject = str(body.get("subject", "")).strip()
    description = str(body.get("description", "")).strip()
    trip_id = body.get("trip_id")
    if not subject or not description:
        raise ApiError(422, "عنوان الشكوى والتفاصيل مطلوبان")
    if trip_id is not None:
        t = conn.execute("SELECT id FROM trips WHERE id = ? AND customer_id = ?", (trip_id, uid)).fetchone()
        if not t:
            raise ApiError(404, "الرحلة المحددة غير موجودة")

    now = utc_now_iso()
    with write_tx(conn):
        cur = conn.execute(
            """
            INSERT INTO complaints (user_id, trip_id, role, subject, description, status, created_at, updated_at)
            VALUES (?, ?, 'customer', ?, ?, 'open', ?, ?)
            """,
            (uid, trip_id, subject[:150], description[:1000], now, now),
        )
        row = dict(conn.execute("SELECT * FROM complaints WHERE id = ?", (cur.lastrowid,)).fetchone())
    BROKER.publish("complaint.created", row, roles=["admin"])
    return ok(row, "تم استلام شكواك بنجاح وسيتابعها فريق الدعم", status=201)


def handle_list_shops(conn: sqlite3.Connection, headers: Any, query: dict[str, list[str]]) -> tuple[int, dict[str, Any]]:
    require_auth(conn, headers, "customer")
    stype = (query.get("type") or ["food"])[0]
    if stype not in ("food", "market"):
        raise ApiError(422, "نوع المتجر يجب أن يكون food أو market")
    search = (query.get("search") or [""])[0].strip()[:80]
    cat = (query.get("category") or [""])[0].strip()

    sql = "SELECT * FROM shops WHERE type = ? AND is_open = 1"
    params: list[Any] = [stype]
    if search:
        sql += " AND (name_ar LIKE ? OR name_en LIKE ? OR category_tag LIKE ?)"
        pat = f"%{search}%"
        params.extend([pat, pat, pat])
    if cat and cat != "all":
        sql += " AND category_tag LIKE ?"
        params.append(f"%{cat}%")
    sql += " ORDER BY is_featured DESC, rating DESC"

    rows = conn.execute(sql, params).fetchall()
    return ok([
        {
            "id": int(r["id"]),
            "name_ar": r["name_ar"],
            "name_en": r["name_en"],
            "type": r["type"],
            "category_tag": r["category_tag"],
            "logo_url": r["logo_url"],
            "cover_url": r["cover_url"],
            "rating": float(r["rating"]),
            "review_count": int(r["review_count"]),
            "estimated_delivery_mins": int(r["estimated_delivery_mins"]),
            "delivery_fee": float(r["delivery_fee"]),
            "min_order_amount": float(r["min_order_amount"]),
            "currency": resolved_currency(conn),
            "address": r["address_text"],
            "is_open": bool(r["is_open"]),
            "is_featured": bool(r["is_featured"]),
        }
        for r in rows
    ])


def handle_shop_details(conn: sqlite3.Connection, headers: Any, shop_id: int) -> tuple[int, dict[str, Any]]:
    require_auth(conn, headers, "customer")
    shop = conn.execute("SELECT * FROM shops WHERE id = ?", (shop_id,)).fetchone()
    if not shop:
        raise ApiError(404, "المتجر غير موجود")
    cats = conn.execute("SELECT * FROM product_categories WHERE shop_id = ? AND is_active = 1 ORDER BY sort_order", (shop_id,)).fetchall()
    cat_list = []
    for c in cats:
        prods = conn.execute("SELECT * FROM products WHERE product_category_id = ? AND is_available = 1", (c["id"],)).fetchall()
        cat_list.append({
            "id": int(c["id"]),
            "name_ar": c["name_ar"],
            "name_en": c["name_en"],
            "products": [
                {
                    "id": int(p["id"]),
                    "name_ar": p["name_ar"],
                    "name_en": p["name_en"],
                    "description_ar": p["description_ar"],
                    "price": float(p["price"]),
                    "discount_price": float(p["discount_price"]) if p["discount_price"] is not None else None,
                    "effective_price": float(p["discount_price"] if p["discount_price"] is not None else p["price"]),
                    "image_url": p["image_url"],
                    "calories": p["calories"],
                }
                for p in prods
            ],
        })
    return ok({
        "id": int(shop["id"]),
        "name_ar": shop["name_ar"],
        "name_en": shop["name_en"],
        "type": shop["type"],
        "category_tag": shop["category_tag"],
        "logo_url": shop["logo_url"],
        "cover_url": shop["cover_url"],
        "rating": float(shop["rating"]),
        "review_count": int(shop["review_count"]),
        "estimated_delivery_mins": int(shop["estimated_delivery_mins"]),
        "delivery_fee": float(shop["delivery_fee"]),
        "min_order_amount": float(shop["min_order_amount"]),
        "currency": resolved_currency(conn),
        "categories": cat_list,
    })


def handle_place_order(conn: sqlite3.Connection, headers: Any, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    user = require_auth(conn, headers, "customer")
    uid = int(user["id"])
    shop_id = parse_int(body.get("shop_id"), "المتجر", 1)
    d_lat, d_lng = validate_lat_lng(body.get("delivery_lat"), body.get("delivery_lng"), "التوصيل")
    d_addr = str(body.get("delivery_address", "")).strip()
    phone = str(body.get("customer_phone", "")).strip() or user["phone"]
    payment_method = str(body.get("payment_method", "cash"))
    items = body.get("items") or []
    if not d_addr or not isinstance(items, list) or not items:
        raise ApiError(422, "العنوان وعناصر الطلب مطلوبة")
    if payment_method not in ALLOWED_PAYMENT_METHODS:
        raise ApiError(422, "طريقة الدفع غير مدعومة")
    _require_online_payment(payment_method, conn)
    require_in_service_area(d_lat, d_lng)
    if len(items) > 50 or len(d_addr) > 255:
        raise ApiError(422, "بيانات الطلب كبيرة جداً")
    normalized_phone = normalize_phone(phone, resolved_default_country_code(conn))
    if normalized_phone is None:
        raise ApiError(422, "رقم هاتف التوصيل غير صحيح")
    phone = normalized_phone
    idem = _idem_key(body, headers)
    try:
        replay = idempotency_claim(conn, uid, "place_order", idem)
    except ValueError as exc:
        raise ApiError(409, "طلب مكرر قيد المعالجة") from exc
    if replay is not None:
        return ok(replay, "تم إنشاء الطلب بنجاح", status=201)

    try:
        return _place_order_tx(conn, uid, shop_id, d_lat, d_lng, d_addr, phone, payment_method, items, body, idem)
    except Exception:
        idempotency_release(conn, uid, "place_order", idem)
        raise


def _place_order_tx(conn, uid, shop_id, d_lat, d_lng, d_addr, phone, payment_method, items, body, idem):
    with write_tx(conn):
        shop = conn.execute("SELECT * FROM shops WHERE id = ? AND is_open = 1", (shop_id,)).fetchone()
        if not shop:
            raise ApiError(404, "المتجر غير موجود أو مغلق حالياً")

        subtotal = 0.0
        prepared_items = []
        for item in items:
            if not isinstance(item, dict):
                raise ApiError(422, "بيانات عنصر الطلب غير صالحة")
            pid = parse_int(item.get("product_id"), "المنتج", 1)
            qty = parse_int(item.get("quantity"), "الكمية", 1, 50)
            prod = conn.execute(
                "SELECT * FROM products WHERE id = ? AND shop_id = ? AND is_available = 1",
                (pid, shop_id),
            ).fetchone()
            if not prod:
                raise ApiError(422, "أحد المنتجات غير متوفر أو لا يتبع هذا المتجر")
            unit_price = float(prod["discount_price"] if prod["discount_price"] is not None else prod["price"])
            line_total = round(unit_price * qty, 2)
            subtotal += line_total
            prepared_items.append((pid, prod["name_ar"], unit_price, qty, line_total, item.get("notes")))

        if subtotal < float(shop["min_order_amount"]):
            raise ApiError(400, f"الحد الأدنى للطلب هو {int(shop['min_order_amount']):,} {resolved_currency_symbol(conn)}")

        delivery_fee = float(shop["delivery_fee"])
        total = round(subtotal + delivery_fee, 2)
        now = utc_now_iso()
        order_num = f"ORD-{utc_now().strftime('%Y%m%d')}-{secrets.token_hex(3).upper()}"

        if payment_method == "wallet":
            tx = wallet_debit(
                conn, uid, total, "order_payment",
                f"دفع قيمة الطلب من {shop['name_ar']}",
                f"Order payment for {shop['name_en']}",
                order_num,
            )
            if not tx:
                raise ApiError(400, "رصيد محفظتك غير كافٍ لإتمام الطلب")
            pay_status = "paid"
        else:
            pay_status = "pending"

        cur = conn.execute(
            """
            INSERT INTO orders (
                order_number, customer_id, shop_id, order_type, status,
                delivery_address, delivery_lat, delivery_lng, customer_phone, notes,
                subtotal, delivery_fee, discount_amount, total_amount, currency,
                payment_method, payment_status, estimated_delivery_mins, created_at, updated_at
            ) VALUES (?, ?, ?, ?, 'pending', ?, ?, ?, ?, ?, ?, ?, 0.0, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                order_num, uid, shop_id, shop["type"], d_addr, d_lat, d_lng, phone, body.get("notes"),
                subtotal, delivery_fee, total, resolved_currency(conn), payment_method, pay_status, int(shop["estimated_delivery_mins"]), now, now,
            ),
        )
        oid = int(cur.lastrowid)
        for pid, pname, up, qty, lt, notes in prepared_items:
            conn.execute(
                "INSERT INTO order_items (order_id, product_id, product_name_ar, unit_price, quantity, total_price, special_notes, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (oid, pid, pname, up, qty, lt, notes, now),
            )

    result = {
        "order_id": oid,
        "order_number": order_num,
        "status": "pending",
        "total_amount": total,
        "currency": resolved_currency(conn),
        "estimated_delivery_mins": int(shop["estimated_delivery_mins"]),
    }
    idempotency_complete(conn, uid, "place_order", idem, result)
    return ok(result, "تم إنشاء الطلب بنجاح", status=201)


def handle_active_orders(conn: sqlite3.Connection, headers: Any) -> tuple[int, dict[str, Any]]:
    user = require_auth(conn, headers, "customer")
    rows = conn.execute(
        """
        SELECT o.*, s.name_ar AS shop_name FROM orders o JOIN shops s ON s.id = o.shop_id
        WHERE o.customer_id = ? AND o.status IN ('pending', 'confirmed', 'preparing', 'ready_for_pickup', 'out_for_delivery')
        ORDER BY o.id DESC
        """,
        (user["id"],),
    ).fetchall()
    return ok([
        {
            "id": int(r["id"]),
            "order_number": r["order_number"],
            "shop_name": r["shop_name"],
            "order_type": r["order_type"],
            "status": r["status"],
            "total_amount": float(r["total_amount"]),
            "currency": r["currency"],
        }
        for r in rows
    ])


def handle_track_order(conn: sqlite3.Connection, headers: Any, order_id: int) -> tuple[int, dict[str, Any]]:
    user = require_auth(conn, headers, "customer")
    o = conn.execute(
        "SELECT o.*, s.name_ar AS shop_name, s.logo_url, s.address_text AS shop_addr FROM orders o JOIN shops s ON s.id = o.shop_id WHERE o.id = ? AND o.customer_id = ?",
        (order_id, user["id"]),
    ).fetchone()
    if not o:
        raise ApiError(404, "الطلب غير موجود")
    items = conn.execute("SELECT * FROM order_items WHERE order_id = ?", (order_id,)).fetchall()
    return ok({
        "id": int(o["id"]),
        "order_number": o["order_number"],
        "status": o["status"],
        "order_type": o["order_type"],
        "shop": {"name_ar": o["shop_name"], "logo_url": o["logo_url"], "address": o["shop_addr"]},
        "delivery_address": o["delivery_address"],
        "subtotal": float(o["subtotal"]),
        "delivery_fee": float(o["delivery_fee"]),
        "total_amount": float(o["total_amount"]),
        "currency": o["currency"],
        "items": [{"name": i["product_name_ar"], "quantity": int(i["quantity"]), "unit_price": float(i["unit_price"]), "total": float(i["total_price"])} for i in items],
        "created_at": o["created_at"],
    })


def handle_delivery_estimate(conn: sqlite3.Connection, headers: Any, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    require_auth(conn, headers, "customer")
    p_lat, p_lng = validate_lat_lng(body.get("pickup_lat"), body.get("pickup_lng"), "الاستلام")
    d_lat, d_lng = validate_lat_lng(body.get("dropoff_lat"), body.get("dropoff_lng"), "التسليم")
    pkg_type = str(body.get("package_type", "small_box"))
    if pkg_type not in ("documents", "small_box", "medium_box", "large_cargo", "fragile"):
        raise ApiError(422, "نوع الطرد غير صالح")
    require_in_service_area(p_lat, p_lng); require_in_service_area(d_lat, d_lng)
    is_fragile = bool(body.get("is_fragile", False))
    dist = max(0.5, round(haversine_km(p_lat, p_lng, d_lat, d_lng) * 1.25, 2))
    fare = calculate_delivery_fare(conn, dist, pkg_type, is_fragile)
    return ok({
        "distance_km": dist,
        "estimated_fare": fare,
        "currency": resolved_currency(conn),
        "package_type": pkg_type,
        "is_fragile": is_fragile,
    })


def handle_delivery_request(conn: sqlite3.Connection, headers: Any, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    user = require_auth(conn, headers, "customer")
    uid = int(user["id"])
    p_lat, p_lng = validate_lat_lng(body.get("pickup_lat"), body.get("pickup_lng"), "الاستلام")
    d_lat, d_lng = validate_lat_lng(body.get("dropoff_lat"), body.get("dropoff_lng"), "التسليم")
    pkg_type = str(body.get("package_type", "small_box"))
    pay_method = str(body.get("payment_method", "wallet"))
    if pkg_type not in ("documents", "small_box", "medium_box", "large_cargo", "fragile"):
        raise ApiError(422, "نوع الطرد غير صالح")
    if pay_method not in ("cash_pickup", "cash_delivery", "wallet", "zain_cash", "qi_card"):
        raise ApiError(422, "طريقة الدفع غير مدعومة")
    _require_online_payment(pay_method, conn)
    require_in_service_area(p_lat, p_lng); require_in_service_area(d_lat, d_lng)

    sender_name = str(body.get("sender_name", "")).strip()
    sender_phone = str(body.get("sender_phone", "")).strip()
    p_addr = str(body.get("pickup_address", "")).strip()
    rec_name = str(body.get("recipient_name", "")).strip()
    rec_phone = str(body.get("recipient_phone", "")).strip()
    d_addr = str(body.get("dropoff_address", "")).strip()
    if not all([sender_name, sender_phone, p_addr, rec_name, rec_phone, d_addr]):
        raise ApiError(422, "يرجى إكمال بيانات المرسل والمستلم والعناوين")
    sender_phone = normalize_phone(sender_phone, resolved_default_country_code(conn)) or ""
    rec_phone = normalize_phone(rec_phone, resolved_default_country_code(conn)) or ""
    if not sender_phone or not rec_phone:
        raise ApiError(422, "أرقام هواتف المرسل والمستلم يجب أن تكون صحيحة بصيغة دولية أو محلية")

    is_fragile = bool(body.get("is_fragile", False))
    weight_kg = parse_positive_float(body.get("weight_kg", 1.0), "الوزن", 0.1, 500.0)
    dist = max(0.5, round(haversine_km(p_lat, p_lng, d_lat, d_lng) * 1.25, 2))
    fare = calculate_delivery_fare(conn, dist, pkg_type, is_fragile)
    track_num = f"PKG-{utc_now().strftime('%Y%m%d')}-{secrets.token_hex(3).upper()}"
    now = utc_now_iso()

    with write_tx(conn):
        if pay_method == "wallet":
            tx = wallet_debit(conn, uid, fare, "delivery_payment", "دفع رسوم توصيل طرد داربي", "Darbi delivery payment", track_num)
            if not tx:
                raise ApiError(400, "رصيد محفظتك غير كافٍ لدفع رسوم التوصيل")
            pay_status = "paid"
        else:
            pay_status = "pending"

        cur = conn.execute(
            """
            INSERT INTO delivery_packages (
                tracking_number, customer_id, sender_name, sender_phone, pickup_address, pickup_lat, pickup_lng,
                recipient_name, recipient_phone, dropoff_address, dropoff_lat, dropoff_lng,
                package_type, weight_kg, is_fragile, package_description, distance_km, delivery_fee,
                currency, payment_method, payment_status, status, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?)
            """,
            (
                track_num, uid, sender_name, sender_phone, p_addr, p_lat, p_lng,
                rec_name, rec_phone, d_addr, d_lat, d_lng,
                pkg_type, weight_kg, 1 if is_fragile else 0, body.get("package_description"), dist, fare,
                resolved_currency(conn), pay_method, pay_status, now, now,
            ),
        )
        pkg_id = int(cur.lastrowid)

    return ok({
        "package_id": pkg_id,
        "tracking_number": track_num,
        "fare": fare,
        "currency": resolved_currency(conn),
        "status": "pending",
    }, "تم إنشاء طلب توصيل الطرد بنجاح", status=201)


def handle_track_package(conn: sqlite3.Connection, headers: Any, pkg_id: int) -> tuple[int, dict[str, Any]]:
    user = require_auth(conn, headers, "customer")
    pkg = conn.execute("SELECT * FROM delivery_packages WHERE id = ? AND customer_id = ?", (pkg_id, user["id"])).fetchone()
    if not pkg:
        raise ApiError(404, "الطرد غير موجود")
    return ok(dict(pkg))


def handle_cancel_order(conn: sqlite3.Connection, headers: Any, order_id: int) -> tuple[int, dict[str, Any]]:
    user = require_auth(conn, headers, "customer")
    uid = int(user["id"])
    with write_tx(conn):
        order = conn.execute("SELECT * FROM orders WHERE id = ? AND customer_id = ?", (order_id, uid)).fetchone()
        if not order:
            raise ApiError(404, "الطلب غير موجود")
        if order["status"] not in ("pending", "confirmed"):
            raise ApiError(400, "لا يمكن إلغاء الطلب بعد بدء التحضير، تواصل مع الدعم")
        refund = 0.0
        if order["payment_method"] == "wallet" and order["payment_status"] == "paid":
            refund = float(order["total_amount"])
            wallet_credit(conn, uid, refund, "refund",
                          f"استرداد قيمة الطلب الملغي {order['order_number']}",
                          f"Refund for cancelled order {order['order_number']}", str(order_id))
        conn.execute(
            "UPDATE orders SET status = 'cancelled', payment_status = ?, updated_at = ? WHERE id = ?",
            ("refunded" if refund else order["payment_status"], utc_now_iso(), order_id),
        )
    return ok({"order_id": order_id, "status": "cancelled", "refund_amount": refund, "currency": resolved_currency(conn)},
              "تم إلغاء الطلب بنجاح")


def handle_cancel_package(conn: sqlite3.Connection, headers: Any, pkg_id: int) -> tuple[int, dict[str, Any]]:
    user = require_auth(conn, headers, "customer")
    uid = int(user["id"])
    with write_tx(conn):
        pkg = conn.execute("SELECT * FROM delivery_packages WHERE id = ? AND customer_id = ?", (pkg_id, uid)).fetchone()
        if not pkg:
            raise ApiError(404, "الطرد غير موجود")
        if pkg["status"] != "pending":
            raise ApiError(400, "لا يمكن إلغاء الطرد بعد إسناده أو استلامه، تواصل مع الدعم")
        refund = 0.0
        if pkg["payment_method"] == "wallet" and pkg["payment_status"] == "paid":
            refund = float(pkg["delivery_fee"])
            wallet_credit(conn, uid, refund, "refund",
                          f"استرداد رسوم الطرد الملغي {pkg['tracking_number']}",
                          f"Refund for cancelled package {pkg['tracking_number']}", str(pkg_id))
        conn.execute(
            "UPDATE delivery_packages SET status = 'cancelled', payment_status = ?, updated_at = ? WHERE id = ?",
            ("refunded" if refund else pkg["payment_status"], utc_now_iso(), pkg_id),
        )
    return ok({"package_id": pkg_id, "status": "cancelled", "refund_amount": refund, "currency": resolved_currency(conn)},
              "تم إلغاء طلب التوصيل بنجاح")
