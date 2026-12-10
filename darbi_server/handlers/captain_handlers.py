"""Captain REST API handlers (Profile, KYC Docs, Dashboard, Status, GPS, Trips, Wallet, Payouts, Complaints)."""

from __future__ import annotations

import json
import sqlite3
from datetime import timedelta
from typing import Any

from ..config import (
    ALLOWED_PAYOUT_GATEWAYS,
    ALLOWED_TRIP_TRANSITIONS,
    CAPTAIN_BUSY_STATUSES,
    CANCELLABLE_TRIP_STATUSES,
)
from ..db import get_setting, log_audit, write_tx
from ..dispatch import get_busy_captain_ids, parse_rejected_ids
from ..events import BROKER
from ..http_utils import ApiError, ok, parse_positive_float, require_auth, require_captain, validate_document_url, validate_lat_lng
from ..pricing import (
    calculate_commission_split,
    calculate_taxi_fare,
    ensure_wallet,
    haversine_km,
    extract_idempotency_key,
    idempotency_claim,
    idempotency_complete,
    idempotency_release,
    wallet_credit,
    wallet_debit,
)
from ..security import normalize_phone, parse_iso, utc_now, utc_now_iso
from ..serializers import create_notification, format_captain, format_trip


def _captain_commission_rate(conn: sqlite3.Connection, captain_id: int) -> float:
    veh = conn.execute(
        """
        SELECT vc.commission_rate FROM captain_vehicles cv
        JOIN vehicle_categories vc ON vc.id = cv.vehicle_category_id
        WHERE cv.captain_id = ? AND cv.is_active = 1 LIMIT 1
        """,
        (captain_id,),
    ).fetchone()
    if veh and veh["commission_rate"] is not None:
        return float(veh["commission_rate"])
    return float(get_setting(conn, "captain_commission_rate", "15"))


