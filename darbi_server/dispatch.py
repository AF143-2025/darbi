"""Captain matching, destination filter, and pending trip timeout sweeper."""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import timedelta
from typing import Any

from .config import CAPTAIN_BUSY_STATUSES, LOCATION_STALE_MINUTES
from .db import connect, get_setting, write_tx
from .events import BROKER
from .pricing import haversine_km
from .security import parse_iso, utc_now, utc_now_iso
from .serializers import create_notification, format_trip


def get_busy_captain_ids(conn: sqlite3.Connection) -> set[int]:
    placeholders = ",".join("?" for _ in CAPTAIN_BUSY_STATUSES)
    rows = conn.execute(
        f"SELECT DISTINCT captain_id FROM trips WHERE captain_id IS NOT NULL AND status IN ({placeholders})",
        CAPTAIN_BUSY_STATUSES,
    ).fetchall()
    return {int(r["captain_id"]) for r in rows}


def find_nearby_captains(
    conn: sqlite3.Connection,
    pickup_lat: float,
    pickup_lng: float,
    category_id: int,
    radius_km: float = 12.0,
    limit: int = 10,
    exclude_captain_ids: list[int] | None = None,
    dropoff_lat: float | None = None,
    dropoff_lng: float | None = None,
) -> list[dict[str, Any]]:
    busy = get_busy_captain_ids(conn)
    if exclude_captain_ids:
        busy.update(int(x) for x in exclude_captain_ids)

    rows = conn.execute(
        """
        SELECT c.*, u.status AS user_status, cv.vehicle_category_id, vc.code AS category_code
        FROM captains c
        JOIN users u ON u.id = c.user_id
        JOIN captain_vehicles cv ON cv.captain_id = c.id AND cv.is_active = 1
        JOIN vehicle_categories vc ON vc.id = cv.vehicle_category_id
        WHERE c.is_online = 1
          AND c.is_active = 1
          AND c.verification_status = 'approved'
          AND u.status = 'active'
          AND u.deleted_at IS NULL
          AND cv.vehicle_category_id = ?
          AND c.current_lat IS NOT NULL
          AND c.current_lng IS NOT NULL
        """,
        (category_id,),
    ).fetchall()

    cutoff = utc_now() - timedelta(minutes=LOCATION_STALE_MINUTES)
    candidates: list[dict[str, Any]] = []

    for r in rows:
        cap_id = int(r["id"])
        if cap_id in busy:
            continue
        if r["category_code"] == "women" and r["gender"] != "female":
            continue
        loc_dt = parse_iso(r["last_location_at"])
        if not loc_dt or loc_dt < cutoff:
            continue

        dist = haversine_km(pickup_lat, pickup_lng, float(r["current_lat"]), float(r["current_lng"]))
        if dist > radius_km:
            continue

        if (
            r["destination_mode_enabled"]
            and r["destination_lat"] is not None
            and r["destination_lng"] is not None
            and dropoff_lat is not None
            and dropoff_lng is not None
        ):
            dest_lat = float(r["destination_lat"])
            dest_lng = float(r["destination_lng"])
            d_dropoff_to_dest = haversine_km(dropoff_lat, dropoff_lng, dest_lat, dest_lng)
            d_pickup_to_dest = haversine_km(pickup_lat, pickup_lng, dest_lat, dest_lng)
            if d_dropoff_to_dest > 6.0 and d_dropoff_to_dest >= d_pickup_to_dest:
                continue

        item = dict(r)
        item["distance_km"] = dist
        item["eta_minutes"] = max(2, round(dist * 2.5))
        candidates.append(item)

    candidates.sort(key=lambda x: x["distance_km"])
    seen: set[int] = set()
    unique: list[dict[str, Any]] = []
    for cand in candidates:
        if int(cand["id"]) in seen:
            continue
        seen.add(int(cand["id"]))
        unique.append(cand)
    return unique[:limit]


def sweep_expired_pending_trips_once(db_path: str | None = None) -> list[int]:
    conn = connect(db_path)
    expired_ids: list[int] = []
    try:
        timeout_sec = int(float(get_setting(conn, "trip_search_timeout_seconds", "90")))
        if timeout_sec <= 0:
            return []
        cutoff = utc_now() - timedelta(seconds=timeout_sec)
        pending = conn.execute("SELECT id, customer_id, created_at FROM trips WHERE status = 'pending'").fetchall()
        to_expire = []
        for row in pending:
            created = parse_iso(row["created_at"])
            if created and created <= cutoff:
                to_expire.append((int(row["id"]), int(row["customer_id"])))
        if not to_expire:
            return []

        now = utc_now_iso()
        trips_to_emit = []
        with write_tx(conn):
            for trip_id, cust_id in to_expire:
                cur = conn.execute(
                    "UPDATE trips SET status = 'no_driver_found', updated_at = ? WHERE id = ? AND status = 'pending'",
                    (now, trip_id),
                )
                if cur.rowcount > 0:
                    expired_ids.append(trip_id)
                    full = conn.execute("SELECT * FROM trips WHERE id = ?", (trip_id,)).fetchone()
                    if full["wallet_hold_amount"] and float(full["wallet_hold_amount"]) > 0:
                        from .pricing import wallet_credit
                        wallet_credit(conn, cust_id, float(full["wallet_hold_amount"]), "refund",
                                      "استرداد حجز أجرة رحلة لم يُعثر لها على كابتن",
                                      "Wallet hold refund: no driver found", str(trip_id))
                        conn.execute("UPDATE trips SET wallet_hold_amount = 0 WHERE id = ?", (trip_id,))
                    if full["coupon_code"]:
                        conn.execute(
                            "UPDATE coupons SET uses_count = MAX(0, uses_count - 1) WHERE UPPER(code) = UPPER(?)",
                            (full["coupon_code"],),
                        )
                    row = conn.execute("SELECT * FROM trips WHERE id = ?", (trip_id,)).fetchone()
                    trip_payload = format_trip(conn, row)
                    trips_to_emit.append((cust_id, trip_payload))
                    create_notification(
                        conn,
                        cust_id,
                        "لم يتم العثور على كابتن متاح",
                        "No driver found",
                        f"نعتذر، لم يتم قبول الرحلة {trip_payload['trip_number']} ضمن الوقت المحدد. يرجى المحاولة مجدداً.",
                        f"No captain accepted trip {trip_payload['trip_number']} in time. Please try again.",
                        "trip.no_driver",
                        {"trip_id": trip_id},
                        emit_sse=False,
                    )

        for cust_id, payload in trips_to_emit:
            BROKER.publish("trip.no_driver", payload, user_ids=[cust_id], roles=["admin"])
        return expired_ids
    finally:
        conn.close()


def start_timeout_sweeper(stop_event: threading.Event, db_path: str | None = None) -> threading.Thread:
    def _loop() -> None:
        while not stop_event.wait(5.0):
            try:
                sweep_expired_pending_trips_once(db_path)
            except Exception:
                import logging
                logging.getLogger("darbi.sweeper").exception("trip timeout sweep failed")

    t = threading.Thread(target=_loop, name="darbi-trip-sweeper", daemon=True)
    t.start()
    return t


def parse_rejected_ids(raw: str | None) -> list[int]:
    try:
        vals = json.loads(raw or "[]")
        return [int(x) for x in vals]
    except Exception:
        return []
