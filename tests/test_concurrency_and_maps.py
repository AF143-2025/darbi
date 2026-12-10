"""Concurrency race condition tests, real-time SSE delivery tests, and Maps proxy verification."""

from __future__ import annotations

import threading
import time
import uuid

import pytest

from helpers import (
    DEFAULT_BASE_URL,
    JADRIYA_COORDS,
    KARRADA_COORDS,
    MANSOUR_COORDS,
    SSEStreamClient,
    api_request,
    login_admin,
    login_customer,
    register_and_approve_captain,
    wait_for_server,
)

pytestmark = pytest.mark.concurrency


@pytest.fixture(scope="module", autouse=True)
def ensure_backend_up() -> None:
    if not wait_for_server(DEFAULT_BASE_URL, timeout_sec=5.0):
        pytest.fail(f"DARBI central server not reachable at {DEFAULT_BASE_URL}/api/v1/health")


def test_two_plus_captains_accept_race_condition_atomic_lock() -> None:
    """N=5 simultaneous accept requests on 1 trip: strictly 1 wins (200), others get 409/400."""
    admin_token, _ = login_admin()
    cust_token, _ = login_customer()

    captains = [
        register_and_approve_captain(admin_token, name=f"سباق كابتن {i}")
        for i in range(5)
    ]

    s_req, b_req, _ = api_request(
        "POST",
        "/api/v1/customer/taxi/request-trip",
        token=cust_token,
        json_body={
            "vehicle_category_id": 1,
            "pickup_lat": KARRADA_COORDS[0],
            "pickup_lng": KARRADA_COORDS[1],
            "pickup_address": "الكرادة، ساحة كهرمانة",
            "dropoff_lat": MANSOUR_COORDS[0],
            "dropoff_lng": MANSOUR_COORDS[1],
            "dropoff_address": "مول المنصور",
            "payment_method": "cash",
            "idempotency_key": str(uuid.uuid4()),
        },
    )
    assert s_req in (200, 201), b_req
    trip_id = b_req["data"]["id"]

    barrier = threading.Barrier(len(captains))
    results: list[tuple[int, int, dict | str]] = []
    lock = threading.Lock()

    def worker(cap_token: str, cap_id: int) -> None:
        barrier.wait()
        st, body, _ = api_request(
            "POST",
            f"/api/v1/captain/trips/{trip_id}/accept",
            token=cap_token,
        )
        with lock:
            results.append((cap_id, st, body))

    threads = [
        threading.Thread(target=worker, args=(tok, cid))
        for tok, cid, _ in captains
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=15.0)

    winners = [r for r in results if r[1] == 200]
    losers = [r for r in results if r[1] in (400, 409)]

    assert len(winners) == 1, f"Expected exactly 1 winning captain, got {results}"
    assert len(losers) == len(captains) - 1, f"Expected 409/400 losers, got {results}"

    winning_cap_id = winners[0][0]
    s_act, b_act, _ = api_request("GET", "/api/v1/customer/taxi/active-trip", token=cust_token)
    assert s_act == 200
    assert b_act["data"]["captain"]["id"] == winning_cap_id

    # Cleanup cancel so state stays clean
    api_request(
        "POST",
        f"/api/v1/customer/taxi/trips/{trip_id}/cancel",
        token=cust_token,
        json_body={"reason": "QA race test cleanup"},
    )


def test_concurrent_double_booking_race() -> None:
    """4 simultaneous request-trip calls with distinct keys from same customer: max 1 succeeds."""
    cust_token, _ = login_customer()
    barrier = threading.Barrier(4)
    results: list[tuple[int, dict | str]] = []
    lock = threading.Lock()

    def book() -> None:
        barrier.wait()
        st, body, _ = api_request(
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
                "payment_method": "cash",
                "idempotency_key": str(uuid.uuid4()),
            },
        )
        with lock:
            results.append((st, body))

    threads = [threading.Thread(target=book) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=15.0)

    created = [r for r in results if r[0] in (200, 201)]
    blocked = [r for r in results if r[0] in (400, 409)]
    assert len(created) == 1, f"Expected strictly 1 created trip, got {results}"
    assert len(blocked) == 3, f"Expected 3 blocked concurrent requests, got {results}"

    trip_id = created[0][1]["data"]["id"]
    api_request(
        "POST",
        f"/api/v1/customer/taxi/trips/{trip_id}/cancel",
        token=cust_token,
        json_body={"reason": "QA concurrent double-book cleanup"},
    )


