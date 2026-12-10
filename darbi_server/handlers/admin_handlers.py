"""Admin Dashboard REST API handlers (Overview, Trips, Dispatch, Captains/KYC, Customers/Wallets, Complaints, Categories, Zones, Settings, Coupons, Payouts, Finance Reports, Audit Logs)."""

from __future__ import annotations

import sqlite3
from typing import Any

from ..config import ACTIVE_TRIP_STATUSES, normalize_country_code, normalize_currency_code, normalize_locale
from ..db import get_setting, log_audit, resolved_currency, resolved_currency_symbol, resolved_default_country_code, resolved_locale, write_tx
from ..dispatch import get_busy_captain_ids
from ..events import BROKER
from ..http_utils import ApiError, ok, parse_int, parse_positive_float, require_auth
from ..pricing import ensure_wallet, wallet_credit, wallet_debit
from ..security import utc_now_iso
from ..serializers import create_notification, format_captain, format_trip, format_user_summary


def handle_admin_overview(conn: sqlite3.Connection, headers: Any) -> tuple[int, dict[str, Any]]:
    require_auth(conn, headers, "admin", "dispatcher")
    total_customers = conn.execute("SELECT COUNT(*) AS c FROM users WHERE role = 'customer' AND deleted_at IS NULL").fetchone()["c"]
    total_captains = conn.execute("SELECT COUNT(*) AS c FROM captains").fetchone()["c"]
    online_captains_cnt = conn.execute("SELECT COUNT(*) AS c FROM captains WHERE is_online = 1").fetchone()["c"]
    pending_kyc = conn.execute("SELECT COUNT(*) AS c FROM captains WHERE verification_status = 'pending'").fetchone()["c"]
    pending_payouts = conn.execute("SELECT COUNT(*) AS c FROM payout_requests WHERE status = 'pending'").fetchone()["c"]
    open_complaints = conn.execute("SELECT COUNT(*) AS c FROM complaints WHERE status IN ('open', 'in_review')").fetchone()["c"]

    total_trips = conn.execute("SELECT COUNT(*) AS c FROM trips").fetchone()["c"]
    placeholders = ",".join("?" for _ in ACTIVE_TRIP_STATUSES)
    active_trips_cnt = conn.execute(f"SELECT COUNT(*) AS c FROM trips WHERE status IN ({placeholders})", ACTIVE_TRIP_STATUSES).fetchone()["c"]
    completed_cnt = conn.execute("SELECT COUNT(*) AS c FROM trips WHERE status IN ('completed', 'payment_confirmed')").fetchone()["c"]
    cancelled_cnt = conn.execute("SELECT COUNT(*) AS c FROM trips WHERE status = 'cancelled'").fetchone()["c"]

    rev = conn.execute(
        """
        SELECT COALESCE(SUM(final_fare), 0) AS gross,
               COALESCE(SUM(commission_amount), 0) AS commission,
               COALESCE(SUM(captain_net_amount), 0) AS net
        FROM trips WHERE status IN ('completed', 'payment_confirmed')
        """
    ).fetchone()

    online_caps = conn.execute(
        "SELECT * FROM captains WHERE is_online = 1 OR id IN (SELECT captain_id FROM trips WHERE captain_id IS NOT NULL AND status IN ('accepted', 'arriving', 'arrived', 'waiting', 'in_progress'))"
    ).fetchall()
    active_trips_rows = conn.execute(
        f"SELECT * FROM trips WHERE status IN ({placeholders}) ORDER BY id DESC LIMIT 30",
        ACTIVE_TRIP_STATUSES,
    ).fetchall()

    return ok({
        "total_customers": int(total_customers),
        "total_captains": int(total_captains),
        "active_captains_online": int(online_captains_cnt),
        "pending_kyc_count": int(pending_kyc),
        "pending_payouts_count": int(pending_payouts),
        "open_complaints_count": int(open_complaints),
        "total_trips": int(total_trips),
        "active_trips": int(active_trips_cnt),
        "completed_trips": int(completed_cnt),
        "cancelled_trips": int(cancelled_cnt),
        "total_revenue_iqd": round(float(rev["gross"]), 2),
        "total_commission_iqd": round(float(rev["commission"]), 2),
        "total_captain_net_iqd": round(float(rev["net"]), 2),
        "commission_rate": float(get_setting(conn, "captain_commission_rate", "15")),
        "online_captains": [format_captain(conn, c, include_docs=False, include_sensitive=False) for c in online_caps],
        "active_trips_list": [format_trip(conn, t) for t in active_trips_rows],
    })


def handle_admin_trips(conn: sqlite3.Connection, headers: Any, query: dict[str, list[str]]) -> tuple[int, dict[str, Any]]:
    require_auth(conn, headers, "admin", "dispatcher")
    status_filter = (query.get("status") or [""])[0].strip()
    search = (query.get("q") or [""])[0].strip()

    sql = "SELECT * FROM trips WHERE 1=1"
    params: list[Any] = []
    if status_filter and status_filter != "all":
        sql += " AND status = ?"
        params.append(status_filter)
    if search:
        sql += " AND (trip_number LIKE ? OR pickup_address LIKE ? OR dropoff_address LIKE ?)"
        pat = f"%{search}%"
        params.extend([pat, pat, pat])
    sql += " ORDER BY id DESC LIMIT 100"
    rows = conn.execute(sql, params).fetchall()
    return ok([format_trip(conn, r) for r in rows])


