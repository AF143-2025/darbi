"""Pricing, surge, commission split, coupons, and atomic wallet operations."""

from __future__ import annotations

import math
import secrets
import sqlite3
from typing import Any

from .db import get_setting, resolved_currency, resolved_currency_symbol
from .security import parse_iso, utc_now, utc_now_iso


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    earth_radius = 6371.0
    d_lat = math.radians(lat2 - lat1)
    d_lon = math.radians(lon2 - lon1)
    a = (
        math.sin(d_lat / 2) ** 2
        + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(d_lon / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return round(earth_radius * c, 2)


def estimate_duration_mins(distance_km: float) -> int:
    return max(5, round(2 + distance_km * 2.2))


def round_iqd_250(amount: float) -> float:
    """Round up to the next 250 (historic IQD cash step; kept for all currencies)."""
    if amount <= 0:
        return 0.0
    return float(math.ceil((amount - 1e-6) / 250.0) * 250)


def determine_zone_surge(conn: sqlite3.Connection, lat: float, lng: float) -> float:
    rows = conn.execute(
        "SELECT center_lat, center_lng, radius_km, surge_multiplier FROM zones WHERE is_active = 1"
    ).fetchall()
    best_mult = 1.0
    best_dist = float("inf")
    for row in rows:
        dist = haversine_km(lat, lng, float(row["center_lat"]), float(row["center_lng"]))
        if dist <= float(row["radius_km"]) and dist < best_dist:
            best_dist = dist
            best_mult = max(1.0, float(row["surge_multiplier"]))
    return round(best_mult, 2)


def calculate_taxi_fare(
    conn: sqlite3.Connection,
    category: sqlite3.Row | dict[str, Any],
    distance_km: float,
    duration_mins: int,
    pickup_lat: float,
    pickup_lng: float,
    waiting_minutes: int = 0,
    surge_override: float | None = None,
) -> dict[str, Any]:
    base_fare = float(category["base_fare"])
    per_km_rate = float(category["per_km_rate"])
    per_minute_rate = float(category["per_minute_rate"])
    distance_fare = round(distance_km * per_km_rate, 2)
    time_fare = round(duration_mins * per_minute_rate, 2)

    free_wait = int(category["free_waiting_minutes"] if category["free_waiting_minutes"] is not None else get_setting(conn, "free_waiting_minutes", "5"))
    wait_rate = float(category["waiting_fee_per_min"] if category["waiting_fee_per_min"] is not None else get_setting(conn, "waiting_fee_per_min", "250"))
    billable_wait = max(0, waiting_minutes - free_wait)
    waiting_fee = round(billable_wait * wait_rate, 2)

    surge = round(max(1.0, float(surge_override)), 2) if surge_override is not None else determine_zone_surge(conn, pickup_lat, pickup_lng)
    subtotal = (base_fare + distance_fare + time_fare) * surge + waiting_fee
    min_fare = float(category["minimum_fare"])
    calculated_fare = round_iqd_250(max(subtotal, min_fare))

    return {
        "base_fare": base_fare,
        "per_km_rate": per_km_rate,
        "per_minute_rate": per_minute_rate,
        "free_waiting_minutes": free_wait,
        "waiting_fee_per_min": wait_rate,
        "distance_fare": distance_fare,
        "time_fare": time_fare,
        "waiting_fee": waiting_fee,
        "surge_multiplier": surge,
        "minimum_fare": min_fare,
        "calculated_fare": calculated_fare,
        "currency": resolved_currency(conn),
    }


def calculate_commission_split(
    conn: sqlite3.Connection,
    final_fare: float,
    category: sqlite3.Row | dict[str, Any] | None = None,
    rate_override: float | None = None,
) -> dict[str, float]:
    if rate_override is not None:
        rate = float(rate_override)
    else:
        cat_rate = category["commission_rate"] if category is not None else None
        rate = float(cat_rate) if cat_rate is not None else float(get_setting(conn, "captain_commission_rate", "15"))
    rate = max(0.0, min(100.0, rate))
    commission_amount = round((final_fare * rate) / 100.0, 2)
    captain_net = round(final_fare - commission_amount, 2)
    return {
        "commission_rate": rate,
        "commission_amount": commission_amount,
        "captain_net_amount": captain_net,
    }


def calculate_delivery_fare(conn: sqlite3.Connection, distance_km: float, package_type: str, is_fragile: bool) -> float:
    base = float(get_setting(conn, "delivery_base_fare", "3000"))
    per_km = float(get_setting(conn, "delivery_per_km_rate", "500"))
    fragile_fee = float(get_setting(conn, "delivery_fragile_fee", "1000")) if is_fragile else 0.0
    mult = {
        "documents": 1.0,
        "small_box": 1.0,
        "medium_box": 1.3,
        "large_cargo": 1.8,
        "fragile": 1.2,
    }.get(package_type, 1.0)
    raw = (base + distance_km * per_km) * mult + fragile_fee
    return round_iqd_250(raw)


def validate_and_calc_coupon(
    conn: sqlite3.Connection,
    code: str | None,
    amount: float,
    service_type: str = "taxi",
) -> tuple[dict[str, Any] | None, float, str | None]:
    if not code or not code.strip():
        return None, 0.0, None
    clean_code = code.strip().upper()
    row = conn.execute("SELECT * FROM coupons WHERE UPPER(code) = ?", (clean_code,)).fetchone()
    if not row or not row["is_active"]:
        return None, 0.0, "كود الخصم غير صالح أو غير مفعل"
    if int(row["uses_count"]) >= int(row["max_uses"]):
        return None, 0.0, "تم استنفاد الحد الأقصى لاستخدام كود الخصم"
    now = utc_now()
    vf = parse_iso(row["valid_from"])
    vu = parse_iso(row["valid_until"])
    if vf and now < vf:
        return None, 0.0, "كود الخصم لم يبدأ بعد"
    if vu and now > vu:
        return None, 0.0, "كود الخصم منتهي الصلاحية"
    if float(row["min_spend"]) > 0 and amount < float(row["min_spend"]):
        return None, 0.0, f"الحد الأدنى لاستخدام الكوبون هو {int(row['min_spend']):,} {resolved_currency_symbol(conn)}"
    if row["service_type"] != "all" and row["service_type"] != service_type:
        return None, 0.0, "كود الخصم لا ينطبق على هذه الخدمة"

    if row["discount_type"] == "fixed":
        discount = min(float(row["discount_value"]), amount)
    else:
        discount = round((amount * float(row["discount_value"])) / 100.0, 2)
        if row["max_discount"] is not None:
            discount = min(discount, float(row["max_discount"]))
    return dict(row), round(min(discount, amount), 2), None


def ensure_wallet(conn: sqlite3.Connection, user_id: int) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM wallets WHERE user_id = ?", (user_id,)).fetchone()
    if row:
        return dict(row)
    now = utc_now_iso()
    conn.execute(
        "INSERT INTO wallets (user_id, balance, currency, points, is_active, created_at, updated_at) VALUES (?, 0.0, ?, 0, 1, ?, ?)",
        (user_id, resolved_currency(conn), now, now),
    )
    return dict(conn.execute("SELECT * FROM wallets WHERE user_id = ?", (user_id,)).fetchone())


def wallet_credit(
    conn: sqlite3.Connection,
    user_id: int,
    amount: float,
    category: str,
    desc_ar: str,
    desc_en: str,
    reference_id: str | None = None,
    points_delta: int = 0,
) -> dict[str, Any]:
    if amount <= 0:
        raise ValueError("Credit amount must be positive")
    wallet = ensure_wallet(conn, user_id)
    new_balance = round(float(wallet["balance"]) + amount, 2)
    new_points = int(wallet["points"]) + points_delta
    now = utc_now_iso()
    conn.execute(
        "UPDATE wallets SET balance = ?, points = ?, updated_at = ? WHERE id = ?",
        (new_balance, new_points, now, wallet["id"]),
    )
    txn_num = "TXN-" + secrets.token_hex(5).upper()
    cur = conn.execute(
        """
        INSERT INTO wallet_transactions (
            transaction_number, wallet_id, type, category, amount, balance_after,
            currency, reference_id, description_ar, description_en, status, created_at
        ) VALUES (?, ?, 'credit', ?, ?, ?, ?, ?, ?, ?, 'completed', ?)
        """,
        (txn_num, wallet["id"], category, round(amount, 2), new_balance, resolved_currency(conn), reference_id, desc_ar, desc_en, now),
    )
    return dict(conn.execute("SELECT * FROM wallet_transactions WHERE id = ?", (cur.lastrowid,)).fetchone())


def wallet_debit(
    conn: sqlite3.Connection,
    user_id: int,
    amount: float,
    category: str,
    desc_ar: str,
    desc_en: str,
    reference_id: str | None = None,
    allow_negative: bool = False,
) -> dict[str, Any] | None:
    if amount <= 0:
        raise ValueError("Debit amount must be positive")
    wallet = ensure_wallet(conn, user_id)
    current = float(wallet["balance"])
    if not allow_negative and current < amount:
        return None
    new_balance = round(current - amount, 2)
    now = utc_now_iso()
    conn.execute(
        "UPDATE wallets SET balance = ?, updated_at = ? WHERE id = ?",
        (new_balance, now, wallet["id"]),
    )
    txn_num = "TXN-" + secrets.token_hex(5).upper()
    cur = conn.execute(
        """
        INSERT INTO wallet_transactions (
            transaction_number, wallet_id, type, category, amount, balance_after,
            currency, reference_id, description_ar, description_en, status, created_at
        ) VALUES (?, ?, 'debit', ?, ?, ?, ?, ?, ?, ?, 'completed', ?)
        """,
        (txn_num, wallet["id"], category, round(amount, 2), new_balance, resolved_currency(conn), reference_id, desc_ar, desc_en, now),
    )
    return dict(conn.execute("SELECT * FROM wallet_transactions WHERE id = ?", (cur.lastrowid,)).fetchone())


# --- Idempotency for money-moving POSTs -------------------------------------
import json as _json

from .db import write_tx as _write_tx


def idempotency_claim(conn: sqlite3.Connection, user_id: int, endpoint: str, key: str | None) -> dict[str, Any] | None:
    """Claim a key before executing. Returns stored response dict on replay.

    Returns None when the caller should execute (no key, or fresh claim).
    Raises ValueError('in_progress') for a concurrent duplicate.
    """
    if not key:
        return None
    with _write_tx(conn):
        row = conn.execute(
            "SELECT response_json FROM idempotency_keys WHERE user_id = ? AND endpoint = ? AND idem_key = ?",
            (user_id, endpoint, key),
        ).fetchone()
        if row:
            if row["response_json"]:
                return _json.loads(row["response_json"])
            raise ValueError("in_progress")
        conn.execute(
            "INSERT INTO idempotency_keys (user_id, endpoint, idem_key, response_json, created_at) VALUES (?, ?, ?, NULL, ?)",
            (user_id, endpoint, key, utc_now_iso()),
        )
    return None


def idempotency_complete(conn: sqlite3.Connection, user_id: int, endpoint: str, key: str | None, payload: dict[str, Any]) -> None:
    if not key:
        return
    with _write_tx(conn):
        conn.execute(
            "UPDATE idempotency_keys SET response_json = ? WHERE user_id = ? AND endpoint = ? AND idem_key = ?",
            (_json.dumps(payload, ensure_ascii=False), user_id, endpoint, key),
        )


def idempotency_release(conn: sqlite3.Connection, user_id: int, endpoint: str, key: str | None) -> None:
    if not key:
        return
    with _write_tx(conn):
        conn.execute(
            "DELETE FROM idempotency_keys WHERE user_id = ? AND endpoint = ? AND idem_key = ? AND response_json IS NULL",
            (user_id, endpoint, key),
        )


def extract_idempotency_key(body: dict[str, Any], headers: Any) -> str | None:
    raw = body.get("idempotency_key") or (headers.get("Idempotency-Key") if headers else None)
    if raw is None:
        return None
    if not isinstance(raw, str) or not (8 <= len(raw.strip()) <= 128):
        raise ValueError("invalid_idempotency_key")
    return raw.strip()
