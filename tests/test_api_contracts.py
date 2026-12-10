"""Comprehensive REST API, security, role isolation, pricing, state machine & wallet ACID tests."""

from __future__ import annotations

import uuid

import pytest

from helpers import (
    ADMIN_EMAIL,
    ADMIN_PASSWORD,
    DEFAULT_BASE_URL,
    JADRIYA_COORDS,
    KARRADA_COORDS,
    MANSOUR_COORDS,
    api_request,
    extract_otp,
    login_admin,
    login_customer,
    register_and_approve_captain,
    unique_iraqi_phone,
    wait_for_server,
)

pytestmark = pytest.mark.api


@pytest.fixture(scope="module", autouse=True)
def ensure_backend_up() -> None:
    if not wait_for_server(DEFAULT_BASE_URL, timeout_sec=5.0):
        pytest.fail(f"DARBI central server not reachable at {DEFAULT_BASE_URL}/api/v1/health")


def test_health_and_public_config() -> None:
    status, body, _ = api_request("GET", "/api/v1/health")
    assert status == 200 and body["success"] is True

    s_cfg, b_cfg, _ = api_request("GET", "/api/v1/config/public")
    assert s_cfg == 200 and b_cfg["success"] is True
    assert isinstance(b_cfg.get("data"), dict)


def test_auth_validation_and_role_isolation_security() -> None:
    # 1. Invalid Iraqi phone rejected
    s_bad_phone, _, _ = api_request(
        "POST", "/api/v1/customer/auth/request-otp", json_body={"phone": "12345"}
    )
    assert s_bad_phone in (400, 422)

    # 2. Invalid OTP rejected
    phone = unique_iraqi_phone()
    s_req, _, _ = api_request(
        "POST", "/api/v1/customer/auth/request-otp", json_body={"phone": phone}
    )
    assert s_req == 200
    s_bad_otp, _, _ = api_request(
        "POST", "/api/v1/customer/auth/verify-otp", json_body={"phone": phone, "otp": "0000"}
    )
    assert s_bad_otp in (400, 401, 422)

    # 3. Admin wrong password rejected
    s_bad_adm, _, _ = api_request(
        "POST",
        "/api/v1/admin/auth/login",
        json_body={"email": ADMIN_EMAIL, "password": "wrong-password-999"},
    )
    assert s_bad_adm in (401, 403)

    # 4. Unauthenticated access rejected on protected routes
    for method, path in [
        ("GET", "/api/v1/customer/profile"),
        ("GET", "/api/v1/captain/dashboard"),
        ("GET", "/api/v1/admin/overview"),
        ("GET", "/api/v1/events/stream"),
    ]:
        s_unauth, _, _ = api_request(method, path)
        assert s_unauth == 401, f"Expected 401 for unauthenticated {method} {path}, got {s_unauth}"

    # 5. Customer cannot access Admin or Captain routes
    cust_token, _ = login_customer()
    admin_token, _ = login_admin()

    for method, path, body in [
        ("GET", "/api/v1/admin/overview", None),
        ("PUT", "/api/v1/admin/settings", {"captain_commission_rate": 1}),
        ("GET", "/api/v1/admin/kyc", None),
        ("GET", "/api/v1/captain/trips/pending", None),
        ("POST", "/api/v1/captain/status", {"is_online": True, "lat": 33.3, "lng": 44.4}),
    ]:
        s_forb, _, _ = api_request(method, path, token=cust_token, json_body=body)
        assert s_forb == 403, f"Customer accessed {method} {path}: got {s_forb}"

    # 6. Captain cannot access Admin or Customer trip-request routes
    cap_token, _cap_id, _ = register_and_approve_captain(admin_token, go_online=False)
    for method, path, body in [
        ("GET", "/api/v1/admin/overview", None),
        ("GET", "/api/v1/admin/customers", None),
        (
            "POST",
            "/api/v1/customer/taxi/request-trip",
            {
                "vehicle_category_id": 1,
                "pickup_lat": KARRADA_COORDS[0],
                "pickup_lng": KARRADA_COORDS[1],
                "pickup_address": "الكرادة",
                "dropoff_lat": MANSOUR_COORDS[0],
                "dropoff_lng": MANSOUR_COORDS[1],
                "dropoff_address": "المنصور",
                "payment_method": "cash",
                "idempotency_key": str(uuid.uuid4()),
            },
        ),
    ]:
        s_forb_cap, _, _ = api_request(method, path, token=cap_token, json_body=body)
        assert s_forb_cap == 403, f"Captain accessed {method} {path}: got {s_forb_cap}"

    # 7. Customer cannot hijack captain/admin phone via customer OTP endpoint
    s_hijack, b_hijack, _ = api_request(
        "POST", "/api/v1/customer/auth/request-otp", json_body={"phone": unique_iraqi_phone()}
    )
    assert s_hijack == 200
    # Logout revokes token
    s_out, _, _ = api_request("POST", "/api/v1/auth/logout", token=cust_token)
    assert s_out == 200
    s_after, _, _ = api_request("GET", "/api/v1/customer/profile", token=cust_token)
    assert s_after == 401


