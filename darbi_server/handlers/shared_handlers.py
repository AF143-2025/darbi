"""Shared REST handlers: Trip chat messages, notifications, and Maps/Routing proxy."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from ..db import write_tx
from ..events import BROKER
from ..http_utils import ApiError, ok, parse_int, require_auth, validate_lat_lng
from ..maps import compute_route, reverse_geocode, search_places
from ..security import utc_now_iso


def _authorize_trip_participant(conn: sqlite3.Connection, user: dict[str, Any], trip_id: int) -> tuple[dict[str, Any], list[int]]:
    trip = conn.execute("SELECT * FROM trips WHERE id = ?", (trip_id,)).fetchone()
    if not trip:
        raise ApiError(404, "الرحلة غير موجودة")

    uid = int(user["id"])
    role = user["role"]
    cap_uid = None
    if trip["captain_id"] is not None:
        cap = conn.execute("SELECT user_id FROM captains WHERE id = ?", (trip["captain_id"],)).fetchone()
        cap_uid = int(cap["user_id"]) if cap else None

    if role in ("admin", "dispatcher"):
        pass
    elif role == "customer" and int(trip["customer_id"]) == uid:
        pass
    elif role == "captain" and cap_uid == uid:
        pass
    else:
        raise ApiError(403, "غير مصرح لك بالوصول إلى محادثة هذه الرحلة")

    targets = [int(trip["customer_id"])] + ([cap_uid] if cap_uid else [])
    return dict(trip), targets


def handle_trip_messages(conn: sqlite3.Connection, headers: Any, trip_id: int, method: str, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    user = require_auth(conn, headers)
    trip, targets = _authorize_trip_participant(conn, user, trip_id)

    if method == "GET":
        rows = conn.execute(
            """
            SELECT m.*, u.name AS sender_name
            FROM trip_messages m JOIN users u ON u.id = m.sender_id
            WHERE m.trip_id = ? ORDER BY m.id ASC
            """,
            (trip_id,),
        ).fetchall()
        return ok([dict(r) for r in rows])

    if trip["status"] in ("cancelled", "no_driver_found", "payment_confirmed"):
        raise ApiError(400, "لا يمكن إرسال رسائل لهذه الرحلة بعد انتهائها")

    text = str(body.get("message", "")).strip()
    if not text:
        raise ApiError(422, "نص الرسالة مطلوب")
    if len(text) > 1000:
        raise ApiError(422, "الرسالة طويلة جداً")

    now = utc_now_iso()
    with write_tx(conn):
        cur = conn.execute(
            "INSERT INTO trip_messages (trip_id, sender_id, sender_role, message, created_at) VALUES (?, ?, ?, ?, ?)",
            (trip_id, user["id"], user["role"] if user["role"] != "dispatcher" else "admin", text, now),
        )
        msg_row = dict(
            conn.execute(
                "SELECT m.*, u.name AS sender_name FROM trip_messages m JOIN users u ON u.id = m.sender_id WHERE m.id = ?",
                (cur.lastrowid,),
            ).fetchone()
        )

    BROKER.publish("chat.message", msg_row, user_ids=targets, roles=["admin"])
    return ok(msg_row, "تم إرسال الرسالة", status=201)


def handle_notifications_list(conn: sqlite3.Connection, headers: Any) -> tuple[int, dict[str, Any]]:
    user = require_auth(conn, headers)
    rows = conn.execute(
        "SELECT * FROM notifications WHERE user_id = ? ORDER BY id DESC LIMIT 50",
        (user["id"],),
    ).fetchall()
    items = []
    for r in rows:
        d = dict(r)
        try:
            d["data"] = json.loads(d["data"] or "{}")
        except Exception:
            d["data"] = {}
        items.append(d)
    unread = conn.execute(
        "SELECT COUNT(*) AS cnt FROM notifications WHERE user_id = ? AND read_at IS NULL", (user["id"],)
    ).fetchone()["cnt"]
    return ok({"items": items, "unread_count": int(unread)})


def handle_notifications_read(conn: sqlite3.Connection, headers: Any, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    user = require_auth(conn, headers)
    nid = body.get("id")
    parsed_nid = parse_int(nid, "معرف الإشعار", 1) if nid is not None else None
    now = utc_now_iso()
    with write_tx(conn):
        if parsed_nid is not None:
            conn.execute("UPDATE notifications SET read_at = ? WHERE id = ? AND user_id = ?", (now, parsed_nid, user["id"]))
        else:
            conn.execute("UPDATE notifications SET read_at = ? WHERE user_id = ? AND read_at IS NULL", (now, user["id"]))
    return ok(message="تم تحديد الإشعارات كمقروءة")


def handle_maps_search(conn: sqlite3.Connection, query: dict[str, list[str]]) -> tuple[int, dict[str, Any]]:
    q = (query.get("q") or [""])[0][:120]
    lat_s = (query.get("lat") or [None])[0]
    lng_s = (query.get("lng") or [None])[0]
    # Optional global bias point: both coordinates or neither.
    lat = lng = None
    if lat_s not in (None, "") or lng_s not in (None, ""):
        lat, lng = validate_lat_lng(lat_s, lng_s, "البحث")
    return ok(search_places(conn, q, lat, lng))


def handle_maps_reverse(conn: sqlite3.Connection, query: dict[str, list[str]]) -> tuple[int, dict[str, Any]]:
    lat_s = (query.get("lat") or [None])[0]
    lng_s = (query.get("lng") or [None])[0]
    lat, lng = validate_lat_lng(lat_s, lng_s, "البحث العكسي")
    return ok(reverse_geocode(conn, lat, lng))


def handle_maps_route(conn: sqlite3.Connection, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    p_lat, p_lng = validate_lat_lng(body.get("pickup_lat"), body.get("pickup_lng"), "الانطلاق")
    d_lat, d_lng = validate_lat_lng(body.get("dropoff_lat"), body.get("dropoff_lng"), "الوجهة")
    return ok(compute_route(conn, p_lat, p_lng, d_lat, d_lng))
