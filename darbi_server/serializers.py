"""Canonical JSON serializers and notification helper for DARBI server."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from .events import BROKER
from .pricing import ensure_wallet
from .security import utc_now_iso


def format_user_summary(conn: sqlite3.Connection, user_row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    wallet = ensure_wallet(conn, int(user_row["id"]))
    return {
        "id": int(user_row["id"]),
        "name": user_row["name"],
        "phone": user_row["phone"],
        "email": user_row["email"],
        "role": user_row["role"],
        "status": user_row["status"],
        "avatar": user_row["avatar"],
        "rating": round(float(user_row["rating"]), 2),
        "locale": user_row["locale"],
        "wallet_balance": float(wallet["balance"]),
        "wallet_points": int(wallet["points"]),
        "currency": wallet["currency"],
    }


def format_captain(conn: sqlite3.Connection, cap_row: sqlite3.Row | dict[str, Any], include_docs: bool = True, include_sensitive: bool = True) -> dict[str, Any]:
    cap_id = int(cap_row["id"])
    user = conn.execute("SELECT * FROM users WHERE id = ?", (cap_row["user_id"],)).fetchone()
    veh = conn.execute(
        """
        SELECT v.*, vc.name_ar AS cat_name_ar, vc.name_en AS cat_name_en, vc.code AS cat_code
        FROM captain_vehicles v
        JOIN vehicle_categories vc ON vc.id = v.vehicle_category_id
        WHERE v.captain_id = ? AND v.is_active = 1
        ORDER BY v.id DESC LIMIT 1
        """,
        (cap_id,),
    ).fetchone()
    wallet = ensure_wallet(conn, int(cap_row["user_id"]))
    docs = []
    if include_docs and include_sensitive:
        doc_rows = conn.execute(
            "SELECT id, doc_type, file_url, status, rejection_reason, reviewed_at, created_at FROM captain_documents WHERE captain_id = ? ORDER BY id",
            (cap_id,),
        ).fetchall()
        docs = [dict(d) for d in doc_rows]

    vehicle_obj = None
    if veh:
        vehicle_obj = {
            "id": int(veh["id"]),
            "vehicle_category_id": int(veh["vehicle_category_id"]),
            "category_code": veh["cat_code"],
            "category_name_ar": veh["cat_name_ar"],
            "category_name_en": veh["cat_name_en"],
            "make": veh["make"],
            "brand": veh["make"],
            "model": veh["model"],
            "year": int(veh["year"]),
            "color": veh["color"],
            "plate_number": veh["plate_number"],
            "plate_letter": veh["plate_letter"],
            "plate_governorate": veh["plate_governorate"],
            "display_name": f"{veh['make']} {veh['model']} ({veh['color']})",
        }

    return {
        "id": cap_id,
        "user_id": int(cap_row["user_id"]),
        "city_id": cap_row["city_id"],
        "name": user["name"] if user else None,
        "phone": user["phone"] if user else None,
        "avatar": user["avatar"] if user else None,
        "rating": round(float(user["rating"]), 2) if user else 5.0,
        "user_status": user["status"] if user else "active",
        "national_id_number": cap_row["national_id_number"] if include_sensitive else None,
        "license_number": cap_row["license_number"] if include_sensitive else None,
        "gender": cap_row["gender"] if "gender" in cap_row.keys() else None,
        "is_active": bool(cap_row["is_active"]),
        "is_online": bool(cap_row["is_online"]),
        "auto_accept": bool(cap_row["auto_accept"]),
        "destination_mode_enabled": bool(cap_row["destination_mode_enabled"]),
        "destination_lat": float(cap_row["destination_lat"]) if cap_row["destination_lat"] is not None else None,
        "destination_lng": float(cap_row["destination_lng"]) if cap_row["destination_lng"] is not None else None,
        "destination_label": cap_row["destination_label"],
        "current_lat": float(cap_row["current_lat"]) if cap_row["current_lat"] is not None else None,
        "current_lng": float(cap_row["current_lng"]) if cap_row["current_lng"] is not None else None,
        "heading": float(cap_row["heading"] or 0.0),
        "last_location_at": cap_row["last_location_at"],
        "total_trips": int(cap_row["total_trips_completed"]),
        "total_trips_completed": int(cap_row["total_trips_completed"]),
        "acceptance_rate": float(cap_row["acceptance_rate"]),
        "cancellation_rate": float(cap_row["cancellation_rate"]),
        "verification_status": cap_row["verification_status"],
        "rejection_reason": cap_row["rejection_reason"],
        "wallet_balance": float(wallet["balance"]),
        "vehicle": vehicle_obj,
        "documents": docs,
        "created_at": cap_row["created_at"],
    }


def format_trip(conn: sqlite3.Connection, trip_row: sqlite3.Row | dict[str, Any], *, hide_customer_contact: bool = False) -> dict[str, Any]:
    trip_id = int(trip_row["id"])
    cat = conn.execute("SELECT * FROM vehicle_categories WHERE id = ?", (trip_row["vehicle_category_id"],)).fetchone()
    cust = conn.execute("SELECT id, name, phone, avatar, rating FROM users WHERE id = ?", (trip_row["customer_id"],)).fetchone()

    captain_data = None
    if trip_row["captain_id"] is not None:
        cap = conn.execute("SELECT * FROM captains WHERE id = ?", (trip_row["captain_id"],)).fetchone()
        if cap:
            cap_full = format_captain(conn, cap, include_docs=False)
            captain_data = {
                "id": cap_full["id"],
                "user_id": cap_full["user_id"],
                "name": cap_full["name"],
                "phone": cap_full["phone"],
                "avatar": cap_full["avatar"],
                "rating": cap_full["rating"],
                "total_trips": cap_full["total_trips_completed"],
                "current_lat": cap_full["current_lat"],
                "current_lng": cap_full["current_lng"],
                "heading": cap_full["heading"],
                "vehicle": cap_full["vehicle"],
            }

    rated = conn.execute(
        "SELECT 1 FROM reviews WHERE reviewable_type = 'trip' AND reviewable_id = ?",
        (trip_id,),
    ).fetchone() is not None

    eff_fare = float(trip_row["final_fare"]) if trip_row["final_fare"] is not None else float(trip_row["estimated_fare"])

    return {
        "id": trip_id,
        "trip_number": trip_row["trip_number"],
        "status": trip_row["status"],
        "category": {
            "id": int(cat["id"]),
            "name_ar": cat["name_ar"],
            "name_en": cat["name_en"],
            "code": cat["code"],
        } if cat else None,
        "customer": {
            "id": int(cust["id"]),
            "name": (str(cust["name"]).split()[0] if hide_customer_contact and cust["name"] else cust["name"]),
            "phone": None if hide_customer_contact else cust["phone"],
            "avatar": cust["avatar"],
            "rating": round(float(cust["rating"]), 2),
        } if cust else None,
        "pickup": {
            "lat": float(trip_row["pickup_lat"]),
            "lng": float(trip_row["pickup_lng"]),
            "address": trip_row["pickup_address"],
        },
        "dropoff": {
            "lat": float(trip_row["dropoff_lat"]),
            "lng": float(trip_row["dropoff_lng"]),
            "address": trip_row["dropoff_address"],
        },
        "distance_km": float(trip_row["estimated_distance_km"]),
        "duration_mins": int(trip_row["estimated_duration_mins"]),
        "actual_distance_km": float(trip_row["actual_distance_km"]) if trip_row["actual_distance_km"] is not None else None,
        "actual_duration_mins": int(trip_row["actual_duration_mins"]) if trip_row["actual_duration_mins"] is not None else None,
        "waiting_minutes": int(trip_row["waiting_minutes"]),
        "base_fare": float(trip_row["base_fare"]),
        "distance_fare": float(trip_row["distance_fare"]),
        "time_fare": float(trip_row["time_fare"]),
        "waiting_fee": float(trip_row["waiting_fee"]),
        "surge_multiplier": float(trip_row["surge_multiplier"]),
        "coupon_code": trip_row["coupon_code"],
        "discount_amount": float(trip_row["discount_amount"]),
        "estimated_fare": float(trip_row["estimated_fare"]),
        "final_fare": float(trip_row["final_fare"]) if trip_row["final_fare"] is not None else None,
        "fare": eff_fare,
        "commission_rate": float(trip_row["commission_rate"]),
        "commission_amount": float(trip_row["commission_amount"]),
        "captain_net_amount": float(trip_row["captain_net_amount"]),
        "tip_amount": float(trip_row["tip_amount"]),
        "currency": trip_row["currency"],
        "payment_method": trip_row["payment_method"],
        "payment_status": trip_row["payment_status"],
        "cancellation_reason": trip_row["cancellation_reason"],
        "cancelled_by": trip_row["cancelled_by"],
        "cancellation_fee_applied": float(trip_row["cancellation_fee_applied"]),
        "captain": captain_data,
        "accepted_at": trip_row["accepted_at"],
        "arriving_at": trip_row["arriving_at"],
        "arrived_at": trip_row["arrived_at"],
        "waiting_started_at": trip_row["waiting_started_at"],
        "started_at": trip_row["started_at"],
        "completed_at": trip_row["completed_at"],
        "payment_confirmed_at": trip_row["payment_confirmed_at"],
        "cancelled_at": trip_row["cancelled_at"],
        "created_at": trip_row["created_at"],
        "rated": rated,
    }


def create_notification(
    conn: sqlite3.Connection,
    user_id: int,
    title_ar: str,
    title_en: str,
    body_ar: str,
    body_en: str,
    ntype: str = "general",
    data: dict[str, Any] | None = None,
    emit_sse: bool = True,
) -> dict[str, Any]:
    now = utc_now_iso()
    cur = conn.execute(
        """
        INSERT INTO notifications (user_id, title_ar, title_en, body_ar, body_en, type, data, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (user_id, title_ar, title_en, body_ar, body_en, ntype, json.dumps(data or {}, ensure_ascii=False), now),
    )
    row = dict(conn.execute("SELECT * FROM notifications WHERE id = ?", (cur.lastrowid,)).fetchone())
    row["data"] = data or {}
    if emit_sse:
        BROKER.publish("notification.created", row, user_ids=[user_id])
    return row