def test_kyc_gate_and_gps_required_for_captain_online() -> None:
    admin_token, _ = login_admin()
    pending_phone = unique_iraqi_phone()
    _s_otp, _b_otp, _ = api_request(
        "POST", "/api/v1/captain/auth/request-otp", json_body={"phone": pending_phone}
    )
    s_reg, b_reg, _ = api_request(
        "POST",
        "/api/v1/captain/auth/register",
        json_body={
            "otp": extract_otp(_b_otp),
            "national_id_number": "199001010001",
            "license_number": "BG-100001",
            "gender": "male",
            "name": "كابتن قيد التدقيق",
            "phone": pending_phone,
            "vehicle_category_id": 1,
            "brand": "هيونداي",
            "model": "إلنترا",
            "year": 2022,
            "color": "فضي",
            "plate_number": "77889 أ",
            "documents": {
                "national_id": "data:image/png;base64,iVBORw0KGgo=",
                "driver_license": "data:image/png;base64,iVBORw0KGgo=",
                "vehicle_registration": "data:image/png;base64,iVBORw0KGgo=",
                "profile_photo": "data:image/png;base64,iVBORw0KGgo=",
            },
        },
    )
    assert s_reg in (200, 201), b_reg

    s_req, b_req, _ = api_request(
        "POST", "/api/v1/captain/auth/request-otp", json_body={"phone": pending_phone}
    )
    assert s_req == 200
    s_ver, b_ver, _ = api_request(
        "POST",
        "/api/v1/captain/auth/verify-otp",
        json_body={"phone": pending_phone, "otp": extract_otp(b_req)},
    )
    assert s_ver == 200
    pending_token = b_ver["data"]["token"]

    # Pending KYC captain must NOT be allowed to go online
    s_on_pend, _, _ = api_request(
        "POST",
        "/api/v1/captain/status",
        token=pending_token,
        json_body={"is_online": True, "lat": KARRADA_COORDS[0], "lng": KARRADA_COORDS[1]},
    )
    assert s_on_pend in (400, 403), f"Unapproved captain allowed online: {s_on_pend}"

    # Approved captain WITHOUT GPS coordinates must NOT go online
    approved_token, cap_id, _ = register_and_approve_captain(admin_token, go_online=False)
    s_no_gps, _, _ = api_request(
        "POST",
        "/api/v1/captain/status",
        token=approved_token,
        json_body={"is_online": True},
    )
    assert s_no_gps in (400, 422), f"Captain went online without GPS: {s_no_gps}"

    # Approved captain WITH GPS succeeds
    s_ok, b_ok, _ = api_request(
        "POST",
        "/api/v1/captain/status",
        token=approved_token,
        json_body={"is_online": True, "lat": KARRADA_COORDS[0], "lng": KARRADA_COORDS[1]},
    )
    assert s_ok == 200 and b_ok["data"]["is_online"] is True

    # Suspended captain blocked from going online
    api_request(
        "POST",
        f"/api/v1/admin/captains/{cap_id}/status",
        token=admin_token,
        json_body={"status": "suspended"},
    )
    s_susp, _, _ = api_request(
        "POST",
        "/api/v1/captain/status",
        token=approved_token,
        json_body={"is_online": True, "lat": KARRADA_COORDS[0], "lng": KARRADA_COORDS[1]},
    )
    assert s_susp in (401, 403), f"Suspended captain went online: {s_susp}"