def handle_captain_profile(conn: sqlite3.Connection, headers: Any, method: str, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    user = require_auth(conn, headers, "captain")
    cap = require_captain(conn, user, require_approved=False)

    if method == "POST":
        updates_u: list[str] = []
        params_u: list[Any] = []
        if body.get("name"):
            clean_name = str(body["name"]).strip()
            if len(clean_name) < 2:
                raise ApiError(422, "الاسم غير صالح")
            updates_u.append("name = ?")
            params_u.append(clean_name)
        if body.get("locale") in ("ar", "en"):
            updates_u.append("locale = ?")
            params_u.append(body["locale"])
        if updates_u:
            updates_u.append("updated_at = ?")
            params_u.append(utc_now_iso())
            params_u.append(user["id"])
            with write_tx(conn):
                conn.execute(f"UPDATE users SET {', '.join(updates_u)} WHERE id = ?", params_u)
        cap = require_captain(conn, user, require_approved=False)

    return ok(format_captain(conn, cap))


def handle_captain_documents(conn: sqlite3.Connection, headers: Any, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    user = require_auth(conn, headers, "captain")
    cap = require_captain(conn, user, require_approved=False)
    cap_id = int(cap["id"])
    allowed_types = {"national_id", "driver_license", "vehicle_registration", "vehicle_photo", "profile_photo"}

    docs_input = body.get("documents")
    items: list[tuple[str, str]] = []
    if isinstance(docs_input, list):
        for d in docs_input:
            if isinstance(d, dict) and d.get("doc_type") in allowed_types and d.get("file_url"):
                items.append((d["doc_type"], validate_document_url(d["file_url"])))
    elif isinstance(docs_input, dict):
        for k, v in docs_input.items():
            if k in allowed_types and v:
                items.append((k, validate_document_url(v)))
    elif body.get("doc_type") in allowed_types and body.get("file_url"):
        items.append((body["doc_type"], validate_document_url(body["file_url"])))

    if not items:
        raise ApiError(422, "يرجى إرسال وثيقة صالحة واحدة على الأقل")

    now = utc_now_iso()
    with write_tx(conn):
        for dtype, furl in items:
            conn.execute(
                """
                INSERT OR REPLACE INTO captain_documents (captain_id, doc_type, file_url, status, rejection_reason, created_at, updated_at)
                VALUES (?, ?, ?, 'pending', NULL, ?, ?)
                """,
                (cap_id, dtype, furl, now, now),
            )
        if cap["verification_status"] in ("rejected", "approved"):
            # Replacing a reviewed document requires re-review before working.
            conn.execute(
                "UPDATE captains SET verification_status = 'pending', rejection_reason = NULL, is_online = 0, updated_at = ? WHERE id = ?",
                (now, cap_id),
            )
        cap_row = conn.execute("SELECT * FROM captains WHERE id = ?", (cap_id,)).fetchone()
        cap_payload = format_captain(conn, cap_row)

    BROKER.publish("kyc.updated", {"action": "documents_uploaded", "captain": cap_payload}, roles=["admin"])
    return ok(cap_payload, "تم رفع الوثائق بنجاح وبانتظار مراجعة الإدارة")


def _get_pending_for_captain(conn: sqlite3.Connection, cap: dict[str, Any]) -> list[dict[str, Any]]:
    if not cap["is_online"] or cap["verification_status"] != "approved":
        return []
    veh = conn.execute(
        "SELECT vehicle_category_id FROM captain_vehicles WHERE captain_id = ? AND is_active = 1 LIMIT 1",
        (cap["id"],),
    ).fetchone()
    if not veh:
        return []
    cap_id = int(cap["id"])
    rows = conn.execute(
        """
        SELECT * FROM trips
        WHERE status = 'pending' AND captain_id IS NULL AND vehicle_category_id = ?
        ORDER BY id DESC LIMIT 20
        """,
        (veh["vehicle_category_id"],),
    ).fetchall()

    if cap_id in get_busy_captain_ids(conn):
        return []
    loc_dt = parse_iso(cap["last_location_at"])
    if not loc_dt or loc_dt < utc_now() - timedelta(minutes=5):
        return []
    cat_code_row = conn.execute("SELECT code FROM vehicle_categories WHERE id = ?", (veh["vehicle_category_id"],)).fetchone()
    if cat_code_row and cat_code_row["code"] == "women" and cap.get("gender") != "female":
        return []
    results = []
    for r in rows:
        if cap_id in parse_rejected_ids(r["rejected_captain_ids"]):
            continue
        if cap["current_lat"] is None or haversine_km(
            float(cap["current_lat"]), float(cap["current_lng"]),
            float(r["pickup_lat"]), float(r["pickup_lng"]),
        ) > 15.0:
            continue
        if (
            cap["destination_mode_enabled"]
            and cap["destination_lat"] is not None
            and cap["destination_lng"] is not None
        ):
            dest_lat = float(cap["destination_lat"])
            dest_lng = float(cap["destination_lng"])
            d_drop = haversine_km(float(r["dropoff_lat"]), float(r["dropoff_lng"]), dest_lat, dest_lng)
            d_pick = haversine_km(float(r["pickup_lat"]), float(r["pickup_lng"]), dest_lat, dest_lng)
            if d_drop > 6.0 and d_drop >= d_pick:
                continue
        results.append(format_trip(conn, r, hide_customer_contact=True))
    return results


def handle_captain_dashboard(conn: sqlite3.Connection, headers: Any) -> tuple[int, dict[str, Any]]:
    user = require_auth(conn, headers, "captain")
    cap = require_captain(conn, user, require_approved=False)
    cap_id = int(cap["id"])

    today_prefix = (utc_now() + timedelta(hours=3)).strftime("%Y-%m-%d")  # Asia/Baghdad
    stats = conn.execute(
        """
        SELECT
            COUNT(*) AS today_trips,
            COALESCE(SUM(captain_net_amount), 0) AS today_earnings,
            COALESCE(SUM(final_fare), 0) AS today_gross,
            COALESCE(SUM(commission_amount), 0) AS today_commission
        FROM trips
        WHERE captain_id = ? AND status = 'payment_confirmed' AND substr(payment_confirmed_at, 1, 10) = ?
        """,
        (cap_id, today_prefix),
    ).fetchone()

    placeholders = ",".join("?" for _ in CAPTAIN_BUSY_STATUSES)
    active_row = conn.execute(
        f"SELECT * FROM trips WHERE captain_id = ? AND status IN ({placeholders}) ORDER BY id DESC LIMIT 1",
        (cap_id, *CAPTAIN_BUSY_STATUSES),
    ).fetchone()

    online_secs = int(cap["total_online_seconds"] or 0)
    if cap["is_online"] and cap["online_started_at"]:
        started = parse_iso(cap["online_started_at"])
        if started:
            online_secs += max(0, int((utc_now() - started).total_seconds()))

    zones = [
        dict(z)
        for z in conn.execute(
            "SELECT id, name_ar, name_en, center_lat, center_lng, radius_km, surge_multiplier FROM zones WHERE is_active = 1 ORDER BY id"
        ).fetchall()
    ]
    wallet = ensure_wallet(conn, int(user["id"]))

    return ok({
        "captain": format_captain(conn, cap),
        "kpis": {
            "today_earnings_iqd": round(float(stats["today_earnings"]), 2),
            "today_gross_iqd": round(float(stats["today_gross"]), 2),
            "today_commission_iqd": round(float(stats["today_commission"]), 2),
            "today_trips": int(stats["today_trips"]),
            "online_hours": round(online_secs / 3600.0, 2),
            "acceptance_rate": float(cap["acceptance_rate"]),
            "rating": round(float(user["rating"]), 2),
            "total_trips_completed": int(cap["total_trips_completed"]),
            "wallet_balance": float(wallet["balance"]),
            "daily_goal_target": int(float(get_setting(conn, "captain_daily_goal_trips", "10"))),
            "daily_goal_bonus_iqd": float(get_setting(conn, "captain_daily_goal_bonus_iqd", "15000")),
        },
        "active_trip": format_trip(conn, active_row) if active_row else None,
        "pending_trips": _get_pending_for_captain(conn, cap),
        "zones": zones,
        "commission_rate": _captain_commission_rate(conn, cap_id),
    })


def handle_captain_status(conn: sqlite3.Connection, headers: Any, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    user = require_auth(conn, headers, "captain")
    cap = require_captain(conn, user, require_approved=False)
    cap_id = int(cap["id"])
    is_online = bool(body.get("is_online", cap["is_online"]))
    auto_accept = body.get("auto_accept")

    lat = body.get("lat")
    lng = body.get("lng")
    if lat is not None or lng is not None:
        lat, lng = validate_lat_lng(lat, lng, "موقع الكابتن")
    if is_online:
        if cap["verification_status"] != "approved":
            raise ApiError(403, "لا يمكن الاتصال بالشبكة قبل موافقة الإدارة على وثائق التوثيق (KYC)", code="KYC_NOT_APPROVED")
        if lat is None and (cap["current_lat"] is None or cap["current_lng"] is None):
            raise ApiError(422, "يرجى تفعيل صلاحية الموقع GPS قبل الاتصال بالشبكة", code="GPS_REQUIRED")

    if not is_online and cap_id in get_busy_captain_ids(conn):
        raise ApiError(409, "لا يمكن الخروج من الشبكة أثناء رحلة نشطة")
    now_dt = utc_now()
    now_iso = now_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    total_online_secs = int(cap["total_online_seconds"] or 0)
    online_started = cap["online_started_at"]

    if is_online and not cap["is_online"]:
        online_started = now_iso
    elif not is_online and cap["is_online"]:
        if cap["online_started_at"]:
            started = parse_iso(cap["online_started_at"])
            if started:
                total_online_secs += max(0, int((now_dt - started).total_seconds()))
        online_started = None

    with write_tx(conn):
        conn.execute(
            """
            UPDATE captains SET
                is_online = ?,
                auto_accept = ?,
                current_lat = COALESCE(?, current_lat),
                current_lng = COALESCE(?, current_lng),
                last_location_at = CASE WHEN ? IS NOT NULL THEN ? ELSE last_location_at END,
                online_started_at = ?,
                total_online_seconds = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (
                1 if is_online else 0,
                int(bool(auto_accept)) if auto_accept is not None else int(cap["auto_accept"]),
                lat,
                lng,
                lat,
                now_iso,
                online_started,
                total_online_secs,
                now_iso,
                cap_id,
            ),
        )
        updated = format_captain(conn, conn.execute("SELECT * FROM captains WHERE id = ?", (cap_id,)).fetchone())

    BROKER.publish("captain.status", {"captain_id": cap_id, "is_online": updated["is_online"], "current_lat": updated["current_lat"], "current_lng": updated["current_lng"]}, roles=["admin"])
    return ok(updated, "تم تحديث حالة الاتصال بنجاح")


def handle_captain_destination_mode(conn: sqlite3.Connection, headers: Any, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    user = require_auth(conn, headers, "captain")
    cap = require_captain(conn, user, require_approved=False)
    enabled = bool(body.get("enabled", False))
    lat = body.get("lat")
    lng = body.get("lng")
    label = str(body.get("label") or "").strip()[:120] or None

    if enabled:
        lat, lng = validate_lat_lng(lat, lng, "الوجهة المفضلة")
    else:
        lat, lng, label = None, None, None

    with write_tx(conn):
        conn.execute(
            """
            UPDATE captains SET destination_mode_enabled = ?, destination_lat = ?, destination_lng = ?, destination_label = ?, updated_at = ?
            WHERE id = ?
            """,
            (1 if enabled else 0, lat, lng, label, utc_now_iso(), cap["id"]),
        )
        updated = format_captain(conn, conn.execute("SELECT * FROM captains WHERE id = ?", (cap["id"],)).fetchone())
    return ok(updated, "تم تحديث فلتر الوجهة بنجاح")


def handle_captain_location_update(conn: sqlite3.Connection, headers: Any, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    user = require_auth(conn, headers, "captain")
    cap = require_captain(conn, user, require_approved=False)
    cap_id = int(cap["id"])
    lat, lng = validate_lat_lng(body.get("lat"), body.get("lng"), "الموقع")
    heading = parse_positive_float(body.get("heading", 0.0), "الاتجاه", 0.0, 360.0)
    if cap["current_lat"] is not None and cap["last_location_at"]:
        last_dt = parse_iso(cap["last_location_at"])
        if last_dt:
            elapsed = (utc_now() - last_dt).total_seconds()
            jump = haversine_km(float(cap["current_lat"]), float(cap["current_lng"]), lat, lng)
            if 0 <= elapsed < 60 and jump > 5.0:
                raise ApiError(422, "قفزة موقع غير واقعية، يرجى التحقق من GPS")
    now = utc_now_iso()

    with write_tx(conn):
        conn.execute(
            "UPDATE captains SET current_lat = ?, current_lng = ?, heading = ?, last_location_at = ?, updated_at = ? WHERE id = ?",
            (lat, lng, heading, now, now, cap_id),
        )
        placeholders = ",".join("?" for _ in CAPTAIN_BUSY_STATUSES)
        active = conn.execute(
            f"SELECT id, customer_id FROM trips WHERE captain_id = ? AND status IN ({placeholders}) ORDER BY id DESC LIMIT 1",
            (cap_id, *CAPTAIN_BUSY_STATUSES),
        ).fetchone()

    target_users = [int(active["customer_id"])] if active else []
    BROKER.publish(
        "captain.location",
        {
            "captain_id": cap_id,
            "trip_id": int(active["id"]) if active else None,
            "lat": lat,
            "lng": lng,
            "heading": heading,
            "timestamp": now,
        },
        user_ids=target_users,
        roles=["admin"],
    )
    return ok({"lat": lat, "lng": lng, "heading": heading, "timestamp": now})


def handle_captain_pending_trips(conn: sqlite3.Connection, headers: Any) -> tuple[int, dict[str, Any]]:
    user = require_auth(conn, headers, "captain")
    cap = require_captain(conn, user, require_approved=True)
    if not cap["is_online"]:
        raise ApiError(400, "يجب تفعيل وضع الاتصال لاستقبال الطلبات")
    return ok(_get_pending_for_captain(conn, cap))


def handle_captain_accept_trip(conn: sqlite3.Connection, headers: Any, trip_id: int) -> tuple[int, dict[str, Any]]:
    user = require_auth(conn, headers, "captain")
    cap = require_captain(conn, user, require_approved=True)
    cap_id = int(cap["id"])
    if not cap["is_online"]:
        raise ApiError(400, "يجب أن تكون متصلاً لقبول الرحلة")

    veh = conn.execute(
        "SELECT vehicle_category_id FROM captain_vehicles WHERE captain_id = ? AND is_active = 1 LIMIT 1",
        (cap_id,),
    ).fetchone()
    if not veh:
        raise ApiError(400, "لا توجد مركبة مفعلة في حساب الكابتن")

    with write_tx(conn):
        if cap_id in get_busy_captain_ids(conn):
            raise ApiError(409, "لديك رحلة نشطة بالفعل، لا يمكنك قبول رحلة أخرى")
        trip_pre = conn.execute("SELECT * FROM trips WHERE id = ?", (trip_id,)).fetchone()
        if not trip_pre or trip_pre["status"] != "pending":
            raise ApiError(409, "الرحلة لم تعد متاحة أو تم قبولها من كابتن آخر")
        if cap_id in parse_rejected_ids(trip_pre["rejected_captain_ids"]):
            raise ApiError(403, "لقد رفضت هذه الرحلة مسبقاً")
        loc_dt = parse_iso(cap["last_location_at"])
        if not loc_dt or loc_dt < utc_now() - timedelta(minutes=5) or cap["current_lat"] is None:
            raise ApiError(422, "موقع GPS غير محدث، يرجى تحديث الموقع قبل قبول الرحلة", code="GPS_STALE")
        if haversine_km(float(cap["current_lat"]), float(cap["current_lng"]),
                        float(trip_pre["pickup_lat"]), float(trip_pre["pickup_lng"])) > 15.0:
            raise ApiError(422, "الرحلة خارج نطاق التوزيع الحالي")
        cat_row = conn.execute("SELECT code FROM vehicle_categories WHERE id = ?", (trip_pre["vehicle_category_id"],)).fetchone()
        if cat_row and cat_row["code"] == "women" and cap.get("gender") != "female":
            raise ApiError(403, "هذه الفئة مخصصة للكابتنات السيدات")

        now = utc_now_iso()
        cur = conn.execute(
            """
            UPDATE trips
            SET captain_id = ?, status = 'accepted', accepted_at = ?, updated_at = ?
            WHERE id = ? AND status = 'pending' AND captain_id IS NULL AND vehicle_category_id = ?
            """,
            (cap_id, now, now, trip_id, veh["vehicle_category_id"]),
        )
        if cur.rowcount == 0:
            raise ApiError(409, "الرحلة لم تعد متاحة أو تم قبولها من كابتن آخر")

        trip_row = conn.execute("SELECT * FROM trips WHERE id = ?", (trip_id,)).fetchone()
        trip_payload = format_trip(conn, trip_row)
        create_notification(
            conn,
            int(trip_row["customer_id"]),
            "تم قبول رحلتك",
            "Captain Accepted Your Ride",
            f"الكابتن {user['name']} في طريقه إليك الآن.",
            f"Captain {user['name']} is on the way.",
            "trip.accepted",
            {"trip_id": trip_id},
            emit_sse=False,
        )

    BROKER.publish(
        "trip.updated",
        trip_payload,
        user_ids=[int(trip_row["customer_id"]), int(user["id"])],
        captain_ids=[cap_id],
        roles=["admin"],
    )
    return ok(trip_payload, "تم قبول الرحلة بنجاح")


def handle_captain_reject_trip(conn: sqlite3.Connection, headers: Any, trip_id: int) -> tuple[int, dict[str, Any]]:
    user = require_auth(conn, headers, "captain")
    cap = require_captain(conn, user, require_approved=True)
    cap_id = int(cap["id"])

    with write_tx(conn):
        trip = conn.execute("SELECT id, status, rejected_captain_ids FROM trips WHERE id = ?", (trip_id,)).fetchone()
        if not trip or trip["status"] != "pending":
            raise ApiError(404, "الرحلة غير متاحة للرفض")
        rejected = parse_rejected_ids(trip["rejected_captain_ids"])
        if cap_id not in rejected:
            rejected.append(cap_id)
            conn.execute(
                "UPDATE trips SET rejected_captain_ids = ?, updated_at = ? WHERE id = ?",
                (json.dumps(rejected), utc_now_iso(), trip_id),
            )
    return ok({"trip_id": trip_id}, "تم رفض الطلب")


def handle_captain_update_status(conn: sqlite3.Connection, headers: Any, trip_id: int, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    user = require_auth(conn, headers, "captain")
    cap = require_captain(conn, user, require_approved=True)
    cap_id = int(cap["id"])
    next_status = str(body.get("status", "")).strip()

    if next_status not in ("arriving", "arrived", "waiting", "in_progress", "completed", "payment_confirmed", "cancelled"):
        raise ApiError(422, "الحالة المطلوبة غير صالحة")

    lat = body.get("lat") if body.get("lat") is not None else body.get("current_lat")
    lng = body.get("lng") if body.get("lng") is not None else body.get("current_lng")
    if lat is not None or lng is not None:
        lat, lng = validate_lat_lng(lat, lng, "الموقع")

    passenger_rating = body.get("passenger_rating")
    if passenger_rating is not None:
        passenger_rating = parse_positive_float(passenger_rating, "تقييم الراكب", 1.0, 5.0)

    wallet_events: list[tuple[int, float]] = []

    with write_tx(conn):
        trip = conn.execute("SELECT * FROM trips WHERE id = ? AND captain_id = ?", (trip_id, cap_id)).fetchone()
        if not trip:
            raise ApiError(404, "الرحلة غير موجودة أو غير مسندة لك")

        cur_status = trip["status"]
        if next_status in ("arrived", "in_progress"):
            eff_lat = lat if lat is not None else cap["current_lat"]
            eff_lng = lng if lng is not None else cap["current_lng"]
            if eff_lat is not None and eff_lng is not None and haversine_km(
                float(eff_lat), float(eff_lng), float(trip["pickup_lat"]), float(trip["pickup_lng"])
            ) > 1.5:
                raise ApiError(422, "يجب أن تكون قرب نقطة الانطلاق لتأكيد الوصول أو بدء الرحلة")
        if next_status not in ALLOWED_TRIP_TRANSITIONS.get(cur_status, set()):
            raise ApiError(422, f"انتقال غير مسموح من {cur_status} إلى {next_status}")

        now_dt = utc_now()
        now_iso = now_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
        sets = ["status = ?", "updated_at = ?"]
        params: list[Any] = [next_status, now_iso]

        if next_status == "arriving":
            sets.append("arriving_at = ?")
            params.append(now_iso)
        elif next_status == "arrived":
            sets.append("arrived_at = ?")
            params.append(now_iso)
        elif next_status == "waiting":
            sets.append("waiting_started_at = ?")
            params.append(now_iso)
        elif next_status == "in_progress":
            sets.append("started_at = ?")
            params.append(now_iso)
            wait_start_raw = trip["waiting_started_at"] or trip["arrived_at"]
            if wait_start_raw:
                ws = parse_iso(wait_start_raw)
                if ws:
                    wait_mins = max(0, int((now_dt - ws).total_seconds() // 60))
                    sets.append("waiting_minutes = ?")
                    params.append(wait_mins)
        elif next_status == "completed":
            cat = conn.execute("SELECT * FROM vehicle_categories WHERE id = ?", (trip["vehicle_category_id"],)).fetchone()
            actual_mins = int(trip["estimated_duration_mins"])
            if trip["started_at"]:
                st = parse_iso(trip["started_at"])
                if st:
                    elapsed = int((now_dt - st).total_seconds() // 60)
                    actual_mins = max(elapsed, int(trip["estimated_duration_mins"])) if elapsed < 1 else min(
                        elapsed, int(trip["estimated_duration_mins"]) * 2 + 30
                    )

            wait_mins = int(trip["waiting_minutes"] or 0)
            has_snapshot = trip["base_fare_rate"] is not None
            snapshot_cat = {
                "base_fare": float(trip["base_fare_rate"]) if has_snapshot else float(trip["base_fare"]),
                "per_km_rate": float(trip["per_km_rate"]) if trip["per_km_rate"] is not None else float(cat["per_km_rate"]),
                "per_minute_rate": float(trip["per_minute_rate"]) if trip["per_minute_rate"] is not None else float(cat["per_minute_rate"]),
                "minimum_fare": float(trip["minimum_fare"]) if trip["minimum_fare"] is not None else float(cat["minimum_fare"]),
                "free_waiting_minutes": int(trip["free_waiting_minutes"]) if trip["free_waiting_minutes"] is not None else (cat["free_waiting_minutes"] if cat else None),
                "waiting_fee_per_min": float(trip["waiting_fee_per_min"]) if trip["waiting_fee_per_min"] is not None else (cat["waiting_fee_per_min"] if cat else None),
                "commission_rate": float(trip["commission_rate"]) if has_snapshot else (cat["commission_rate"] if cat else None),
            }
            fare = calculate_taxi_fare(
                conn,
                snapshot_cat,
                float(trip["estimated_distance_km"]),
                actual_mins,
                float(trip["pickup_lat"]),
                float(trip["pickup_lng"]),
                waiting_minutes=wait_mins,
                surge_override=float(trip["surge_multiplier"] or 1.0),
            )
            applied_discount = min(fare["calculated_fare"], float(trip["discount_amount"] or 0.0))
            final_fare = max(0.0, round(fare["calculated_fare"] - applied_discount, 2))
            comm_override = float(trip["commission_rate"]) if has_snapshot else None
            split = calculate_commission_split(conn, final_fare, cat, rate_override=comm_override)

            sets.extend([
                "completed_at = ?",
                "actual_distance_km = ?",
                "actual_duration_mins = ?",
                "waiting_fee = ?",
                "final_fare = ?",
                "commission_rate = ?",
                "commission_amount = ?",
                "captain_net_amount = ?",
            ])
            params.extend([
                now_iso,
                float(trip["estimated_distance_km"]),
                actual_mins,
                fare["waiting_fee"],
                final_fare,
                split["commission_rate"],
                split["commission_amount"],
                split["captain_net_amount"],
            ])
        elif next_status == "payment_confirmed":
            final_fare = float(trip["final_fare"] if trip["final_fare"] is not None else trip["estimated_fare"])
            comm_amt = float(trip["commission_amount"] or 0.0)
            cap_net = float(trip["captain_net_amount"] or (final_fare - comm_amt))
            cust_id = int(trip["customer_id"])
            cap_uid = int(user["id"])

            hold = float(trip["wallet_hold_amount"] or 0.0)
            if trip["payment_method"] == "wallet":
                # Estimate was held at booking; settle only the difference.
                diff = round(final_fare - hold, 2)
                settled = True
                if diff > 0:
                    tx_cust = wallet_debit(
                        conn, cust_id, diff, "trip_payment",
                        f"فرق أجرة الرحلة {trip['trip_number']}",
                        f"Trip fare difference {trip['trip_number']}", str(trip_id),
                    )
                    if not tx_cust:
                        settled = False
                    else:
                        wallet_events.append((cust_id, float(tx_cust["balance_after"])))
                elif diff < 0:
                    tx_ref = wallet_credit(
                        conn, cust_id, -diff, "refund",
                        f"استرداد فرق حجز أجرة الرحلة {trip['trip_number']}",
                        f"Trip hold refund {trip['trip_number']}", str(trip_id),
                    )
                    wallet_events.append((cust_id, float(tx_ref["balance_after"])))
                if not settled:
                    if not body.get("fallback_cash"):
                        raise ApiError(400, "رصيد محفظة الزبون غير كافٍ لإتمام التحصيل")
                    # Refund the hold and collect the full fare in cash instead.
                    if hold > 0:
                        wallet_credit(conn, cust_id, hold, "refund",
                                      f"استرداد حجز أجرة الرحلة {trip['trip_number']}",
                                      f"Trip hold refund {trip['trip_number']}", str(trip_id))
                    sets.append("payment_method = 'cash'")
                    if comm_amt > 0:
                        tx_cap = wallet_debit(
                            conn, cap_uid, comm_amt, "commission_deduction",
                            f"عمولة المنصة ({trip['commission_rate']}%) للرحلة النقدية {trip['trip_number']}",
                            f"Platform commission ({trip['commission_rate']}%) for cash trip {trip['trip_number']}",
                            str(trip_id), allow_negative=True,
                        )
                        wallet_events.append((cap_uid, float(tx_cap["balance_after"])))
                elif cap_net > 0:
                    tx_cap = wallet_credit(
                        conn, cap_uid, cap_net, "captain_earning",
                        f"صافي أرباح الرحلة {trip['trip_number']}",
                        f"Net earning for trip {trip['trip_number']}", str(trip_id),
                    )
                    wallet_events.append((cap_uid, float(tx_cap["balance_after"])))
            elif comm_amt > 0:
                tx_cap = wallet_debit(
                    conn, cap_uid, comm_amt, "commission_deduction",
                    f"عمولة المنصة ({trip['commission_rate']}%) للرحلة {trip['trip_number']}",
                    f"Platform commission ({trip['commission_rate']}%) for cash trip {trip['trip_number']}",
                    str(trip_id), allow_negative=True,
                )
                wallet_events.append((cap_uid, float(tx_cap["balance_after"])))
            sets.append("wallet_hold_amount = 0")
            sets.extend(["payment_confirmed_at = ?", "payment_status = 'paid'"])
            params.append(now_iso)
            conn.execute(
                "UPDATE captains SET total_trips_completed = total_trips_completed + 1, updated_at = ? WHERE id = ?",
                (now_iso, cap_id),
            )
        elif next_status == "cancelled":
            if cur_status not in CANCELLABLE_TRIP_STATUSES:
                raise ApiError(400, "لا يمكن إلغاء الرحلة في هذه المرحلة")
            reason = str(body.get("cancellation_reason") or "").strip()
            if not reason:
                raise ApiError(422, "سبب الإلغاء مطلوب")
            if cur_status in ("accepted", "arriving"):
                # Requeue for another captain instead of killing the trip.
                from ..dispatch import parse_rejected_ids as _rej
                rejected = _rej(trip["rejected_captain_ids"])
                if cap_id not in rejected:
                    rejected.append(cap_id)
                sets = ["status = 'pending'", "updated_at = ?", "captain_id = NULL",
                        "accepted_at = NULL", "arriving_at = NULL", "rejected_captain_ids = ?"]
                params = [now_iso, json.dumps(rejected)]
                create_notification(
                    conn, int(trip["customer_id"]), "جاري البحث عن كابتن آخر",
                    "Finding another captain", "اعتذر الكابتن، ونبحث لك عن كابتن بديل الآن.",
                    "Your captain cancelled; finding a replacement.", "trip.requeued",
                    {"trip_id": trip_id}, emit_sse=False,
                )
            else:
                sets.extend(["cancelled_at = ?", "cancelled_by = 'captain'", "cancellation_reason = ?"])
                params.extend([now_iso, reason[:255]])
                if trip["wallet_hold_amount"] and float(trip["wallet_hold_amount"]) > 0:
                    wallet_credit(conn, int(trip["customer_id"]), float(trip["wallet_hold_amount"]), "refund",
                                  f"استرداد حجز أجرة الرحلة {trip['trip_number']}",
                                  f"Trip hold refund {trip['trip_number']}", str(trip_id))
                    sets.append("wallet_hold_amount = 0")
                if trip["coupon_code"]:
                    conn.execute("UPDATE coupons SET uses_count = MAX(0, uses_count - 1) WHERE UPPER(code) = UPPER(?)",
                                 (trip["coupon_code"],))

        params.append(trip_id)
        conn.execute(f"UPDATE trips SET {', '.join(sets)} WHERE id = ?", params)

        if passenger_rating is not None and next_status in ("completed", "payment_confirmed"):
            conn.execute(
                """
                INSERT OR IGNORE INTO reviews (user_id, reviewable_type, reviewable_id, rating, comment, created_at)
                VALUES (?, 'customer_trip', ?, ?, NULL, ?)
                """,
                (user["id"], trip_id, passenger_rating, now_iso),
            )
            avg_c = conn.execute(
                """SELECT AVG(r.rating) AS avg_r FROM reviews r
                   JOIN trips t ON t.id = r.reviewable_id AND r.reviewable_type = 'customer_trip'
                   WHERE t.customer_id = ?""",
                (trip["customer_id"],),
            ).fetchone()
            if avg_c and avg_c["avg_r"] is not None:
                conn.execute("UPDATE users SET rating = ?, updated_at = ? WHERE id = ?", (round(float(avg_c["avg_r"]), 2), now_iso, trip["customer_id"]))

        if lat is not None and lng is not None:
            conn.execute(
                "UPDATE captains SET current_lat = ?, current_lng = ?, last_location_at = ?, updated_at = ? WHERE id = ?",
                (lat, lng, now_iso, now_iso, cap_id),
            )

        updated_trip = format_trip(conn, conn.execute("SELECT * FROM trips WHERE id = ?", (trip_id,)).fetchone())

    ev_name = "trip.cancelled" if next_status == "cancelled" else "trip.updated"
    BROKER.publish(ev_name, updated_trip, user_ids=[int(trip["customer_id"]), int(user["id"])], roles=["admin"])
    for w_uid, bal in wallet_events:
        BROKER.publish("wallet.updated", {"user_id": w_uid, "balance": bal}, user_ids=[w_uid])

    return ok(updated_trip, "تم تحديث حالة الرحلة بنجاح")


def handle_captain_trip_history(conn: sqlite3.Connection, headers: Any) -> tuple[int, dict[str, Any]]:
    user = require_auth(conn, headers, "captain")
    cap = require_captain(conn, user, require_approved=False)
    rows = conn.execute(
        """
        SELECT * FROM trips WHERE captain_id = ? AND status IN ('completed', 'payment_confirmed', 'cancelled')
        ORDER BY id DESC LIMIT 50
        """,
        (cap["id"],),
    ).fetchall()
    return ok([format_trip(conn, r) for r in rows])


def handle_captain_wallet(conn: sqlite3.Connection, headers: Any) -> tuple[int, dict[str, Any]]:
    user = require_auth(conn, headers, "captain")
    cap = require_captain(conn, user, require_approved=False)
    wallet = ensure_wallet(conn, int(user["id"]))

    txns = [dict(r) for r in conn.execute("SELECT * FROM wallet_transactions WHERE wallet_id = ? ORDER BY id DESC LIMIT 50", (wallet["id"],)).fetchall()]
    payouts = [dict(r) for r in conn.execute("SELECT * FROM payout_requests WHERE captain_id = ? ORDER BY id DESC LIMIT 20", (cap["id"],)).fetchall()]

    since_7d = (utc_now() - timedelta(days=7)).strftime("%Y-%m-%d")
    weekly_rows = conn.execute(
        """
        SELECT substr(payment_confirmed_at, 1, 10) AS day,
               COUNT(*) AS trips_count,
               COALESCE(SUM(final_fare), 0) AS gross_iqd,
               COALESCE(SUM(commission_amount), 0) AS commission_iqd,
               COALESCE(SUM(captain_net_amount), 0) AS net_iqd
        FROM trips
        WHERE captain_id = ? AND status = 'payment_confirmed' AND substr(payment_confirmed_at, 1, 10) >= ?
        GROUP BY day ORDER BY day DESC
        """,
        (cap["id"], since_7d),
    ).fetchall()

    return ok({
        "balance": float(wallet["balance"]),
        "currency": wallet["currency"],
        "points": int(wallet["points"]),
        "commission_rate": _captain_commission_rate(conn, int(cap["id"])),
        "min_payout_iqd": float(get_setting(conn, "min_payout_iqd", "10000")),
        "weekly_breakdown": [dict(w) for w in weekly_rows],
        "transactions": txns,
        "payouts": payouts,
    })


def handle_captain_request_payout(conn: sqlite3.Connection, headers: Any, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    user = require_auth(conn, headers, "captain")
    cap = require_captain(conn, user, require_approved=True)
    gateway = str(body.get("gateway", "")).strip()
    account = str(body.get("account_number", "")).strip()
    if gateway not in ALLOWED_PAYOUT_GATEWAYS:
        raise ApiError(422, "وسيلة السحب غير صالحة (zain_cash, qi_card, bank_transfer)")
    # Zain Cash accounts are Iraqi mobiles specifically, even though
    # platform phone numbers are accepted worldwide in E.164.
    zain_account = normalize_phone(account, "+964")
    if gateway == "zain_cash" and not (zain_account and zain_account.startswith("+9647")):
        raise ApiError(422, "رقم محفظة زين كاش يجب أن يكون رقم هاتف عراقياً صحيحاً")
    if gateway == "qi_card" and not (account.replace(" ", "").isdigit() and 10 <= len(account.replace(" ", "")) <= 19):
        raise ApiError(422, "رقم بطاقة كي كارد غير صحيح")
    if gateway == "bank_transfer" and len(account) < 10:
        raise ApiError(422, "رقم الحساب البنكي أو IBAN غير صحيح")

    min_payout = float(get_setting(conn, "min_payout_iqd", "10000"))
    amount = parse_positive_float(body.get("amount"), "مبلغ السحب", min_payout, 50_000_000.0)
    now = utc_now_iso()
    try:
        idem = extract_idempotency_key(body, headers)
    except ValueError as exc:
        raise ApiError(422, "مفتاح Idempotency غير صالح") from exc
    try:
        replay = idempotency_claim(conn, int(user["id"]), "captain_payout", idem)
    except ValueError as exc:
        raise ApiError(409, "طلب سحب مكرر قيد المعالجة") from exc
    if replay is not None:
        return ok(replay, "تم إرسال طلب سحب الأرباح للإدارة بنجاح", status=201)

    try:
        return _payout_tx(conn, user, cap, gateway, account, amount, now, idem)
    except Exception:
        idempotency_release(conn, int(user["id"]), "captain_payout", idem)
        raise


def _payout_tx(conn, user, cap, gateway, account, amount, now, idem):
    with write_tx(conn):
        tx = wallet_debit(
            conn,
            int(user["id"]),
            amount,
            "captain_withdrawal",
            f"طلب سحب أرباح عبر {gateway}",
            f"Captain payout request via {gateway}",
        )
        if not tx:
            raise ApiError(400, "رصيد المحفظة غير كافٍ لطلب السحب")

        cur = conn.execute(
            """
            INSERT INTO payout_requests (captain_id, user_id, gateway, account_number, amount, status, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, 'pending', ?, ?)
            """,
            (cap["id"], user["id"], gateway, account[:64], amount, now, now),
        )
        payout_row = dict(conn.execute("SELECT * FROM payout_requests WHERE id = ?", (cur.lastrowid,)).fetchone())
        log_audit(conn, int(user["id"]), "payout.requested", "payout_request", payout_row["id"], {"amount": amount, "gateway": gateway})

    BROKER.publish("payout.updated", payout_row, user_ids=[int(user["id"])], roles=["admin"])
    BROKER.publish("wallet.updated", {"user_id": int(user["id"]), "balance": float(tx["balance_after"])}, user_ids=[int(user["id"])])
    idempotency_complete(conn, int(user["id"]), "captain_payout", idem, payout_row)
    return ok(payout_row, "تم إرسال طلب سحب الأرباح للإدارة بنجاح", status=201)


def handle_captain_complaints(conn: sqlite3.Connection, headers: Any, method: str, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    user = require_auth(conn, headers, "captain")
    cap = require_captain(conn, user, require_approved=False)
    if method == "GET":
        rows = conn.execute("SELECT * FROM complaints WHERE user_id = ? ORDER BY id DESC LIMIT 50", (user["id"],)).fetchall()
        return ok([dict(r) for r in rows])

    subject = str(body.get("subject", "")).strip()
    description = str(body.get("description", "")).strip()
    from ..http_utils import parse_int as _parse_int
    trip_id = _parse_int(body["trip_id"], "الرحلة", 1) if body.get("trip_id") is not None else None
    if not subject or not description:
        raise ApiError(422, "عنوان الشكوى والتفاصيل مطلوبان")
    if trip_id is not None:
        t = conn.execute("SELECT id FROM trips WHERE id = ? AND captain_id = ?", (trip_id, cap["id"])).fetchone()
        if not t:
            raise ApiError(404, "الرحلة غير موجودة")

    now = utc_now_iso()
    with write_tx(conn):
        cur = conn.execute(
            """
            INSERT INTO complaints (user_id, trip_id, role, subject, description, status, created_at, updated_at)
            VALUES (?, ?, 'captain', ?, ?, 'open', ?, ?)
            """,
            (user["id"], trip_id, subject[:150], description[:1000], now, now),
        )
        row = dict(conn.execute("SELECT * FROM complaints WHERE id = ?", (cur.lastrowid,)).fetchone())
    BROKER.publish("complaint.created", row, roles=["admin"])
    return ok(row, "تم إرسال الشكوى للإدارة بنجاح", status=201)
