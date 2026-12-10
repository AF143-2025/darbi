"""Launch-hardening regression tests (production safety, privacy, money)."""

from __future__ import annotations

import os
import subprocess
import sys
import uuid
from pathlib import Path

import pytest

from helpers import (
    KARRADA_COORDS,
    MANSOUR_COORDS,
    api_request,
    login_admin,
    login_customer,
    register_and_approve_captain,
)

pytestmark = pytest.mark.api
ROOT = Path(__file__).resolve().parent.parent


def test_production_requires_secrets_and_disables_sandbox(tmp_path) -> None:
    env = dict(os.environ)
    env["DARBI_ENV"] = "production"
    env.pop("DARBI_ADMIN_PASSWORD", None)
    env.pop("DARBI_OTP_PEPPER", None)
    proc = subprocess.run(
        [sys.executable, "-c",
         "from darbi_server.db import init_db; init_db(r'%s')" % (tmp_path / "prod.db")],
        cwd=ROOT, env=env, capture_output=True, text=True, timeout=30,
    )
    assert proc.returncode != 0
    assert "DARBI_ADMIN_PASSWORD" in proc.stderr

    env["DARBI_ADMIN_PASSWORD"] = "a-strong-operator-password"
    env["DARBI_OTP_PEPPER"] = "a-long-operator-pepper-value"
    db = tmp_path / "prod2.db"
    proc = subprocess.run(
        [sys.executable, "-c",
         "from darbi_server.db import init_db, connect, get_setting;"
         f"init_db(r'{db}'); c=connect(r'{db}');"
         "print(get_setting(c,'sandbox_otp_enabled'));"
         "print(c.execute(\"SELECT COUNT(*) FROM users WHERE phone='+9647801234567'\").fetchone()[0]);"
         "print(c.execute('SELECT COUNT(*) FROM shops').fetchone()[0])"],
        cwd=ROOT, env=env, capture_output=True, text=True, timeout=30,
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.split() == ["0", "0", "0"]


def test_zero_fare_coupon_trip_settles() -> None:
    admin_token, _ = login_admin()
    code = "FREE" + uuid.uuid4().hex[:6].upper()
    s, b, _ = api_request("POST", "/api/v1/admin/coupons", token=admin_token, json_body={
        "code": code, "discount_type": "percentage", "discount_value": 100,
        "service_type": "taxi", "max_uses": 5,
    })
    assert s in (200, 201), b
    cust_token, _ = login_customer()
    s, b, _ = api_request("POST", "/api/v1/customer/taxi/request-trip", token=cust_token, json_body={
        "vehicle_category_id": 1,
        "pickup_lat": KARRADA_COORDS[0], "pickup_lng": KARRADA_COORDS[1], "pickup_address": "الكرادة",
        "dropoff_lat": MANSOUR_COORDS[0], "dropoff_lng": MANSOUR_COORDS[1], "dropoff_address": "المنصور",
        "payment_method": "wallet", "coupon_code": code, "idempotency_key": str(uuid.uuid4()),
    })
    assert s in (200, 201), b
    assert float(b["data"]["estimated_fare"]) == 0.0
    trip_id = b["data"]["id"]
    cap_token, _, _ = register_and_approve_captain(admin_token, name="كابتن مجاني")
    assert api_request("POST", f"/api/v1/captain/trips/{trip_id}/accept", token=cap_token)[0] == 200
    for st in ("arriving", "arrived", "in_progress", "completed", "payment_confirmed"):
        s, b, _ = api_request("POST", f"/api/v1/captain/trips/{trip_id}/update-status",
                              token=cap_token, json_body={"status": st})
        assert s == 200, (st, b)
    assert b["data"]["status"] == "payment_confirmed"
    assert b["data"]["payment_status"] == "paid"


def test_pending_trip_privacy_and_distance() -> None:
    admin_token, _ = login_admin()
    cust_token, _ = login_customer()
    s, b, _ = api_request("POST", "/api/v1/customer/taxi/request-trip", token=cust_token, json_body={
        "vehicle_category_id": 1,
        "pickup_lat": KARRADA_COORDS[0], "pickup_lng": KARRADA_COORDS[1], "pickup_address": "الكرادة",
        "dropoff_lat": MANSOUR_COORDS[0], "dropoff_lng": MANSOUR_COORDS[1], "dropoff_address": "المنصور",
        "payment_method": "cash", "idempotency_key": str(uuid.uuid4()),
    })
    assert s in (200, 201), b
    trip_id = b["data"]["id"]
    # Captain online in Basra must not see a Baghdad pending trip.
    far_token, _, _ = register_and_approve_captain(
        admin_token, name="كابتن بعيد", lat=30.5085, lng=47.8177)
    s, b, _ = api_request("GET", "/api/v1/captain/trips/pending", token=far_token)
    assert s == 200
    assert all(t["id"] != trip_id for t in b["data"])
    # Nearby captain sees it without the customer phone number.
    near_token, _, _ = register_and_approve_captain(admin_token, name="كابتن قريب")
    s, b, _ = api_request("GET", "/api/v1/captain/trips/pending", token=near_token)
    assert s == 200
    mine = [t for t in b["data"] if t["id"] == trip_id]
    assert mine and mine[0]["customer"]["phone"] is None
    api_request("POST", f"/api/v1/customer/taxi/trips/{trip_id}/cancel",
                token=cust_token, json_body={"reason": "cleanup"})


def test_wallet_hold_refunded_on_cancel_and_topup_idempotent() -> None:
    cust_token, _ = login_customer()
    key = str(uuid.uuid4())
    s1, b1, _ = api_request("POST", "/api/v1/customer/wallet/topup", token=cust_token,
                            json_body={"amount": 50000, "gateway": "zain_cash", "idempotency_key": key})
    s2, b2, _ = api_request("POST", "/api/v1/customer/wallet/topup", token=cust_token,
                            json_body={"amount": 50000, "gateway": "zain_cash", "idempotency_key": key})
    assert s1 == s2 == 200
    assert b1["data"]["balance"] == b2["data"]["balance"] == 50000.0

    s, b, _ = api_request("POST", "/api/v1/customer/taxi/request-trip", token=cust_token, json_body={
        "vehicle_category_id": 1,
        "pickup_lat": KARRADA_COORDS[0], "pickup_lng": KARRADA_COORDS[1], "pickup_address": "الكرادة",
        "dropoff_lat": MANSOUR_COORDS[0], "dropoff_lng": MANSOUR_COORDS[1], "dropoff_address": "المنصور",
        "payment_method": "wallet", "idempotency_key": str(uuid.uuid4()),
    })
    assert s in (200, 201), b
    trip_id = b["data"]["id"]
    _, w, _ = api_request("GET", "/api/v1/customer/wallet", token=cust_token)
    assert float(w["data"]["balance"]) < 50000.0  # estimate held
    s, b, _ = api_request("POST", f"/api/v1/customer/taxi/trips/{trip_id}/cancel",
                          token=cust_token, json_body={"reason": "changed mind"})
    assert s == 200, b
    _, w, _ = api_request("GET", "/api/v1/customer/wallet", token=cust_token)
    assert float(w["data"]["balance"]) == 50000.0  # hold fully refunded


def test_order_cancel_refunds_and_admin_package_flow() -> None:
    admin_token, _ = login_admin()
    cust_token, _ = login_customer()
    api_request("POST", "/api/v1/customer/wallet/topup", token=cust_token,
                json_body={"amount": 100000, "gateway": "zain_cash", "idempotency_key": str(uuid.uuid4())})
    _, shops, _ = api_request("GET", "/api/v1/customer/shops?type=food", token=cust_token)
    shop_id = shops["data"][0]["id"]
    _, details, _ = api_request("GET", f"/api/v1/customer/shops/{shop_id}", token=cust_token)
    product = details["data"]["categories"][0]["products"][0]
    s, b, _ = api_request("POST", "/api/v1/customer/orders/place", token=cust_token, json_body={
        "shop_id": shop_id, "delivery_lat": KARRADA_COORDS[0], "delivery_lng": KARRADA_COORDS[1],
        "delivery_address": "الكرادة", "payment_method": "wallet",
        "items": [{"product_id": product["id"], "quantity": 1}],
        "idempotency_key": str(uuid.uuid4()),
    })
    assert s in (200, 201), b
    order_id = b["data"]["order_id"]
    _, w1, _ = api_request("GET", "/api/v1/customer/wallet", token=cust_token)
    s, b, _ = api_request("POST", f"/api/v1/customer/orders/{order_id}/cancel", token=cust_token, json_body={})
    assert s == 200 and float(b["data"]["refund_amount"]) > 0
    _, w2, _ = api_request("GET", "/api/v1/customer/wallet", token=cust_token)
    assert float(w2["data"]["balance"]) > float(w1["data"]["balance"])

    s, b, _ = api_request("POST", "/api/v1/customer/delivery/request", token=cust_token, json_body={
        "pickup_lat": KARRADA_COORDS[0], "pickup_lng": KARRADA_COORDS[1], "pickup_address": "الكرادة",
        "dropoff_lat": MANSOUR_COORDS[0], "dropoff_lng": MANSOUR_COORDS[1], "dropoff_address": "المنصور",
        "sender_name": "مرسل", "sender_phone": "07701234567",
        "recipient_name": "مستلم", "recipient_phone": "07801234567",
        "package_type": "small_box", "payment_method": "wallet",
    })
    assert s in (200, 201), b
    pkg_id = b["data"]["package_id"]
    _, cap_id, _ = register_and_approve_captain(admin_token, name="كابتن طرود")
    for st, extra in (("assigned", {"captain_id": cap_id}), ("picked_up", {}),
                      ("in_transit", {}), ("delivered", {})):
        s, b, _ = api_request("POST", f"/api/v1/admin/packages/{pkg_id}/status",
                              token=admin_token, json_body={"status": st, **extra})
        assert s == 200, (st, b)
    assert b["data"]["status"] == "delivered"