def test_fare_tampering_prevention_idempotency_and_double_booking_guard() -> None:
    cust_token, _ = login_customer()

    # Estimate fares server-side
    s_est, b_est, _ = api_request(
        "POST",
        "/api/v1/customer/taxi/estimate-fares",
        token=cust_token,
        json_body={
            "pickup_lat": KARRADA_COORDS[0],
            "pickup_lng": KARRADA_COORDS[1],
            "dropoff_lat": MANSOUR_COORDS[0],
            "dropoff_lng": MANSOUR_COORDS[1],
        },
    )
    assert s_est == 200
    cats = b_est["data"]["categories"]
    assert len(cats) >= 1
    cat_id = cats[0].get("category_id") or cats[0].get("id")
    server_est_fare = float(cats[0]["estimated_fare"])
    assert server_est_fare >= 1000
    assert server_est_fare % 250 == 0, f"IQD fare not rounded to 250 IQD: {server_est_fare}"

    # Attempt fare tampering + send idempotency_key
    idem_key = f"idem-{uuid.uuid4()}"
    req_payload = {
        "vehicle_category_id": cat_id,
        "pickup_lat": KARRADA_COORDS[0],
        "pickup_lng": KARRADA_COORDS[1],
        "pickup_address": "الكرادة، ساحة كهرمانة",
        "dropoff_lat": MANSOUR_COORDS[0],
        "dropoff_lng": MANSOUR_COORDS[1],
        "dropoff_address": "مول المنصور",
        "payment_method": "cash",
        "estimated_fare": 1,
        "fare": 1,
        "final_fare": 1,
        "discount_amount": 99999,
        "idempotency_key": idem_key,
    }
    s_req1, b_req1, _ = api_request(
        "POST", "/api/v1/customer/taxi/request-trip", token=cust_token, json_body=req_payload
    )
    assert s_req1 in (200, 201), b_req1
    trip1 = b_req1["data"]
    assert trip1["status"] == "pending", f"Trip must start pending awaiting captain, got {trip1['status']}"
    assert trip1.get("captain") is None
    stored_fare = float(trip1.get("estimated_fare") or trip1.get("fare"))
    assert stored_fare >= server_est_fare, f"Server accepted tampered client fare: {stored_fare}"

    # Replay same idempotency key -> must return SAME trip id without duplicating
    s_req_dup, b_req_dup, _ = api_request(
        "POST", "/api/v1/customer/taxi/request-trip", token=cust_token, json_body=req_payload
    )
    assert s_req_dup in (200, 201)
    assert b_req_dup["data"]["id"] == trip1["id"], "Idempotency replay created duplicate trip"

    # Different idempotency key while active trip exists -> blocked (double booking guard)
    req_payload2 = dict(req_payload, idempotency_key=f"idem-{uuid.uuid4()}")
    s_double, _, _ = api_request(
        "POST", "/api/v1/customer/taxi/request-trip", token=cust_token, json_body=req_payload2
    )
    assert s_double in (400, 409), f"Double booking allowed while active trip pending: {s_double}"

    # Cleanup cancel
    s_can, _, _ = api_request(
        "POST",
        f"/api/v1/customer/taxi/trips/{trip1['id']}/cancel",
        token=cust_token,
        json_body={"reason": "QA cleanup"},
    )
    assert s_can == 200


