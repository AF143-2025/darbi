"""Headless Google Chrome CDP E2E tests across Customer, Captain, and Admin web apps."""

from __future__ import annotations

import time
import urllib.request

import pytest

from helpers import (
    ADMIN_EMAIL,
    ADMIN_PASSWORD,
    CHROME_PATH,
    DEFAULT_BASE_URL,
    KARRADA_COORDS,
    MANSOUR_COORDS,
    SCREENSHOTS_DIR,
    HeadlessChromeBrowser,
    api_request,
    login_admin,
    register_and_approve_captain,
    unique_iraqi_phone,
    wait_for_server,
)

pytestmark = pytest.mark.e2e


@pytest.fixture(scope="module")
def browser():
    if not CHROME_PATH.exists():
        pytest.skip("Google Chrome not installed")
    if not wait_for_server(DEFAULT_BASE_URL, timeout_sec=5.0):
        pytest.skip(f"DARBI central server not reachable at {DEFAULT_BASE_URL}")
    b = HeadlessChromeBrowser()
    yield b
    b.close()


def _assert_no_overflow(page, label: str) -> None:
    overflow = page.eval_js(
        "document.documentElement.scrollWidth - document.documentElement.clientWidth"
    )
    assert overflow is not None and overflow <= 2, f"{label} horizontal overflow: {overflow}px"


def test_all_three_apps_boot_without_js_errors_and_responsive_ar_en(browser: HeadlessChromeBrowser) -> None:
    """Verify Customer, Captain, and Admin load cleanly on mobile/desktop with Leaflet, AR/EN toggle, and 0 errors."""
    SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    pages = [
        ("customer_login", f"{DEFAULT_BASE_URL}/index.html", 390, 844, True),
        ("captain_login", f"{DEFAULT_BASE_URL}/captain.html", 390, 844, True),
        ("admin_login", f"{DEFAULT_BASE_URL}/admin.html", 1440, 900, False),
    ]
    for name, url, w, h, mob in pages:
        page = browser.new_page(incognito=True)
        try:
            page.set_viewport(w, h, mobile=mob)
            page.set_geolocation(KARRADA_COORDS[0], KARRADA_COORDS[1])
            page.goto(url, wait_sec=1.0)
            page.wait_until("typeof window.L !== 'undefined' && typeof toggleLanguage === 'function'", timeout=10.0)

            assert not page.exceptions, f"{name} uncaught JS exceptions: {page.exceptions}"
            assert not page.console_errors, f"{name} console errors: {page.console_errors}"
            assert not page.failed_responses, f"{name} 5xx responses: {page.failed_responses}"
            _assert_no_overflow(page, name)

            has_bus = page.eval_js(
                "Boolean(localStorage.getItem('darbi_active_booking') || localStorage.getItem('darbi_ride_status'))"
            )
            assert not has_bus, f"{name} has legacy localStorage bus keys"

            # Verify AR -> EN language toggle flips dir='ltr' cleanly
            dir_before = page.eval_js("document.documentElement.dir")
            assert dir_before == "rtl", f"{name} expected initial dir=rtl, got {dir_before}"
            page.eval_js("typeof toggleLanguage === 'function' && toggleLanguage()")
            time.sleep(0.3)
            dir_after = page.eval_js("document.documentElement.dir")
            assert dir_after == "ltr", f"{name} toggleLanguage did not flip dir to ltr"
            page.eval_js("typeof toggleLanguage === 'function' && toggleLanguage()")
            time.sleep(0.2)

            page.screenshot(SCREENSHOTS_DIR / f"{name}.png")
        finally:
            page.close()