def handle_admin_assign_trip(conn: sqlite3.Connection, headers: Any, trip_id: int, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    admin = require_auth(conn, headers, "admin", "dispatcher")
    cap_id = parse_int(body.get("captain_id"), "معرف الكابتن", 1)

    with write_tx(conn):
        cap = conn.execute("SELECT * FROM captains WHERE id = ? AND is_active = 1 AND verification_status = 'approved'", (cap_id,)).fetchone()
        if not cap:
            raise ApiError(404, "الكابتن غير موجود أو غير معتمد")
        if not cap["is_online"]:
            raise ApiError(409, "الكابتن غير متصل بالشبكة حالياً")
        if cap_id in get_busy_captain_ids(conn):
            raise ApiError(409, "الكابتن مشغول برحلة أخرى حالياً")
        trip_pre = conn.execute("SELECT * FROM trips WHERE id = ? AND status = 'pending' AND captain_id IS NULL", (trip_id,)).fetchone()
        if not trip_pre:
            raise ApiError(409, "الرحلة غير متاحة للإسناد اليدوي")
        veh = conn.execute(
            "SELECT cv.vehicle_category_id, vc.code FROM captain_vehicles cv JOIN vehicle_categories vc ON vc.id = cv.vehicle_category_id "
            "WHERE cv.captain_id = ? AND cv.is_active = 1 LIMIT 1", (cap_id,),
        ).fetchone()
        if not veh or int(veh["vehicle_category_id"]) != int(trip_pre["vehicle_category_id"]):
            raise ApiError(422, "فئة مركبة الكابتن لا تطابق فئة الرحلة")
        if veh["code"] == "women" and cap["gender"] != "female":
            raise ApiError(422, "هذه الفئة مخصصة للكابتنات السيدات")
        from ..dispatch import parse_rejected_ids
        if cap_id in parse_rejected_ids(trip_pre["rejected_captain_ids"]):
            raise ApiError(409, "الكابتن رفض هذه الرحلة مسبقاً")

        now = utc_now_iso()
        cur = conn.execute(
            "UPDATE trips SET captain_id = ?, status = 'accepted', accepted_at = ?, updated_at = ? WHERE id = ? AND status = 'pending' AND captain_id IS NULL",
            (cap_id, now, now, trip_id),
        )
        if cur.rowcount == 0:
            raise ApiError(409, "الرحلة غير متاحة للإسناد اليدوي")

        trip_row = conn.execute("SELECT * FROM trips WHERE id = ?", (trip_id,)).fetchone()
        trip_payload = format_trip(conn, trip_row)
        log_audit(conn, int(admin["id"]), "trip.manual_assign", "trip", trip_id, {"captain_id": cap_id})
        create_notification(
            conn, int(cap["user_id"]), "تم إسناد رحلة لك", "Trip Assigned",
            f"أسندت الإدارة لك الرحلة {trip_row['trip_number']}", f"Admin assigned trip {trip_row['trip_number']} to you.",
            "trip.assigned", {"trip_id": trip_id}, emit_sse=False,
        )

    BROKER.publish("trip.updated", trip_payload, user_ids=[int(trip_row["customer_id"]), int(cap["user_id"])], roles=["admin"])
    return ok(trip_payload, "تم إسناد الرحلة للكابتن بنجاح")


def handle_admin_cancel_trip(conn: sqlite3.Connection, headers: Any, trip_id: int, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    admin = require_auth(conn, headers, "admin", "dispatcher")
    reason = str(body.get("reason") or "ألغيت بواسطة الإدارة").strip()[:255]

    with write_tx(conn):
        trip = conn.execute("SELECT * FROM trips WHERE id = ?", (trip_id,)).fetchone()
        if not trip:
            raise ApiError(404, "الرحلة غير موجودة")
        if trip["status"] not in ("pending", "accepted", "arriving", "arrived", "waiting"):
            raise ApiError(400, "لا يمكن إلغاء رحلة منطلقة أو منتهية من الإدارة، استخدم تسوية الدعم")
        if trip["wallet_hold_amount"] and float(trip["wallet_hold_amount"]) > 0:
            wallet_credit(conn, int(trip["customer_id"]), float(trip["wallet_hold_amount"]), "refund",
                          f"استرداد حجز أجرة الرحلة {trip['trip_number']}",
                          f"Trip hold refund {trip['trip_number']}", str(trip_id))
        if trip["coupon_code"]:
            conn.execute("UPDATE coupons SET uses_count = MAX(0, uses_count - 1) WHERE UPPER(code) = UPPER(?)",
                         (trip["coupon_code"],))
        now = utc_now_iso()
        conn.execute(
            "UPDATE trips SET status = 'cancelled', cancelled_by = 'admin', wallet_hold_amount = 0, cancellation_reason = ?, cancelled_at = ?, updated_at = ? WHERE id = ?",
            (reason, now, now, trip_id),
        )
        trip_payload = format_trip(conn, conn.execute("SELECT * FROM trips WHERE id = ?", (trip_id,)).fetchone())
        log_audit(conn, int(admin["id"]), "trip.admin_cancel", "trip", trip_id, {"reason": reason})

    cap_user_id = None
    if trip["captain_id"]:
        cr = conn.execute("SELECT user_id FROM captains WHERE id = ?", (trip["captain_id"],)).fetchone()
        cap_user_id = int(cr["user_id"]) if cr else None
    targets = [int(trip["customer_id"])] + ([cap_user_id] if cap_user_id else [])
    BROKER.publish("trip.cancelled", trip_payload, user_ids=targets, roles=["admin"])
    return ok(trip_payload, "تم إلغاء الرحلة من الإدارة بنجاح")


def handle_admin_captains(conn: sqlite3.Connection, headers: Any) -> tuple[int, dict[str, Any]]:
    admin = require_auth(conn, headers, "admin", "dispatcher")
    rows = conn.execute("SELECT * FROM captains ORDER BY id DESC LIMIT 200").fetchall()
    sensitive = admin["role"] == "admin"
    return ok([format_captain(conn, r, include_docs=sensitive, include_sensitive=sensitive) for r in rows])


def handle_admin_captain_status(conn: sqlite3.Connection, headers: Any, cap_id: int, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    admin = require_auth(conn, headers, "admin")
    new_status = str(body.get("status", "")).strip()
    if new_status not in ("active", "suspended", "inactive"):
        raise ApiError(422, "الحالة يجب أن تكون active أو suspended أو inactive")

    with write_tx(conn):
        cap = conn.execute("SELECT * FROM captains WHERE id = ?", (cap_id,)).fetchone()
        if not cap:
            raise ApiError(404, "الكابتن غير موجود")
        is_act = 1 if new_status == "active" else 0
        now = utc_now_iso()
        conn.execute("UPDATE users SET status = ?, updated_at = ? WHERE id = ?", (new_status, now, cap["user_id"]))
        conn.execute(
            "UPDATE captains SET is_active = ?, is_online = CASE WHEN ? = 0 THEN 0 ELSE is_online END, updated_at = ? WHERE id = ?",
            (is_act, is_act, now, cap_id),
        )
        updated = format_captain(conn, conn.execute("SELECT * FROM captains WHERE id = ?", (cap_id,)).fetchone())
        log_audit(conn, int(admin["id"]), "captain.status_updated", "captain", cap_id, {"status": new_status})

    BROKER.publish("captain.status", {"captain_id": cap_id, "status": new_status}, user_ids=[int(cap["user_id"])], roles=["admin"])
    return ok(updated, "تم تحديث حالة الكابتن بنجاح")


def handle_admin_kyc_list(conn: sqlite3.Connection, headers: Any) -> tuple[int, dict[str, Any]]:
    require_auth(conn, headers, "admin")
    rows = conn.execute(
        "SELECT * FROM captains ORDER BY CASE verification_status WHEN 'pending' THEN 0 WHEN 'rejected' THEN 1 ELSE 2 END, id DESC"
    ).fetchall()
    return ok([format_captain(conn, r) for r in rows])


def handle_admin_kyc_decision(conn: sqlite3.Connection, headers: Any, cap_id: int, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    admin = require_auth(conn, headers, "admin")
    decision = str(body.get("decision", "")).strip()
    reason = str(body.get("reason") or "").strip() or None
    if decision not in ("approved", "rejected"):
        raise ApiError(422, "القرار يجب أن يكون approved أو rejected")
    if decision == "rejected" and not reason:
        raise ApiError(422, "يرجى ذكر سبب الرفض")

    now = utc_now_iso()
    with write_tx(conn):
        cap = conn.execute("SELECT * FROM captains WHERE id = ?", (cap_id,)).fetchone()
        if not cap:
            raise ApiError(404, "ملف الكابتن غير موجود")

        if decision == "approved":
            doc_types = {r["doc_type"] for r in conn.execute(
                "SELECT doc_type FROM captain_documents WHERE captain_id = ?", (cap_id,)).fetchall()}
            required = {"national_id", "driver_license", "vehicle_registration", "profile_photo"}
            if not required.issubset(doc_types):
                raise ApiError(422, "لا يمكن اعتماد كابتن قبل اكتمال وثائق التوثيق الأربعة")
            if not cap["national_id_number"] or not cap["license_number"]:
                raise ApiError(422, "رقم الهوية ورقم الإجازة مطلوبان قبل الاعتماد")
        conn.execute(
            """
            UPDATE captains SET
                verification_status = ?,
                rejection_reason = ?,
                is_online = CASE WHEN ? = 'rejected' THEN 0 ELSE is_online END,
                updated_at = ?
            WHERE id = ?
            """,
            (decision, reason if decision == "rejected" else None, decision, now, cap_id),
        )
        conn.execute(
            "UPDATE captain_documents SET status = ?, rejection_reason = ?, reviewed_by = ?, reviewed_at = ?, updated_at = ? WHERE captain_id = ?",
            (decision, reason if decision == "rejected" else None, admin["id"], now, now, cap_id),
        )
        updated = format_captain(conn, conn.execute("SELECT * FROM captains WHERE id = ?", (cap_id,)).fetchone())
        log_audit(conn, int(admin["id"]), f"kyc.{decision}", "captain", cap_id, {"reason": reason})

        if decision == "approved":
            create_notification(
                conn, int(cap["user_id"]), "تمت الموافقة على حسابك!", "KYC Approved!",
                "تهانينا، تمت مراجعة وثائقك والموافقة على تفعيل حساب الكابتن.",
                "Congratulations! Your KYC documents were approved.",
                "kyc.approved", {"captain_id": cap_id}, emit_sse=False,
            )
        else:
            create_notification(
                conn, int(cap["user_id"]), "تم رفض وثائق التوثيق", "KYC Rejected",
                f"يرجى مراجعة الوثائق: {reason}",
                f"Please review your documents: {reason}",
                "kyc.rejected", {"captain_id": cap_id, "reason": reason}, emit_sse=False,
            )

    BROKER.publish("kyc.updated", {"action": decision, "captain": updated}, user_ids=[int(cap["user_id"])], roles=["admin"])
    return ok(updated, "تم تحديث قرار التوثيق (KYC) بنجاح")


def handle_admin_customers(conn: sqlite3.Connection, headers: Any) -> tuple[int, dict[str, Any]]:
    require_auth(conn, headers, "admin")
    rows = conn.execute("SELECT * FROM users WHERE role = 'customer' AND deleted_at IS NULL ORDER BY id DESC LIMIT 200").fetchall()
    result = []
    for r in rows:
        item = format_user_summary(conn, r)
        cnt = conn.execute("SELECT COUNT(*) AS c FROM trips WHERE customer_id = ?", (r["id"],)).fetchone()["c"]
        item["total_trips"] = int(cnt)
        result.append(item)
    return ok(result)


def handle_admin_customer_wallet(conn: sqlite3.Connection, headers: Any, customer_id: int, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    admin = require_auth(conn, headers, "admin")
    tx_type = str(body.get("type", "credit")).strip()
    reason = str(body.get("reason") or "تعديل رصيد من الإدارة").strip()[:200]
    amount = parse_positive_float(body.get("amount"), "المبلغ", 1.0, 50_000_000.0)
    if tx_type not in ("credit", "debit"):
        raise ApiError(422, "نوع العملية يجب أن يكون credit أو debit")

    with write_tx(conn):
        cust = conn.execute("SELECT * FROM users WHERE id = ? AND role = 'customer' AND deleted_at IS NULL", (customer_id,)).fetchone()
        if not cust:
            raise ApiError(404, "الزبون غير موجود")

        if tx_type == "credit":
            tx = wallet_credit(conn, customer_id, amount, "admin_adjustment", f"إيداع إداري: {reason}", f"Admin credit: {reason}")
        else:
            tx = wallet_debit(conn, customer_id, amount, "admin_adjustment", f"خصم إداري: {reason}", f"Admin debit: {reason}")
            if not tx:
                raise ApiError(400, "رصيد الزبون غير كافٍ للخصم")

        log_audit(conn, int(admin["id"]), f"wallet.admin_{tx_type}", "user", customer_id, {"amount": amount, "reason": reason})

    BROKER.publish("wallet.updated", {"user_id": customer_id, "balance": float(tx["balance_after"])}, user_ids=[customer_id], roles=["admin"])
    return ok({
        "user_id": customer_id,
        "new_balance": float(tx["balance_after"]),
        "transaction_number": tx["transaction_number"],
    }, "تم تحديث محفظة الزبون بنجاح")


def handle_admin_complaints(conn: sqlite3.Connection, headers: Any) -> tuple[int, dict[str, Any]]:
    require_auth(conn, headers, "admin", "dispatcher")
    rows = conn.execute(
        """
        SELECT c.*, u.name AS user_name, u.phone AS user_phone, t.trip_number
        FROM complaints c
        JOIN users u ON u.id = c.user_id
        LEFT JOIN trips t ON t.id = c.trip_id
        ORDER BY CASE c.status WHEN 'open' THEN 0 WHEN 'in_review' THEN 1 ELSE 2 END, c.id DESC
        """
    ).fetchall()
    return ok([dict(r) for r in rows])


def handle_admin_resolve_complaint(conn: sqlite3.Connection, headers: Any, comp_id: int, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    admin = require_auth(conn, headers, "admin", "dispatcher")
    status = str(body.get("status", "resolved")).strip()
    notes = str(body.get("resolution_notes") or "").strip()
    if status not in ("in_review", "resolved", "dismissed"):
        raise ApiError(422, "حالة الشكوى غير صالحة")
    if status in ("resolved", "dismissed") and not notes:
        raise ApiError(422, "ملاحظات المعالجة مطلوبة")

    now = utc_now_iso()
    with write_tx(conn):
        comp = conn.execute("SELECT * FROM complaints WHERE id = ?", (comp_id,)).fetchone()
        if not comp:
            raise ApiError(404, "الشكوى غير موجودة")
        conn.execute(
            "UPDATE complaints SET status = ?, resolution_notes = ?, resolved_by = ?, resolved_at = ?, updated_at = ? WHERE id = ?",
            (status, notes, admin["id"], now, now, comp_id),
        )
        row = dict(conn.execute("SELECT * FROM complaints WHERE id = ?", (comp_id,)).fetchone())
        log_audit(conn, int(admin["id"]), "complaint.resolved", "complaint", comp_id, {"status": status})
        create_notification(
            conn, int(comp["user_id"]), "تمت معالجة شكواك", "Complaint Updated",
            f"تحديث الشكوى #{comp_id}: {notes}", f"Complaint #{comp_id} updated: {notes}",
            "complaint.resolved", {"complaint_id": comp_id}, emit_sse=False,
        )

    BROKER.publish("complaint.updated", row, user_ids=[int(comp["user_id"])], roles=["admin"])
    return ok(row, "تم تحديث حالة الشكوى بنجاح")


def handle_admin_categories(conn: sqlite3.Connection, headers: Any, method: str, cat_id: int | None, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    admin = require_auth(conn, headers, "admin", "dispatcher")
    if method == "GET":
        rows = conn.execute("SELECT * FROM vehicle_categories ORDER BY sort_order, id").fetchall()
        return ok([dict(r) for r in rows])

    if admin["role"] != "admin":
        raise ApiError(403, "صلاحية تعديل فئات المركبات مقتصرة على المدير")

    now = utc_now_iso()
    if method == "POST":
        code = str(body.get("code", "")).strip().lower()
        name_ar = str(body.get("name_ar", "")).strip()
        name_en = str(body.get("name_en", "")).strip() or code.upper()
        if not code or not name_ar:
            raise ApiError(422, "الكود والاسم العربي مطلوبان")
        base_fare = parse_positive_float(body.get("base_fare", 3000), "الأجرة الأساسية", 0.0)
        per_km = parse_positive_float(body.get("per_km_rate", 500), "سعر الكيلومتر", 0.0)
        per_min = parse_positive_float(body.get("per_minute_rate", 100), "سعر الدقيقة", 0.0)
        min_fare = parse_positive_float(body.get("minimum_fare", 3500), "الحد الأدنى", 0.0)
        cancel_fee = parse_positive_float(body.get("cancellation_fee", 1500), "رسوم الإلغاء", 0.0)
        free_wait = int(parse_positive_float(body.get("free_waiting_minutes", 5), "دقائق الانتظار المجانية", 0.0, 60.0))
        wait_fee = parse_positive_float(body.get("waiting_fee_per_min", 250), "رسوم الانتظار", 0.0)
        comm_rate = body.get("commission_rate")
        if comm_rate is not None and str(comm_rate).strip() != "":
            comm_rate = parse_positive_float(comm_rate, "العمولة", 0.0, 100.0)
        else:
            comm_rate = None

        with write_tx(conn):
            if conn.execute("SELECT id FROM vehicle_categories WHERE code = ?", (code,)).fetchone():
                raise ApiError(409, "كود الفئة موجود مسبقاً")
            cur = conn.execute(
                """
                INSERT INTO vehicle_categories (
                    name_ar, name_en, code, base_fare, per_km_rate, per_minute_rate, minimum_fare,
                    cancellation_fee, free_waiting_minutes, waiting_fee_per_min, commission_rate,
                    capacity, description_ar, description_en, sort_order, is_active, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    name_ar, name_en, code, base_fare, per_km, per_min, min_fare,
                    cancel_fee, free_wait, wait_fee, comm_rate,
                    parse_int(body.get("capacity", 4), "السعة", 1, 20), body.get("description_ar"), body.get("description_en"),
                    parse_int(body.get("sort_order", 10), "الترتيب", 0, 1000), 1 if body.get("is_active", True) else 0, now, now,
                ),
            )
            cat_row = dict(conn.execute("SELECT * FROM vehicle_categories WHERE id = ?", (cur.lastrowid,)).fetchone())
            log_audit(conn, int(admin["id"]), "category.created", "vehicle_category", cat_row["id"], cat_row)
        BROKER.publish("pricing.updated", {"category": cat_row}, broadcast_all=True)
        return ok(cat_row, "تمت إضافة فئة المركبة بنجاح", status=201)

    if cat_id is None:
        raise ApiError(400, "معرف الفئة مطلوب")

    if method == "DELETE":
        with write_tx(conn):
            in_use = conn.execute("SELECT 1 FROM captain_vehicles WHERE vehicle_category_id = ? LIMIT 1", (cat_id,)).fetchone()
            if in_use:
                conn.execute("UPDATE vehicle_categories SET is_active = 0, updated_at = ? WHERE id = ?", (now, cat_id))
            else:
                cur = conn.execute("DELETE FROM vehicle_categories WHERE id = ?", (cat_id,))
                if cur.rowcount == 0:
                    raise ApiError(404, "الفئة غير موجودة")
            log_audit(conn, int(admin["id"]), "category.deleted", "vehicle_category", cat_id)
        BROKER.publish("pricing.updated", {"deleted_category_id": cat_id}, broadcast_all=True)
        return ok(message="تم حذف/تعطيل الفئة بنجاح")

    # PUT update
    with write_tx(conn):
        existing = conn.execute("SELECT * FROM vehicle_categories WHERE id = ?", (cat_id,)).fetchone()
        if not existing:
            raise ApiError(404, "الفئة غير موجودة")

        updates: list[str] = []
        params: list[Any] = []
        numeric_fields = {
            "base_fare": (0.0, 1_000_000.0),
            "per_km_rate": (0.0, 100_000.0),
            "per_minute_rate": (0.0, 100_000.0),
            "minimum_fare": (0.0, 1_000_000.0),
            "cancellation_fee": (0.0, 500_000.0),
            "free_waiting_minutes": (0.0, 60.0),
            "waiting_fee_per_min": (0.0, 50_000.0),
        }
        for f, (mn, mx) in numeric_fields.items():
            if f in body and body[f] is not None:
                val = parse_positive_float(body[f], f, mn, mx)
                updates.append(f"{f} = ?")
                params.append(int(val) if f == "free_waiting_minutes" else val)

        if "commission_rate" in body:
            cr = body["commission_rate"]
            if cr is None or str(cr).strip() == "":
                updates.append("commission_rate = NULL")
            else:
                updates.append("commission_rate = ?")
                params.append(parse_positive_float(cr, "commission_rate", 0.0, 100.0))

        for tf in ("name_ar", "name_en", "description_ar", "description_en"):
            if tf in body and body[tf] is not None:
                updates.append(f"{tf} = ?")
                params.append(str(body[tf]).strip())
        if "is_active" in body:
            updates.append("is_active = ?")
            params.append(1 if body["is_active"] else 0)
        if "capacity" in body and body["capacity"] is not None:
            updates.append("capacity = ?")
            params.append(int(parse_positive_float(body["capacity"], "capacity", 1, 20)))

        if updates:
            updates.append("updated_at = ?")
            params.append(now)
            params.append(cat_id)
            conn.execute(f"UPDATE vehicle_categories SET {', '.join(updates)} WHERE id = ?", params)

        cat_row = dict(conn.execute("SELECT * FROM vehicle_categories WHERE id = ?", (cat_id,)).fetchone())
        log_audit(conn, int(admin["id"]), "category.updated", "vehicle_category", cat_id, cat_row)

    BROKER.publish("pricing.updated", {"category": cat_row}, broadcast_all=True)
    return ok(cat_row, "تم تحديث تسعيرة الفئة بنجاح")


def handle_admin_zones(conn: sqlite3.Connection, headers: Any) -> tuple[int, dict[str, Any]]:
    require_auth(conn, headers, "admin", "dispatcher")
    rows = conn.execute(
        """
        SELECT z.*, c.name_ar AS city_name_ar, c.name_en AS city_name_en
        FROM zones z JOIN cities c ON c.id = z.city_id
        ORDER BY z.id
        """
    ).fetchall()
    return ok([dict(r) for r in rows])


def handle_admin_update_zone(conn: sqlite3.Connection, headers: Any, zone_id: int, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    admin = require_auth(conn, headers, "admin")
    surge = parse_positive_float(body.get("surge_multiplier"), "مضاعف الذروة", 1.0, 5.0)
    now = utc_now_iso()

    with write_tx(conn):
        z = conn.execute("SELECT * FROM zones WHERE id = ?", (zone_id,)).fetchone()
        if not z:
            raise ApiError(404, "المنطقة غير موجودة")
        is_active = int(bool(body["is_active"])) if "is_active" in body else int(z["is_active"])
        conn.execute(
            "UPDATE zones SET surge_multiplier = ?, is_active = ?, updated_at = ? WHERE id = ?",
            (round(surge, 2), is_active, now, zone_id),
        )
        updated = dict(conn.execute("SELECT * FROM zones WHERE id = ?", (zone_id,)).fetchone())
        log_audit(conn, int(admin["id"]), "zone.surge_updated", "zone", zone_id, {"surge_multiplier": surge})

    all_zones = [dict(r) for r in conn.execute("SELECT id, name_ar, name_en, surge_multiplier FROM zones WHERE is_active = 1").fetchall()]
    BROKER.publish("surge.updated", {"zone": updated, "zones": all_zones}, broadcast_all=True)
    return ok(updated, "تم تحديث مضاعف الذروة للمنطقة بنجاح")


def handle_admin_reset_surge(conn: sqlite3.Connection, headers: Any) -> tuple[int, dict[str, Any]]:
    admin = require_auth(conn, headers, "admin")
    now = utc_now_iso()
    with write_tx(conn):
        conn.execute("UPDATE zones SET surge_multiplier = 1.0, updated_at = ?", (now,))
        log_audit(conn, int(admin["id"]), "zone.surge_reset_all")
    all_zones = [dict(r) for r in conn.execute("SELECT id, name_ar, name_en, surge_multiplier FROM zones WHERE is_active = 1").fetchall()]
    BROKER.publish("surge.updated", {"reset": True, "zones": all_zones}, broadcast_all=True)
    return ok(all_zones, "تم إعادة ضبط جميع أسعار الذروة إلى 1.0x")


def handle_admin_settings(conn: sqlite3.Connection, headers: Any, method: str, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    admin = require_auth(conn, headers, "admin", "dispatcher")
    if method == "GET":
        rows = conn.execute("SELECT key, value, group_name, description, updated_at FROM system_settings ORDER BY key").fetchall()
        kv = {r["key"]: r["value"] for r in rows}
        # Env-configured global values take precedence over stored
        # settings; surface the resolved values so admin, public config
        # and money inserts always agree.
        kv.update({
            "currency": resolved_currency(conn),
            "currency_symbol": resolved_currency_symbol(conn),
            "default_country_code": resolved_default_country_code(conn),
            "locale": resolved_locale(conn),
        })
        items = [dict(r) for r in rows]
        for item in items:
            if item["key"] in kv:
                item["value"] = kv[item["key"]]
        return ok({"settings": kv, "items": items})

    if admin["role"] != "admin":
        raise ApiError(403, "صلاحية تعديل الإعدادات مقتصرة على المدير")

    updates_map = body.get("settings") if isinstance(body.get("settings"), dict) else body
    allowed_numeric = {
        "captain_commission_rate": (0.0, 100.0),
        "free_waiting_minutes": (0.0, 60.0),
        "waiting_fee_per_min": (0.0, 50_000.0),
        "delivery_base_fare": (0.0, 100_000.0),
        "delivery_per_km_rate": (0.0, 50_000.0),
        "delivery_fragile_fee": (0.0, 50_000.0),
        "min_payout_iqd": (1000.0, 10_000_000.0),
        "trip_search_timeout_seconds": (10.0, 600.0),
    }
    allowed_text = {"app_name", "support_phone", "currency", "currency_symbol", "default_country_code", "locale", "sandbox_otp_enabled"}

    now = utc_now_iso()
    changed: dict[str, str] = {}
    with write_tx(conn):
        for k, v in updates_map.items():
            if v is None:
                continue
            if k in allowed_numeric:
                mn, mx = allowed_numeric[k]
                num = parse_positive_float(v, k, mn, mx)
                sval = str(int(num)) if float(num).is_integer() else str(round(num, 2))
                conn.execute(
                    "INSERT INTO system_settings (key, value, group_name, updated_at) VALUES (?, ?, 'pricing', ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
                    (k, sval, now),
                )
                changed[k] = sval
            elif k in allowed_text:
                sval = str(v).strip()
                # Validate global config values; env vars still take
                # precedence over these stored settings when set.
                try:
                    if k == "currency":
                        sval = normalize_currency_code(sval)
                    elif k == "default_country_code":
                        sval = normalize_country_code(sval)
                    elif k == "locale":
                        sval = normalize_locale(sval)
                    elif k == "currency_symbol" and not (1 <= len(sval) <= 12):
                        raise ValueError("currency_symbol")
                except ValueError:
                    raise ApiError(422, f"قيمة إعداد {k} غير صالحة")
                if k == "sandbox_otp_enabled" and sval not in ("0", "1"):
                    sval = "1" if str(v).lower() in ("true", "1", "yes") else "0"
                conn.execute(
                    "INSERT INTO system_settings (key, value, group_name, updated_at) VALUES (?, ?, 'general', ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
                    (k, sval, now),
                )
                changed[k] = sval
        log_audit(conn, int(admin["id"]), "settings.updated", "system_settings", None, changed)

    rows = conn.execute("SELECT key, value FROM system_settings").fetchall()
    kv = {r["key"]: r["value"] for r in rows}
    kv.update({
        "currency": resolved_currency(conn),
        "currency_symbol": resolved_currency_symbol(conn),
        "default_country_code": resolved_default_country_code(conn),
        "locale": resolved_locale(conn),
    })
    BROKER.publish("pricing.updated", {"settings": {k: kv.get(k) for k in ("app_name", "support_phone", "currency", "currency_symbol", "default_country_code", "locale")}}, broadcast_all=True)
    return ok({"settings": kv}, "تم حفظ إعدادات المنظومة بنجاح")


def handle_admin_coupons(conn: sqlite3.Connection, headers: Any, method: str, coupon_id: int | None, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    admin = require_auth(conn, headers, "admin", "dispatcher")
    if method == "GET":
        rows = conn.execute("SELECT * FROM coupons ORDER BY id DESC").fetchall()
        return ok([dict(r) for r in rows])
    if admin["role"] != "admin":
        raise ApiError(403, "صلاحية إدارة الكوبونات مقتصرة على المدير")

    now = utc_now_iso()
    if method == "POST":
        code = str(body.get("code", "")).strip().upper()
        dtype = str(body.get("discount_type", "percentage")).strip()
        if not code or dtype not in ("percentage", "fixed"):
            raise ApiError(422, "كود الخصم ونوعه (percentage/fixed) مطلوبان")
        dval = parse_positive_float(body.get("discount_value"), "قيمة الخصم", 1.0, 100.0 if dtype == "percentage" else 500_000.0)
        min_spend = parse_positive_float(body.get("min_spend", 0), "الحد الأدنى للإنفاق", 0.0)
        max_disc = body.get("max_discount")
        max_disc_val = parse_positive_float(max_disc, "أقصى خصم", 0.0) if max_disc not in (None, "") else None
        stype = str(body.get("service_type", "all")).strip()
        if stype not in ("all", "taxi", "food", "market", "delivery"):
            raise ApiError(422, "نوع الخدمة غير صالح")
        max_uses = int(parse_positive_float(body.get("max_uses", 1000), "حد الاستخدام", 1.0, 1_000_000.0))

        with write_tx(conn):
            if conn.execute("SELECT id FROM coupons WHERE UPPER(code) = ?", (code,)).fetchone():
                raise ApiError(409, "كود الخصم موجود مسبقاً")
            cur = conn.execute(
                """
                INSERT INTO coupons (code, discount_type, discount_value, min_spend, max_discount, service_type, valid_from, valid_until, max_uses, uses_count, is_active, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?)
                """,
                (code, dtype, dval, min_spend, max_disc_val, stype, body.get("valid_from"), body.get("valid_until"), max_uses, 1 if body.get("is_active", True) else 0, now, now),
            )
            row = dict(conn.execute("SELECT * FROM coupons WHERE id = ?", (cur.lastrowid,)).fetchone())
            log_audit(conn, int(admin["id"]), "coupon.created", "coupon", row["id"], {"code": code})
        return ok(row, "تم إنشاء كوبون الخصم بنجاح", status=201)

    if coupon_id is None:
        raise ApiError(400, "معرف الكوبون مطلوب")

    if method == "DELETE":
        with write_tx(conn):
            cur = conn.execute("DELETE FROM coupons WHERE id = ?", (coupon_id,))
            if cur.rowcount == 0:
                raise ApiError(404, "الكوبون غير موجود")
            log_audit(conn, int(admin["id"]), "coupon.deleted", "coupon", coupon_id)
        return ok(message="تم حذف الكوبون بنجاح")

    with write_tx(conn):
        existing = conn.execute("SELECT * FROM coupons WHERE id = ?", (coupon_id,)).fetchone()
        if not existing:
            raise ApiError(404, "الكوبون غير موجود")
        is_active = int(bool(body["is_active"])) if "is_active" in body else int(existing["is_active"])
        dval = parse_positive_float(body["discount_value"], "قيمة الخصم", 1.0, 100.0 if existing["discount_type"] == "percentage" else 500_000.0) if "discount_value" in body else float(existing["discount_value"])
        max_uses = int(parse_positive_float(body["max_uses"], "حد الاستخدام", 1.0)) if "max_uses" in body else int(existing["max_uses"])
        conn.execute(
            "UPDATE coupons SET is_active = ?, discount_value = ?, max_uses = ?, valid_until = ?, updated_at = ? WHERE id = ?",
            (is_active, dval, max_uses, body.get("valid_until", existing["valid_until"]), now, coupon_id),
        )
        row = dict(conn.execute("SELECT * FROM coupons WHERE id = ?", (coupon_id,)).fetchone())
        log_audit(conn, int(admin["id"]), "coupon.updated", "coupon", coupon_id)
    return ok(row, "تم تحديث الكوبون بنجاح")


def handle_admin_payouts(conn: sqlite3.Connection, headers: Any) -> tuple[int, dict[str, Any]]:
    require_auth(conn, headers, "admin")
    rows = conn.execute(
        """
        SELECT p.*, u.name AS captain_name, u.phone AS captain_phone
        FROM payout_requests p JOIN users u ON u.id = p.user_id
        ORDER BY CASE p.status WHEN 'pending' THEN 0 ELSE 1 END, p.id DESC
        """
    ).fetchall()
    return ok([dict(r) for r in rows])


def handle_admin_payout_decision(conn: sqlite3.Connection, headers: Any, payout_id: int, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    admin = require_auth(conn, headers, "admin")
    decision = str(body.get("decision", "")).strip()
    notes = str(body.get("admin_notes") or "").strip() or None
    if decision not in ("approved", "rejected"):
        raise ApiError(422, "القرار يجب أن يكون approved أو rejected")

    now = utc_now_iso()
    refund_bal = None
    with write_tx(conn):
        p = conn.execute("SELECT * FROM payout_requests WHERE id = ?", (payout_id,)).fetchone()
        if not p:
            raise ApiError(404, "طلب السحب غير موجود")
        if p["status"] != "pending":
            raise ApiError(409, "تمت معالجة طلب السحب مسبقاً")

        conn.execute(
            "UPDATE payout_requests SET status = ?, admin_notes = ?, processed_by = ?, processed_at = ?, updated_at = ? WHERE id = ?",
            (decision, notes, admin["id"], now, now, payout_id),
        )
        if decision == "rejected":
            tx = wallet_credit(
                conn, int(p["user_id"]), float(p["amount"]), "refund",
                f"استرداد مبلغ طلب السحب المرفوض #{payout_id}",
                f"Refund for rejected payout #{payout_id}",
                str(payout_id),
            )
            refund_bal = float(tx["balance_after"])
            create_notification(
                conn, int(p["user_id"]), "تم رفض طلب السحب", "Payout Rejected",
                f"أُعيد مبلغ {int(float(p['amount'])):,} {resolved_currency_symbol(conn)} إلى محفظتك.",
                f"{int(float(p['amount'])):,} {resolved_currency(conn)} was refunded to your wallet.",
                "payout.rejected", {"payout_id": payout_id}, emit_sse=False,
            )
        else:
            create_notification(
                conn, int(p["user_id"]), "تم تحويل أرباحك", "Payout Approved",
                f"تمت الموافقة على تحويل {int(float(p['amount'])):,} {resolved_currency_symbol(conn)} عبر {p['gateway']}.",
                f"Payout of {int(float(p['amount'])):,} {resolved_currency(conn)} via {p['gateway']} approved.",
                "payout.approved", {"payout_id": payout_id}, emit_sse=False,
            )

        updated = dict(conn.execute("SELECT * FROM payout_requests WHERE id = ?", (payout_id,)).fetchone())
        log_audit(conn, int(admin["id"]), f"payout.{decision}", "payout_request", payout_id, {"notes": notes})

    BROKER.publish("payout.updated", updated, user_ids=[int(p["user_id"])], roles=["admin"])
    if refund_bal is not None:
        BROKER.publish("wallet.updated", {"user_id": int(p["user_id"]), "balance": refund_bal}, user_ids=[int(p["user_id"])])
    return ok(updated, "تم تحديث قرار طلب السحب بنجاح")


def handle_admin_finance_report(conn: sqlite3.Connection, headers: Any, query: dict[str, list[str]]) -> tuple[int, dict[str, Any]]:
    require_auth(conn, headers, "admin")
    date_from = (query.get("from") or [""])[0].strip()
    date_to = (query.get("to") or [""])[0].strip()

    where_clause = "WHERE status = 'payment_confirmed'"
    params: list[Any] = []
    import re as _re
    for _d in (date_from, date_to):
        if _d and not _re.fullmatch(r"\d{4}-\d{2}-\d{2}", _d):
            raise ApiError(422, "صيغة التاريخ يجب أن تكون YYYY-MM-DD")
    if date_from:
        where_clause += " AND substr(created_at, 1, 10) >= ?"
        params.append(date_from)
    if date_to:
        where_clause += " AND substr(created_at, 1, 10) <= ?"
        params.append(date_to)

    summary_row = conn.execute(
        f"""
        SELECT
            COUNT(*) AS completed_trips,
            COALESCE(SUM(final_fare), 0) AS gross_revenue_iqd,
            COALESCE(SUM(commission_amount), 0) AS total_commission_iqd,
            COALESCE(SUM(captain_net_amount), 0) AS total_captain_net_iqd,
            COALESCE(SUM(CASE WHEN payment_method = 'wallet' THEN final_fare ELSE 0 END), 0) AS wallet_payments_iqd,
            COALESCE(SUM(CASE WHEN payment_method != 'wallet' THEN final_fare ELSE 0 END), 0) AS cash_payments_iqd
        FROM trips {where_clause}
        """,
        params,
    ).fetchone()

    cancelled_cnt = conn.execute("SELECT COUNT(*) AS c FROM trips WHERE status = 'cancelled'").fetchone()["c"]
    payout_stats = conn.execute(
        """
        SELECT
            COALESCE(SUM(CASE WHEN status = 'pending' THEN amount ELSE 0 END), 0) AS pending_payouts_iqd,
            COALESCE(SUM(CASE WHEN status = 'approved' THEN amount ELSE 0 END), 0) AS approved_payouts_iqd
        FROM payout_requests
        """
    ).fetchone()

    daily_rows = conn.execute(
        f"""
        SELECT substr(created_at, 1, 10) AS date,
               COUNT(*) AS trips_count,
               COALESCE(SUM(final_fare), 0) AS gross_iqd,
               COALESCE(SUM(commission_amount), 0) AS commission_iqd,
               COALESCE(SUM(captain_net_amount), 0) AS captain_net_iqd
        FROM trips {where_clause}
        GROUP BY date ORDER BY date DESC LIMIT 60
        """,
        params,
    ).fetchall()

    trips_rows = conn.execute(f"SELECT * FROM trips {where_clause} ORDER BY id DESC LIMIT 100", params).fetchall()

    return ok({
        "summary": {
            "completed_trips": int(summary_row["completed_trips"]),
            "cancelled_trips": int(cancelled_cnt),
            "gross_revenue_iqd": round(float(summary_row["gross_revenue_iqd"]), 2),
            "total_commission_iqd": round(float(summary_row["total_commission_iqd"]), 2),
            "total_captain_net_iqd": round(float(summary_row["total_captain_net_iqd"]), 2),
            "wallet_payments_iqd": round(float(summary_row["wallet_payments_iqd"]), 2),
            "cash_payments_iqd": round(float(summary_row["cash_payments_iqd"]), 2),
            "pending_payouts_iqd": round(float(payout_stats["pending_payouts_iqd"]), 2),
            "approved_payouts_iqd": round(float(payout_stats["approved_payouts_iqd"]), 2),
        },
        "daily_breakdown": [dict(d) for d in daily_rows],
        "trips": [format_trip(conn, t) for t in trips_rows],
    })


def handle_admin_audit_logs(conn: sqlite3.Connection, headers: Any) -> tuple[int, dict[str, Any]]:
    require_auth(conn, headers, "admin")
    rows = conn.execute(
        """
        SELECT a.*, u.name AS actor_name, u.role AS actor_role
        FROM audit_logs a LEFT JOIN users u ON u.id = a.actor_id
        ORDER BY a.id DESC LIMIT 100
        """
    ).fetchall()
    return ok([dict(r) for r in rows])


_ORDER_FLOW = {
    "pending": {"confirmed", "cancelled"},
    "confirmed": {"preparing", "cancelled"},
    "preparing": {"ready_for_pickup", "cancelled"},
    "ready_for_pickup": {"out_for_delivery", "cancelled"},
    "out_for_delivery": {"delivered"},
    "delivered": set(),
    "cancelled": set(),
}
_PACKAGE_FLOW = {
    "pending": {"assigned", "cancelled"},
    "assigned": {"picked_up", "cancelled"},
    "picked_up": {"in_transit"},
    "in_transit": {"delivered"},
    "delivered": set(),
    "cancelled": set(),
}


def handle_admin_orders(conn: sqlite3.Connection, headers: Any, query: dict[str, list[str]]) -> tuple[int, dict[str, Any]]:
    require_auth(conn, headers, "admin", "dispatcher")
    status_filter = (query.get("status") or [""])[0].strip()
    sql = "SELECT o.*, s.name_ar AS shop_name FROM orders o JOIN shops s ON s.id = o.shop_id WHERE 1=1"
    params: list[Any] = []
    if status_filter and status_filter != "all":
        sql += " AND o.status = ?"
        params.append(status_filter)
    sql += " ORDER BY o.id DESC LIMIT 100"
    return ok([dict(r) for r in conn.execute(sql, params).fetchall()])


def handle_admin_order_status(conn: sqlite3.Connection, headers: Any, order_id: int, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    admin = require_auth(conn, headers, "admin", "dispatcher")
    next_status = str(body.get("status", "")).strip()
    with write_tx(conn):
        order = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        if not order:
            raise ApiError(404, "الطلب غير موجود")
        if next_status not in _ORDER_FLOW.get(order["status"], set()):
            raise ApiError(422, f"انتقال غير مسموح من {order['status']} إلى {next_status}")
        refund = 0.0
        pay_status = order["payment_status"]
        if next_status == "cancelled" and order["payment_method"] == "wallet" and pay_status == "paid":
            refund = float(order["total_amount"])
            wallet_credit(conn, int(order["customer_id"]), refund, "refund",
                          f"استرداد قيمة الطلب الملغي {order['order_number']}",
                          f"Refund for cancelled order {order['order_number']}", str(order_id))
            pay_status = "refunded"
        if next_status == "delivered" and order["payment_method"] == "cash":
            pay_status = "paid"
        conn.execute(
            "UPDATE orders SET status = ?, payment_status = ?, delivered_at = ?, updated_at = ? WHERE id = ?",
            (next_status, pay_status, utc_now_iso() if next_status == "delivered" else order["delivered_at"],
             utc_now_iso(), order_id),
        )
        updated = dict(conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone())
        log_audit(conn, int(admin["id"]), "order.status_updated", "order", order_id, {"status": next_status})
        create_notification(conn, int(order["customer_id"]), "تحديث طلبك", "Order update",
                            f"حالة طلبك {order['order_number']}: {next_status}",
                            f"Your order {order['order_number']} is now {next_status}.",
                            "order.updated", {"order_id": order_id, "status": next_status}, emit_sse=False)
    BROKER.publish("order.updated", updated, user_ids=[int(order["customer_id"])], roles=["admin", "dispatcher"])
    return ok(updated, "تم تحديث حالة الطلب")


def handle_admin_packages(conn: sqlite3.Connection, headers: Any, query: dict[str, list[str]]) -> tuple[int, dict[str, Any]]:
    require_auth(conn, headers, "admin", "dispatcher")
    status_filter = (query.get("status") or [""])[0].strip()
    sql = "SELECT * FROM delivery_packages WHERE 1=1"
    params: list[Any] = []
    if status_filter and status_filter != "all":
        sql += " AND status = ?"
        params.append(status_filter)
    sql += " ORDER BY id DESC LIMIT 100"
    return ok([dict(r) for r in conn.execute(sql, params).fetchall()])


def handle_admin_package_status(conn: sqlite3.Connection, headers: Any, pkg_id: int, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    admin = require_auth(conn, headers, "admin", "dispatcher")
    next_status = str(body.get("status", "")).strip()
    cap_id = parse_int(body["captain_id"], "الكابتن", 1) if body.get("captain_id") is not None else None
    with write_tx(conn):
        pkg = conn.execute("SELECT * FROM delivery_packages WHERE id = ?", (pkg_id,)).fetchone()
        if not pkg:
            raise ApiError(404, "الطرد غير موجود")
        if next_status not in _PACKAGE_FLOW.get(pkg["status"], set()):
            raise ApiError(422, f"انتقال غير مسموح من {pkg['status']} إلى {next_status}")
        if next_status == "assigned":
            if cap_id is None:
                raise ApiError(422, "معرف الكابتن مطلوب للإسناد")
            cap = conn.execute(
                "SELECT id FROM captains WHERE id = ? AND is_active = 1 AND verification_status = 'approved'", (cap_id,)
            ).fetchone()
            if not cap:
                raise ApiError(404, "الكابتن غير موجود أو غير معتمد")
        refund = 0.0
        pay_status = pkg["payment_status"]
        if next_status == "cancelled" and pkg["payment_method"] == "wallet" and pay_status == "paid":
            refund = float(pkg["delivery_fee"])
            wallet_credit(conn, int(pkg["customer_id"]), refund, "refund",
                          f"استرداد رسوم الطرد الملغي {pkg['tracking_number']}",
                          f"Refund for cancelled package {pkg['tracking_number']}", str(pkg_id))
            pay_status = "refunded"
        if next_status == "delivered" and pkg["payment_method"] in ("cash_pickup", "cash_delivery"):
            pay_status = "paid"
        conn.execute(
            "UPDATE delivery_packages SET status = ?, payment_status = ?, captain_id = COALESCE(?, captain_id), "
            "delivered_at = ?, updated_at = ? WHERE id = ?",
            (next_status, pay_status, cap_id,
             utc_now_iso() if next_status == "delivered" else pkg["delivered_at"], utc_now_iso(), pkg_id),
        )
        updated = dict(conn.execute("SELECT * FROM delivery_packages WHERE id = ?", (pkg_id,)).fetchone())
        log_audit(conn, int(admin["id"]), "package.status_updated", "delivery_package", pkg_id, {"status": next_status})
        create_notification(conn, int(pkg["customer_id"]), "تحديث طردك", "Package update",
                            f"حالة طردك {pkg['tracking_number']}: {next_status}",
                            f"Your package {pkg['tracking_number']} is now {next_status}.",
                            "package.updated", {"package_id": pkg_id, "status": next_status}, emit_sse=False)
    BROKER.publish("package.updated", updated, user_ids=[int(pkg["customer_id"])], roles=["admin", "dispatcher"])
    return ok(updated, "تم تحديث حالة الطرد")