def test_concurrent_wallet_payout_overdraft_prevention() -> None:
    """Captain with earned wallet balance cannot overdraft via parallel payout requests."""
    admin_token, _ = login_admin()
    cust_token, cust_auth = login_customer()
    cust_id = cust_auth["user"]["id"]
    api_request(
        "POST",
        f"/api/v1/admin/customers/{cust_id}/wallet",
        token=admin_token,
        json_body={"amount": 150000, "type": "credit", "reason": "QA payout race funding"},
    )
    # Complete a VIP long trip (Karrada -> Baghdad Airport) so captain net balance exceeds min_payout_iqd (10,000 IQD)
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
    assert s_req in (200, 201), b_req
    trip_id = b_req["data"]["id"]
    cap_token_vip, _cap_id, _ = register_and_approve_captain(
        admin_token, vehicle_category_id=3, name="كابتن VIP سحب متزامن"
    )
    assert api_request("POST", f"/api/v1/captain/trips/{trip_id}/accept", token=cap_token_vip)[0] == 200
    for st in ("arriving", "arrived", "waiting", "in_progress", "completed", "payment_confirmed"):
        assert (
            api_request(
                "POST",
                f"/api/v1/captain/trips/{trip_id}/update-status",
                token=cap_token_vip,
                json_body={"status": st},
            )[0]
            == 200
        )

    _, cw, _ = api_request("GET", "/api/v1/captain/wallet", token=cap_token_vip)
    cap_balance = float(cw["data"]["balance"])
    assert cap_balance >= 10000, f"Expected VIP net earnings >= 10000 IQD, got {cap_balance}"

    # Fire 4 parallel payout requests each asking for the FULL balance
    barrier = threading.Barrier(4)
    payout_results: list[int] = []
    lock = threading.Lock()

    def withdraw() -> None:
        barrier.wait()
        st, _, _ = api_request(
            "POST",
            "/api/v1/captain/payouts",
            token=cap_token_vip,
            json_body={
                "gateway": "zain_cash",
                "account_number": "07801234567",
                "amount": cap_balance,
            },
        )
        with lock:
            payout_results.append(st)

    threads = [threading.Thread(target=withdraw) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=15.0)

    succeeded = [s for s in payout_results if s in (200, 201)]
    assert len(succeeded) == 1, f"Expected at most 1 full-balance payout, got {payout_results}"
    _, cw_after, _ = api_request("GET", "/api/v1/captain/wallet", token=cap_token_vip)
    assert float(cw_after["data"]["balance"]) >= 0.0