def test_gps_denied_graceful_handling_on_customer_and_captain(browser: HeadlessChromeBrowser) -> None:
    """Verify GPS denial does not crash customer map and blocks captain from going online in UI."""
    admin_token, _ = login_admin()
    cap_phone = unique_iraqi_phone()
    register_and_approve_captain(
        admin_token,
        name="كابتن فحص GPS",
        phone=cap_phone,
        go_online=False,
    )

    cust_page = browser.new_page(incognito=True)
    cap_page = browser.new_page(incognito=True)
    try:
        # Customer without GPS
        cust_page.set_viewport(390, 844, mobile=True)
        cust_page.clear_geolocation()
        cust_page.goto(f"{DEFAULT_BASE_URL}/index.html", wait_sec=1.5)
        assert not cust_page.exceptions, f"Customer crashed when GPS cleared: {cust_page.exceptions}"

        # Captain without GPS tries to log in and go online
        cap_page.set_viewport(390, 844, mobile=True)
        cap_page.clear_geolocation()
        cap_page.goto(f"{DEFAULT_BASE_URL}/captain.html", wait_sec=1.0)
        cap_page.wait_until("Boolean(document.getElementById('login-phone')) && typeof requestCaptainOtp === 'function'", timeout=10.0)
        cap_page.eval_js(
            f"""
            (() => {{
              document.getElementById('login-phone').value = {cap_phone!r};
              requestCaptainOtp();
            }})()
            """
        )
        cap_page.wait_until(
            "!document.getElementById('login-otp-step').classList.contains('hidden')",
            timeout=6.0,
        )
        otp = cap_page.eval_js(
            "(document.getElementById('sandbox-otp-notice')?.textContent || '').replace(/\\D/g, '') || '1234'"
        )
        cap_page.eval_js(
            f"""
            (() => {{
              document.getElementById('login-otp').value = {otp!r};
              verifyCaptainOtp();
            }})()
            """
        )
        cap_page.wait_until(
            "!document.getElementById('captain-app-shell').classList.contains('hidden')",
            timeout=12.0,
        )
        time.sleep(0.8)
        # Attempt to toggle online without GPS -> must remain offline
        cap_page.eval_js("toggleCaptainStatus()")
        time.sleep(0.8)
        still_offline = cap_page.eval_js(
            "document.getElementById('status-toggle-btn')?.className.includes('bg-gray')"
        )
        assert still_offline is True, "Captain was allowed online despite denied/missing GPS!"
        assert not cap_page.exceptions, f"Captain threw JS exception without GPS: {cap_page.exceptions}"
    finally:
        cust_page.close()
        cap_page.close()