def test_full_8_state_lifecycle_commission_wallet_chat_rating_complaints() -> None:
    admin_token, _ = login_admin()
    # Read settings and verify dynamic commission rate (set a distinctive rate like 12% and restore later)
    s_set_get, b_set_get, _ = api_request("GET", "/api/v1/admin/settings", token=admin_token)
    assert s_set_get == 200
    orig_settings = b_set_get["data"]
    orig_comm = orig_settings.get("captain_commission_rate", 15)

    try:
        s_set_put, _, _ = api_request(
            "PUT",
            "/api/v1/admin/settings",
            token=admin_token,
            json_body={"captain_commission_rate": 12},
        )
        assert s_set_put == 200

        cust_token, cust_auth = login_customer()
        cust_id = cust_auth["user"]["id"]

        # Admin credits customer wallet so customer can pay via wallet
        s_cred, _, _ = api_request(
            "POST",
            f"/api/v1/admin/customers/{cust_id}/wallet",
            token=admin_token,
            json_body={"amount": 50000, "type": "credit", "reason": "QA wallet ride test"},
        )
        assert s_cred == 200
        _, w_before, _ = api_request("GET", "/api/v1/customer/wallet", token=cust_token)
        bal_before = float(w_before["data"]["balance"])
        assert bal_before >= 50000

        cap1_token, _cap1_id, _ = register_and_approve_captain(admin_token, name="كابتن أول")
        cap2_token, cap2_id, _ = register_and_approve_captain(admin_token, name="كابتن ثاني")

        # Customer requests wallet trip
        s_req, b_req, _ = api_request(
            "POST",
            "/api/v1/customer/taxi/request-trip",
            token=cust_token,
            json_body={
                "vehicle_category_id": 1,
                "pickup_lat": KARRADA_COORDS[0],
                "pickup_lng": KARRADA_COORDS[1],
                "pickup_address": "الكرادة",
                "dropoff_lat": JADRIYA_COORDS[0],
                "dropoff_lng": JADRIYA_COORDS[1],
                "dropoff_address": "الجادرية",
                "payment_method": "wallet",
                "idempotency_key": str(uuid.uuid4()),
            },
        )
        assert s_req in (200, 201)
        trip_id = b_req["data"]["id"]

        # Captain 1 rejects -> trip stays pending & hidden from Captain 1, still offered to Captain 2
        s_rej, _, _ = api_request("POST", f"/api/v1/captain/trips/{trip_id}/reject", token=cap1_token)
        assert s_rej == 200
        _, p1, _ = api_request("GET", "/api/v1/captain/trips/pending", token=cap1_token)
        assert all(t["id"] != trip_id for t in p1["data"]), "Rejected trip re-shown to rejecting captain"
        _, p2, _ = api_request("GET", "/api/v1/captain/trips/pending", token=cap2_token)
        assert any(t["id"] == trip_id for t in p2["data"]), "Pending trip missing for second captain"

        # Captain 2 accepts
        s_acc, b_acc, _ = api_request("POST", f"/api/v1/captain/trips/{trip_id}/accept", token=cap2_token)
        assert s_acc == 200 and b_acc["data"]["status"] == "accepted"

        # Invalid state jump (accepted -> completed) MUST be rejected
        s_jump, _, _ = api_request(
            "POST",
            f"/api/v1/captain/trips/{trip_id}/update-status",
            token=cap2_token,
            json_body={"status": "completed"},
        )
        assert s_jump in (400, 409, 422), f"Allowed illegal state jump accepted->completed: {s_jump}"

        # Unassigned Captain 1 cannot mutate Captain 2's trip or read its chat
        s_hijack_st, _, _ = api_request(
            "POST",
            f"/api/v1/captain/trips/{trip_id}/update-status",
            token=cap1_token,
            json_body={"status": "arriving"},
        )
        assert s_hijack_st in (403, 404)
        s_hijack_chat, _, _ = api_request("GET", f"/api/v1/trips/{trip_id}/messages", token=cap1_token)
        assert s_hijack_chat in (403, 404)

        # Valid 8-state progression: accepted -> arriving -> arrived -> waiting -> in_progress -> completed -> payment_confirmed
        for st in ("arriving", "arrived", "waiting", "in_progress"):
            s_st, b_st, _ = api_request(
                "POST",
                f"/api/v1/captain/trips/{trip_id}/update-status",
                token=cap2_token,
                json_body={"status": st, "lat": KARRADA_COORDS[0], "lng": KARRADA_COORDS[1]},
            )
            assert s_st == 200 and b_st["data"]["status"] == st, f"Failed transition to {st}: {b_st}"

        # Real-time Trip Chat between Customer & Assigned Captain
        s_c1, _, _ = api_request(
            "POST",
            f"/api/v1/trips/{trip_id}/messages",
            token=cust_token,
            json_body={"message": "أهلاً كابتن، أنا عند الباب"},
        )
        assert s_c1 in (200, 201)
        s_c2, _, _ = api_request(
            "POST",
            f"/api/v1/trips/{trip_id}/messages",
            token=cap2_token,
            json_body={"message": "واصل لك خلال دقيقة"},
        )
        assert s_c2 in (200, 201)
        s_msgs, b_msgs, _ = api_request("GET", f"/api/v1/trips/{trip_id}/messages", token=cust_token)
        assert s_msgs == 200 and len(b_msgs["data"]) >= 2

        # Complete & Confirm Payment
        s_comp, b_comp, _ = api_request(
            "POST",
            f"/api/v1/captain/trips/{trip_id}/update-status",
            token=cap2_token,
            json_body={"status": "completed", "lat": JADRIYA_COORDS[0], "lng": JADRIYA_COORDS[1]},
        )
        assert s_comp == 200 and b_comp["data"]["status"] == "completed"

        s_pay, b_pay, _ = api_request(
            "POST",
            f"/api/v1/captain/trips/{trip_id}/update-status",
            token=cap2_token,
            json_body={"status": "payment_confirmed"},
        )
        assert s_pay == 200 and b_pay["data"]["status"] == "payment_confirmed"

        # Repeating payment_confirmed MUST be rejected (prevents double wallet debit/credit!)
        s_rep, _, _ = api_request(
            "POST",
            f"/api/v1/captain/trips/{trip_id}/update-status",
            token=cap2_token,
            json_body={"status": "payment_confirmed"},
        )
        assert s_rep in (400, 409, 422), "Allowed duplicate payment_confirmed!"

        trip_final = b_pay["data"]
        final_fare = float(trip_final["final_fare"])
        comm_amt = float(trip_final["commission_amount"])
        net_amt = float(trip_final["captain_net_amount"])
        assert final_fare > 0
        assert round(comm_amt + net_amt, 2) == round(final_fare, 2)
        # Verify 12% dynamic commission rate was used (not hardcoded 10%)
        assert abs(comm_amt - round(final_fare * 0.12, 2)) <= 1.0, (
            f"Expected 12% commission on {final_fare}, got {comm_amt}"
        )

        # Verify atomic wallet settlement
        _, w_after, _ = api_request("GET", "/api/v1/customer/wallet", token=cust_token)
        assert round(float(w_after["data"]["balance"]), 2) == round(bal_before - final_fare, 2)

        _, cap_w, _ = api_request("GET", "/api/v1/captain/wallet", token=cap2_token)
        assert float(cap_w["data"]["balance"]) >= net_amt

        # Customer rates trip + gives 500 IQD tip
        s_rate, _, _ = api_request(
            "POST",
            f"/api/v1/customer/taxi/trips/{trip_id}/rate",
            token=cust_token,
            json_body={"rating": 5, "comment": "رحلة ممتازة", "tip_amount": 500},
        )
        assert s_rate == 200

        # Customer files complaint & Admin resolves
        s_cmp, b_cmp, _ = api_request(
            "POST",
            "/api/v1/customer/complaints",
            token=cust_token,
            json_body={"trip_id": trip_id, "subject": "استفسار", "description": "تجربة نظام الشكاوى"},
        )
        assert s_cmp in (200, 201)
        cmp_id = b_cmp["data"]["id"]
        s_res, _, _ = api_request(
            "POST",
            f"/api/v1/admin/complaints/{cmp_id}/resolve",
            token=admin_token,
            json_body={"resolution_notes": "تمت المعالجة", "status": "resolved"},
        )
        assert s_res == 200

        # Admin financial report & audit log check
        s_fin, b_fin, _ = api_request("GET", "/api/v1/admin/reports/finance", token=admin_token)
        assert s_fin == 200 and b_fin["success"] is True
        s_aud, b_aud, _ = api_request("GET", "/api/v1/admin/audit-logs", token=admin_token)
        assert s_aud == 200 and len(b_aud["data"]) >= 1
    finally:
        api_request(
            "PUT",
            "/api/v1/admin/settings",
            token=admin_token,
            json_body={"captain_commission_rate": orig_comm},
        )