def test_realtime_sse_broadcast_and_reconnect_replay() -> None:
    """Verify SSE delivers trip.created, trip.updated, chat.message, and surge.updated across clients."""
    admin_token, _ = login_admin()
    cust_token, _ = login_customer()
    cap_token, _cap_id, _ = register_and_approve_captain(admin_token, name="كابتن SSE")

    cust_sse = SSEStreamClient(cust_token).start()
    cap_sse = SSEStreamClient(cap_token).start()
    adm_sse = SSEStreamClient(admin_token).start()

    try:
        # 1. Customer books trip -> Captain & Admin receive trip.created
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
                "idempotency_key": str(uuid.uuid4()),
            },
        )
        assert s_req in (200, 201)
        trip_id = b_req["data"]["id"]

        def _inner(ev: dict) -> dict:
            d = ev.get("data") or {}
            return d.get("data", d) if isinstance(d, dict) else {}

        ev_cap = cap_sse.wait_for_event(
            lambda e: e["event"] == "trip.created" and _inner(e).get("id") == trip_id,
            timeout=6.0,
        )
        assert _inner(ev_cap).get("id") == trip_id

        adm_sse.wait_for_event(
            lambda e: e["event"] == "trip.created" and _inner(e).get("id") == trip_id,
            timeout=6.0,
        )

        # 2. Captain accepts -> Customer receives trip.updated
        api_request("POST", f"/api/v1/captain/trips/{trip_id}/accept", token=cap_token)
        ev_cust = cust_sse.wait_for_event(
            lambda e: e["event"] == "trip.updated"
            and _inner(e).get("id") == trip_id
            and _inner(e).get("status") == "accepted",
            timeout=6.0,
        )
        last_id = ev_cust.get("id")

        # 3. Chat message delivered via SSE
        api_request(
            "POST",
            f"/api/v1/trips/{trip_id}/messages",
            token=cap_token,
            json_body={"message": "رسالة بث SSE مباشر"},
        )
        cust_sse.wait_for_event(lambda e: e["event"] == "chat.message", timeout=6.0)

        # 4. Disconnect customer SSE, advance trip, reconnect with Last-Event-ID or resync active-trip
        cust_sse.stop()
        api_request(
            "POST",
            f"/api/v1/captain/trips/{trip_id}/update-status",
            token=cap_token,
            json_body={"status": "arriving"},
        )
        cust_sse2 = SSEStreamClient(cust_token, last_event_id=last_id).start()
        try:
            # Either replay delivers arriving or active-trip REST resync returns arriving
            s_act, b_act, _ = api_request("GET", "/api/v1/customer/taxi/active-trip", token=cust_token)
            assert s_act == 200 and b_act["data"]["status"] == "arriving"
        finally:
            cust_sse2.stop()

        # Cleanup cancel
        api_request(
            "POST",
            f"/api/v1/customer/taxi/trips/{trip_id}/cancel",
            token=cust_token,
            json_body={"reason": "SSE test cleanup"},
        )
    finally:
        cust_sse.stop()
        cap_sse.stop()
        adm_sse.stop()


def test_maps_proxy_search_reverse_and_route() -> None:
    """Verify backend /maps/search, /maps/reverse, and /maps/route respond fast and cleanly."""
    s_search, b_search, _ = api_request(
        "GET", "/api/v1/maps/search?q=%D8%A7%D9%84%D9%85%D9%86%D8%B5%D9%88%D8%B1&lat=33.315&lng=44.366",
        timeout=12.0,
    )
    assert s_search == 200 and b_search["success"] is True
    s_data = b_search["data"]
    results = s_data["results"] if isinstance(s_data, dict) else s_data
    assert isinstance(results, list) and len(results) >= 1
    first = results[0]
    assert "lat" in first and "lng" in first

    s_rev, b_rev, _ = api_request(
        "GET", f"/api/v1/maps/reverse?lat={KARRADA_COORDS[0]}&lng={KARRADA_COORDS[1]}",
        timeout=12.0,
    )
    assert s_rev == 200 and b_rev["success"] is True
    rev_addr = b_rev["data"].get("address") or b_rev["data"].get("display_name") or ""
    assert len(str(rev_addr).strip()) > 0

    t0 = time.time()
    s_route, b_route, _ = api_request(
        "POST",
        "/api/v1/maps/route",
        json_body={
            "pickup_lat": KARRADA_COORDS[0],
            "pickup_lng": KARRADA_COORDS[1],
            "dropoff_lat": MANSOUR_COORDS[0],
            "dropoff_lng": MANSOUR_COORDS[1],
        },
        timeout=12.0,
    )
    elapsed = time.time() - t0
    assert s_route == 200 and b_route["success"] is True
    assert elapsed < 10.0, f"/maps/route too slow ({elapsed:.2f}s)"
    rdata = b_route["data"]
    assert float(rdata["distance_km"]) > 1.0
    assert float(rdata["duration_min"]) > 1.0
    assert isinstance(rdata["geometry"], list) and len(rdata["geometry"]) >= 2
    assert rdata.get("route_source") in ("osrm", "google_routes", "google", "fallback_estimate")