def test_cross_app_isolated_browser_e2e_trip_lifecycle(browser: HeadlessChromeBrowser) -> None:
    """
    True UI-driven E2E test across 3 isolated Chrome contexts (Customer Mobile, Captain Mobile, Admin Desktop):
    Admin UI login -> Captain OTP UI login & Online -> Customer OTP UI login -> Map Pickup/Dropoff & Route ->
    Request Ride UI -> Captain SSE Offer Modal -> Accept UI -> All 8 Trip Stages UI -> SSE Customer Active/Rating UI ->
    Admin Live Dashboard Verification & Screenshots.
    """
    SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    admin_token, _ = login_admin()
    cap_phone = unique_iraqi_phone()
    register_and_approve_captain(
        admin_token,
        name="كابتن رحلة متكاملة",
        phone=cap_phone,
        vehicle_category_id=1,
        lat=KARRADA_COORDS[0],
        lng=KARRADA_COORDS[1],
        go_online=False,
    )
    cust_phone = unique_iraqi_phone()

    admin_page = browser.new_page(incognito=True)
    captain_page = browser.new_page(incognito=True)
    customer_page = browser.new_page(incognito=True)

    try:
        # 1. Admin Desktop UI Login (1440x900)
        admin_page.set_viewport(1440, 900, mobile=False)
        admin_page.goto(f"{DEFAULT_BASE_URL}/admin.html", wait_sec=1.8)
        admin_page.wait_until("Boolean(document.getElementById('login-email'))", timeout=8.0)
        admin_page.eval_js(
            f"""
            (() => {{
              document.getElementById('login-email').value = {ADMIN_EMAIL!r};
              document.getElementById('login-password').value = {ADMIN_PASSWORD!r};
              document.getElementById('admin-login-form').requestSubmit();
            }})()
            """
        )
        admin_page.wait_until(
            "!document.getElementById('admin-main-interface').classList.contains('hidden') && Boolean(localStorage.getItem('darbi_admin_token'))",
            timeout=8.0,
        )
        time.sleep(1.2)
        _assert_no_overflow(admin_page, "admin_dashboard")
        admin_page.screenshot(SCREENSHOTS_DIR / "admin_overview_desktop.png")

        # 2. Captain Mobile UI Login & Go Online with GPS (390x844)
        captain_page.set_viewport(390, 844, mobile=True)
        captain_page.set_geolocation(KARRADA_COORDS[0], KARRADA_COORDS[1])
        captain_page.goto(f"{DEFAULT_BASE_URL}/captain.html", wait_sec=1.8)
        captain_page.wait_until("Boolean(document.getElementById('login-phone'))", timeout=8.0)
        captain_page.eval_js(
            f"""
            (() => {{
              document.getElementById('login-phone').value = {cap_phone!r};
              requestCaptainOtp();
            }})()
            """
        )
        captain_page.wait_until(
            "!document.getElementById('login-otp-step').classList.contains('hidden')",
            timeout=6.0,
        )
        cap_otp = captain_page.eval_js(
            "(document.getElementById('sandbox-otp-notice')?.textContent || '').replace(/\\D/g, '')"
        )
        assert len(cap_otp) == 4, f"Captain sandbox OTP not shown: {cap_otp}"
        captain_page.eval_js(
            f"""
            (() => {{
              document.getElementById('login-otp').value = {cap_otp!r};
              verifyCaptainOtp();
            }})()
            """
        )
        captain_page.wait_until(
            "!document.getElementById('captain-app-shell').classList.contains('hidden')",
            timeout=8.0,
        )
        captain_page.wait_until(
            "state.gps.lat !== null && !state.gps.error",
            timeout=8.0,
        )
        # Toggle Online in Captain UI
        captain_page.eval_js("toggleCaptainStatus()")
        captain_page.wait_until(
            "document.getElementById('status-toggle-btn')?.className.includes('emerald')",
            timeout=6.0,
        )
        time.sleep(0.8)
        _assert_no_overflow(captain_page, "captain_online")
        captain_page.screenshot(SCREENSHOTS_DIR / "captain_online_mobile.png")

        # 3. Customer Mobile UI OTP Login (390x844)
        customer_page.set_viewport(390, 844, mobile=True)
        customer_page.set_geolocation(KARRADA_COORDS[0], KARRADA_COORDS[1])
        customer_page.goto(f"{DEFAULT_BASE_URL}/index.html", wait_sec=1.8)
        customer_page.wait_until("Boolean(document.getElementById('auth-phone-input'))", timeout=8.0)
        customer_page.eval_js(
            f"""
            (() => {{
              document.getElementById('auth-phone-input').value = {cust_phone!r};
              handleRequestOtp();
            }})()
            """
        )
        customer_page.wait_until(
            "!document.getElementById('auth-step-otp').classList.contains('hidden')",
            timeout=6.0,
        )
        cust_otp = customer_page.eval_js(
            "document.getElementById('auth-sandbox-code')?.textContent?.trim()"
        )
        assert len(cust_otp) == 4, f"Customer sandbox OTP not shown: {cust_otp}"
        customer_page.eval_js(
            f"""
            (() => {{
              document.getElementById('auth-otp-input').value = {cust_otp!r};
              document.getElementById('auth-name-input').value = 'سارة اختبار E2E';
              handleVerifyOtp();
            }})()
            """
        )
        customer_page.wait_until(
            "document.getElementById('screen-auth').classList.contains('hidden') && Boolean(localStorage.getItem('darbi_customer_token'))",
            timeout=8.0,
        )
        time.sleep(0.8)
        _assert_no_overflow(customer_page, "customer_home")
        customer_page.screenshot(SCREENSHOTS_DIR / "customer_home_mobile.png")

        # 4. Customer Opens Taxi Screen, Confirms Pickup, Sets Dropoff (Mansour), Loads Route & Fares, Requests Trip
        customer_page.eval_js("openTaxiOrActive()")
        customer_page.wait_until(
            "!document.getElementById('screen-taxi').classList.contains('hidden') && Boolean(state.bookingMap)",
            timeout=6.0,
        )
        time.sleep(0.8)
        customer_page.eval_js("confirmPickupStep()")
        customer_page.wait_until(
            "!document.getElementById('taxi-step-dropoff').classList.contains('hidden')",
            timeout=4.0,
        )
        # Set dropoff to Al-Mansour coordinates & address, then confirm dropoff to trigger /maps/route + /estimate-fares
        customer_page.eval_js(
            f"""
            (() => {{
              state.dropoff.lat = {MANSOUR_COORDS[0]};
              state.dropoff.lng = {MANSOUR_COORDS[1]};
              state.dropoff.address = 'مول المنصور، شارع 14 رمضان';
              document.getElementById('taxi-dropoff-input').value = 'مول المنصور، شارع 14 رمضان';
              confirmDropoffAndLoadFares();
            }})()
            """
        )
        customer_page.wait_until(
            "!document.getElementById('taxi-step-categories').classList.contains('hidden') && document.querySelectorAll('#taxi-categories-list > button').length >= 1",
            timeout=10.0,
        )
        time.sleep(0.8)
        customer_page.screenshot(SCREENSHOTS_DIR / "customer_booking_categories.png")

        # Click Request Ride
        customer_page.eval_js("document.getElementById('btn-request-ride').click()")
        customer_page.wait_until(
            "!document.getElementById('taxi-step-waiting').classList.contains('hidden')",
            timeout=8.0,
        )
        customer_page.screenshot(SCREENSHOTS_DIR / "customer_waiting.png")

        # 5. Captain receives Incoming Offer Modal via real-time SSE (NO reload!) & Accepts
        captain_page.wait_until(
            "!document.getElementById('incoming-request-modal').classList.contains('hidden')",
            timeout=8.0,
        )
        captain_page.screenshot(SCREENSHOTS_DIR / "captain_incoming_offer.png")
        captain_page.eval_js("document.getElementById('btn-accept-offer').click()")
        captain_page.wait_until(
            "!document.getElementById('captain-screen-active-trip').classList.contains('hidden') && !document.getElementById('active-trip-content').classList.contains('hidden')",
            timeout=8.0,
        )

        # 6. Customer UI transitions automatically via SSE to #screen-taxi-active
        customer_page.wait_until(
            "!document.getElementById('screen-taxi-active').classList.contains('hidden') && document.getElementById('active-captain-name').textContent.includes('كابتن رحلة متكاملة')",
            timeout=8.0,
        )
        time.sleep(0.8)
        customer_page.screenshot(SCREENSHOTS_DIR / "customer_active_trip.png")
        captain_page.screenshot(SCREENSHOTS_DIR / "captain_active_trip.png")

        # 7. Captain walks through all stages: accepted -> arriving -> arrived -> waiting -> in_progress -> completed
        expected_stages = ["arriving", "arrived", "waiting", "in_progress", "completed"]
        for st in expected_stages:
            captain_page.eval_js("document.getElementById('ride-stage-btn').click()")
            captain_page.wait_until(
                f"state.activeTrip && state.activeTrip.status === {st!r}",
                timeout=8.0,
            )
            customer_page.wait_until(
                f"state.activeTrip && state.activeTrip.status === {st!r}",
                timeout=8.0,
            )

        # At 'completed', Captain fare sheet is open -> click Confirm Payment ('payment_confirmed')
        captain_page.wait_until(
            "!document.getElementById('active-fare-collection-card').classList.contains('hidden')",
            timeout=6.0,
        )
        captain_page.screenshot(SCREENSHOTS_DIR / "captain_fare_sheet.png")
        captain_page.eval_js("document.getElementById('btn-confirm-payment').click()")
        captain_page.wait_until(
            "!document.getElementById('captain-screen-home').classList.contains('hidden')",
            timeout=8.0,
        )

        # 8. Customer automatically opens #trip-rating-modal via SSE -> submits rating
        customer_page.wait_until(
            "!document.getElementById('trip-rating-modal').classList.contains('hidden')",
            timeout=8.0,
        )
        customer_page.screenshot(SCREENSHOTS_DIR / "customer_rating_receipt.png")
        customer_page.eval_js("document.getElementById('btn-submit-rating').click()")
        customer_page.wait_until(
            "document.getElementById('trip-rating-modal').classList.contains('hidden')",
            timeout=8.0,
        )

        # 9. Admin Desktop reflects completed trip & live revenue/commission
        admin_page.eval_js("switchAdminTab('overview'); refreshActiveTab(true);")
        admin_page.wait_until(
            "parseInt((document.getElementById('kpi-completed-trips')?.textContent || '0').replace(/\\D/g, ''), 10) >= 1",
            timeout=8.0,
        )
        time.sleep(0.8)
        admin_page.screenshot(SCREENSHOTS_DIR / "admin_after_trip_desktop.png")

        # 10. Switch Admin to English LTR and verify clean rendering without overflow
        admin_page.eval_js("toggleLanguage()")
        time.sleep(0.4)
        assert admin_page.eval_js("document.documentElement.dir") == "ltr"
        _assert_no_overflow(admin_page, "admin_desktop_en")
        admin_page.screenshot(SCREENSHOTS_DIR / "admin_overview_en.png")

        # 11. Final error check across all 3 isolated browsers
        for label, pg in [("admin", admin_page), ("captain", captain_page), ("customer", customer_page)]:
            pg.drain_events(400)
            assert not pg.exceptions, f"{label} uncaught JS exception: {pg.exceptions}"
            assert not pg.console_errors, f"{label} console errors: {pg.console_errors}"
            assert not pg.failed_responses, f"{label} HTTP 5xx responses: {pg.failed_responses}"
    finally:
        admin_page.close()
        captain_page.close()
        customer_page.close()