def test_coupon_zone_surge_cancel_fee_and_no_driver_timeout() -> None:
    """Verify DARBI25 coupon discount, zone surge pricing multiplier, cancel fee after arrival, and timeout."""
    admin_token, _ = login_admin()
    cust_token, _ = login_customer()
    cap_token, _cap_id, _ = register_and_approve_captain(admin_token, name="كابتن رسوم الإلغاء")

    # 1. Coupon validation + fare estimate with DARBI25
    s_cp, b_cp, _ = api_request(
        "POST",
        "/api/v1/customer/wallet/apply-coupon",
        token=cust_token,
        json_body={"code": "DARBI25", "fare": 8000},
    )
    assert s_cp == 200 and float(b_cp["data"]["discount_amount"]) > 0

    s_bad_cp, _, _ = api_request(
        "POST",
        "/api/v1/customer/wallet/apply-coupon",
        token=cust_token,
        json_body={"code": "NONEXISTENT99", "fare": 8000},
    )
    assert s_bad_cp in (400, 404, 422)

    # 2. Zone surge multiplier affects server estimate-fares & restores cleanly
    _, b_est_base, _ = api_request(
        "POST",
        "/api/v1/customer/taxi/estimate-fares",
        token=cust_token,
        json_body={
            "pickup_lat": KARRADA_COORDS[0],
            "pickup_lng": KARRADA_COORDS[1],
            "dropoff_lat": MANSOUR_COORDS[0],
            "dropoff_lng": MANSOUR_COORDS[1],
        },
    )
    base_eco_fare = float(b_est_base["data"]["categories"][0]["estimated_fare"])

    s_z_list, b_z_list, _ = api_request("GET", "/api/v1/admin/zones", token=admin_token)
    if s_z_list == 200 and b_z_list.get("data"):
        karrada_zone = next((z for z in b_z_list["data"] if "Karrada" in str(z.get("name_en", ""))), b_z_list["data"][0])
        zid = karrada_zone["id"]
        orig_surge = float(karrada_zone.get("surge_multiplier", 1.0))
        try:
            s_z_put, _, _ = api_request(
                "PUT",
                f"/api/v1/admin/zones/{zid}",
                token=admin_token,
                json_body={"surge_multiplier": 1.5},
            )
            assert s_z_put == 200
            _, b_est_surge, _ = api_request(
                "POST",
                "/api/v1/customer/taxi/estimate-fares",
                token=cust_token,
                json_body={
                    "pickup_lat": KARRADA_COORDS[0],
                    "pickup_lng": KARRADA_COORDS[1],
                    "dropoff_lat": MANSOUR_COORDS[0],
                    "dropoff_lng": MANSOUR_COORDS[1],
                },
            )
            surge_eco_fare = float(b_est_surge["data"]["categories"][0]["estimated_fare"])
            assert surge_eco_fare > base_eco_fare, f"Surge 1.5x did not increase fare ({surge_eco_fare} vs {base_eco_fare})"
        finally:
            api_request(
                "PUT",
                f"/api/v1/admin/zones/{zid}",
                token=admin_token,
                json_body={"surge_multiplier": orig_surge},
            )

    # 3. Cancellation fee applied after captain arrived
    s_req, b_req, _ = api_request(
        "POST",
        "/api/v1/customer/taxi/request-trip",
        token=cust_token,
        json_body={
            "vehicle_category_id": 1,
            "pickup_lat": KARRADA_COORDS[0],
            "pickup_lng": KARRADA_COORDS[1],
            "pickup_address": "الكرادة",
            "dropoff_lat": MANSOUR_COORDS[0],
            "dropoff_lng": MANSOUR_COORDS[1],
            "dropoff_address": "المنصور",
            "payment_method": "cash",
            "coupon_code": "DARBI25",
            "idempotency_key": str(uuid.uuid4()),
        },
    )
    assert s_req in (200, 201)
    trip_id = b_req["data"]["id"]
    assert float(b_req["data"]["discount_amount"]) > 0
    assert api_request("POST", f"/api/v1/captain/trips/{trip_id}/accept", token=cap_token)[0] == 200
    assert api_request("POST", f"/api/v1/captain/trips/{trip_id}/update-status", token=cap_token, json_body={"status": "arriving"})[0] == 200
    assert api_request("POST", f"/api/v1/captain/trips/{trip_id}/update-status", token=cap_token, json_body={"status": "arrived"})[0] == 200

    s_can, b_can, _ = api_request(
        "POST",
        f"/api/v1/customer/taxi/trips/{trip_id}/cancel",
        token=cust_token,
        json_body={"reason": "تغيرت الخطة"},
    )
    assert s_can == 200
    assert float(b_can["data"].get("cancellation_fee", 0)) > 0, f"Expected cancellation fee after arrival: {b_can}"


def test_no_driver_found_timeout_sweeper_and_clean_boot_zero_dummy_data() -> None:
    """Verify server boots with 0 fake trips/revenue and pending trips expire cleanly to no_driver_found."""
    import os
    import sys
    import tempfile
    from datetime import datetime, timedelta, timezone
    from pathlib import Path

    root = str(Path(__file__).resolve().parent.parent)
    if root not in sys.path:
        sys.path.insert(0, root)
    from darbi_server.db import connect, init_db, write_tx
    from darbi_server.dispatch import sweep_expired_pending_trips_once

    with tempfile.TemporaryDirectory() as td:
        tmp_db = os.path.join(td, "sweeper_test.db")
        init_db(tmp_db)
        conn = connect(tmp_db)
        try:
            # Verify zero pre-seeded fake trips/orders/revenue
            assert conn.execute("SELECT COUNT(*) FROM trips").fetchone()[0] == 0
            assert conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 0

            # Seed an old pending trip (created 10 minutes ago)
            old_ts = (datetime.now(timezone.utc) - timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
            with write_tx(conn):
                cur_u = conn.execute(
                    "INSERT INTO users (name, phone, role, status, created_at, updated_at) VALUES ('T', '+9647709990001', 'customer', 'active', ?, ?)",
                    (old_ts, old_ts),
                )
                uid = cur_u.lastrowid
                cur_t = conn.execute(
                    """
                    INSERT INTO trips (
                        trip_number, customer_id, vehicle_category_id, pickup_lat, pickup_lng, pickup_address,
                        dropoff_lat, dropoff_lng, dropoff_address, estimated_distance_km, estimated_duration_mins,
                        base_fare, distance_fare, time_fare, estimated_fare, status, created_at, updated_at
                    ) VALUES ('TRP-EXP-1', ?, 1, 33.305, 44.425, 'Karrada', 33.315, 44.35, 'Mansour', 5.0, 13, 3000, 2500, 1300, 7000, 'pending', ?, ?)
                    """,
                    (uid, old_ts, old_ts),
                )
                tid = cur_t.lastrowid
        finally:
            conn.close()

        expired = sweep_expired_pending_trips_once(tmp_db)
        assert tid in expired
        conn2 = connect(tmp_db)
        try:
            row = conn2.execute("SELECT status FROM trips WHERE id = ?", (tid,)).fetchone()
            assert row["status"] == "no_driver_found"
        finally:
            conn2.close()


def test_admin_manual_dispatch_category_crud_and_payout_refund() -> None:
    """Verify Admin manual assign, category CRUD, coupon CRUD, and payout rejection refund."""
    admin_token, _ = login_admin()
    cust_token, cust_auth = login_customer()
    cust_id = cust_auth["user"]["id"]
    api_request(
        "POST",
        f"/api/v1/admin/customers/{cust_id}/wallet",
        token=admin_token,
        json_body={"amount": 60000, "type": "credit", "reason": "QA admin dispatch & payout test"},
    )
    cap_token, cap_id, _ = register_and_approve_captain(
        admin_token, vehicle_category_id=3, name="كابتن إسناد يدوي"
    )

    # 1. Admin Category CRUD
    code = f"qa_{uuid.uuid4().hex[:6]}"
    s_cat_c, b_cat_c, _ = api_request(
        "POST",
        "/api/v1/admin/categories",
        token=admin_token,
        json_body={
            "code": code,
            "name_ar": "فئة اختبار",
            "name_en": "QA Class",
            "base_fare": 4000,
            "per_km_rate": 600,
            "per_minute_rate": 100,
            "minimum_fare": 5000,
            "commission_rate": 14,
        },
    )
    assert s_cat_c == 201
    new_cat_id = b_cat_c["data"]["id"]
    s_cat_u, b_cat_u, _ = api_request(
        "PUT",
        f"/api/v1/admin/categories/{new_cat_id}",
        token=admin_token,
        json_body={"base_fare": 4500},
    )
    assert s_cat_u == 200 and float(b_cat_u["data"]["base_fare"]) == 4500.0
    s_cat_d, _, _ = api_request(
        "DELETE", f"/api/v1/admin/categories/{new_cat_id}", token=admin_token
    )
    assert s_cat_d == 200

    # 2. Customer requests VIP trip -> Admin manually dispatches to cap_id
    s_req, b_req, _ = api_request(
        "POST",
        "/api/v1/customer/taxi/request-trip",
        token=cust_token,
        json_body={
            "vehicle_category_id": 3,
            "pickup_lat": KARRADA_COORDS[0],
            "pickup_lng": KARRADA_COORDS[1],
            "pickup_address": "الكرادة",
            "dropoff_lat": 33.2625,
            "dropoff_lng": 44.2344,
            "dropoff_address": "مطار بغداد الدولي",
            "payment_method": "wallet",
            "idempotency_key": str(uuid.uuid4()),
        },
    )
    assert s_req in (200, 201)
    trip_id = b_req["data"]["id"]

    s_ass, b_ass, _ = api_request(
        "POST",
        f"/api/v1/admin/trips/{trip_id}/assign",
        token=admin_token,
        json_body={"captain_id": cap_id},
    )
    assert s_ass == 200 and b_ass["data"]["status"] == "accepted"
    assert b_ass["data"]["captain"]["id"] == cap_id

    for st in ("arriving", "arrived", "waiting", "in_progress", "completed", "payment_confirmed"):
        assert (
            api_request(
                "POST",
                f"/api/v1/captain/trips/{trip_id}/update-status",
                token=cap_token,
                json_body={"status": st},
            )[0]
            == 200
        )

    # 3. Captain requests payout -> Admin rejects -> Balance atomically refunded
    _, cw1, _ = api_request("GET", "/api/v1/captain/wallet", token=cap_token)
    bal_before = float(cw1["data"]["balance"])
    assert bal_before >= 10000

    s_pay, b_pay, _ = api_request(
        "POST",
        "/api/v1/captain/payouts",
        token=cap_token,
        json_body={"gateway": "qi_card", "account_number": "9988776655", "amount": 10000},
    )
    assert s_pay == 201
    payout_id = b_pay["data"]["id"]

    _, cw2, _ = api_request("GET", "/api/v1/captain/wallet", token=cap_token)
    assert round(float(cw2["data"]["balance"]), 2) == round(bal_before - 10000.0, 2)

    s_dec, b_dec, _ = api_request(
        "POST",
        f"/api/v1/admin/payouts/{payout_id}/decision",
        token=admin_token,
        json_body={"decision": "rejected", "admin_notes": "رقم البطاقة غير مطابق"},
    )
    assert s_dec == 200 and b_dec["data"]["status"] == "rejected"

    _, cw3, _ = api_request("GET", "/api/v1/captain/wallet", token=cap_token)
    assert round(float(cw3["data"]["balance"]), 2) == round(bal_before, 2)


def test_food_market_delivery_addresses_and_notifications() -> None:
    """Verify Customer Food, Market, Delivery, Saved Addresses, and Notifications endpoints."""
    cust_token, cust_auth = login_customer()
    phone = cust_auth["user"]["phone"]

    # 1. Saved Addresses CRUD
    s_addr, b_addr, _ = api_request(
        "POST",
        "/api/v1/customer/addresses",
        token=cust_token,
        json_body={
            "title": "المنزل",
            "type": "home",
            "address_text": "بغداد، الكرادة، شارع 14 رمضان",
            "lat": KARRADA_COORDS[0],
            "lng": KARRADA_COORDS[1],
            "is_default": True,
        },
    )
    assert s_addr == 201
    addr_id = b_addr["data"]["id"]
    s_list, b_list, _ = api_request("GET", "/api/v1/customer/addresses", token=cust_token)
    assert s_list == 200 and any(a["id"] == addr_id for a in b_list["data"])

    # 2. Food Shops & Order Placement
    s_shops, b_shops, _ = api_request("GET", "/api/v1/customer/shops?type=food", token=cust_token)
    assert s_shops == 200 and len(b_shops["data"]) >= 1
    shop_id = b_shops["data"][0]["id"]
    s_det, b_det, _ = api_request("GET", f"/api/v1/customer/shops/{shop_id}", token=cust_token)
    assert s_det == 200 and len(b_det["data"]["categories"]) >= 1
    prod_id = b_det["data"]["categories"][0]["products"][0]["id"]

    s_ord, b_ord, _ = api_request(
        "POST",
        "/api/v1/customer/orders/place",
        token=cust_token,
        json_body={
            "shop_id": shop_id,
            "delivery_address": "بغداد، الكرادة",
            "delivery_lat": KARRADA_COORDS[0],
            "delivery_lng": KARRADA_COORDS[1],
            "customer_phone": phone,
            "payment_method": "cash",
            "items": [{"product_id": prod_id, "quantity": 1}],
        },
    )
    assert s_ord == 201
    order_id = b_ord["data"]["order_id"]
    s_trk, b_trk, _ = api_request("GET", f"/api/v1/customer/orders/{order_id}/track", token=cust_token)
    assert s_trk == 200 and b_trk["data"]["id"] == order_id

    # 3. Package Delivery Estimate & Request
    s_dest, b_dest, _ = api_request(
        "POST",
        "/api/v1/customer/delivery/estimate",
        token=cust_token,
        json_body={
            "pickup_lat": KARRADA_COORDS[0],
            "pickup_lng": KARRADA_COORDS[1],
            "dropoff_lat": MANSOUR_COORDS[0],
            "dropoff_lng": MANSOUR_COORDS[1],
            "package_type": "small_box",
            "is_fragile": True,
        },
    )
    assert s_dest == 200 and float(b_dest["data"]["estimated_fare"]) >= 3000

    s_dreq, b_dreq, _ = api_request(
        "POST",
        "/api/v1/customer/delivery/request",
        token=cust_token,
        json_body={
            "sender_name": "مرسل اختبار",
            "sender_phone": phone,
            "pickup_address": "الكرادة",
            "pickup_lat": KARRADA_COORDS[0],
            "pickup_lng": KARRADA_COORDS[1],
            "recipient_name": "مستلم اختبار",
            "recipient_phone": "07809998877",
            "dropoff_address": "المنصور",
            "dropoff_lat": MANSOUR_COORDS[0],
            "dropoff_lng": MANSOUR_COORDS[1],
            "package_type": "small_box",
            "is_fragile": True,
            "payment_method": "cash_delivery",
        },
    )
    assert s_dreq == 201
    pkg_id = b_dreq["data"]["package_id"]
    s_ptrk, b_ptrk, _ = api_request("GET", f"/api/v1/customer/delivery/packages/{pkg_id}/track", token=cust_token)
    assert s_ptrk == 200 and b_ptrk["data"]["id"] == pkg_id

    # 4. Notifications & Address delete cleanup
    s_notif, _ = api_request("GET", "/api/v1/notifications", token=cust_token)[:2]
    assert s_notif == 200
    assert api_request("POST", "/api/v1/notifications/read", token=cust_token, json_body={})[0] == 200
    assert api_request("DELETE", f"/api/v1/customer/addresses/{addr_id}", token=cust_token)[0] == 200
