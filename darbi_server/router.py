"""REST API route dispatcher for DARBI server."""

from __future__ import annotations

import logging
import re
import secrets
import sqlite3
from typing import Any

from .handlers import admin_handlers, auth_handlers, captain_handlers, customer_handlers, shared_handlers
from .http_utils import ApiError, fail
from .db import resolved_default_country_code
from .security import RATE_LIMITER, normalize_phone

logger = logging.getLogger("darbi.router")


def _enforce_rate_limit(key: str, limit: int, window_seconds: int, msg: str) -> None:
    retry_after = RATE_LIMITER.check_and_record(key, limit=limit, window_seconds=window_seconds)
    if retry_after is not None:
        raise ApiError(429, msg, code="RATE_LIMITED", data={"retry_after": retry_after})


def dispatch_api(
    conn: sqlite3.Connection,
    method: str,
    path: str,
    query: dict[str, list[str]],
    headers: Any,
    body: dict[str, Any],
    client_ip: str = "127.0.0.1",
) -> tuple[int, dict[str, Any]]:
    try:
        return _route(conn, method, path.rstrip("/") or "/", query, headers, body, client_ip=client_ip)
    except ApiError as err:
        return fail(err.status, err.message, code=err.code, data=err.data, errors=err.errors)
    except sqlite3.IntegrityError:
        return fail(409, "تعارض في البيانات، يرجى التحقق والمحاولة مجدداً", code="CONFLICT")
    except Exception:
        err_id = secrets.token_hex(4)
        logger.exception("Unhandled error %s on %s %s", err_id, method, path)
        return fail(500, "حدث خطأ داخلي في الخادم", code="INTERNAL_ERROR", data={"error_id": err_id})


def _route(
    conn: sqlite3.Connection,
    method: str,
    path: str,
    query: dict[str, list[str]],
    headers: Any,
    body: dict[str, Any],
    client_ip: str = "127.0.0.1",
) -> tuple[int, dict[str, Any]]:
    # Public & Maps
    if method == "GET" and path == "/api/v1/health":
        return auth_handlers.handle_health(conn)
    if method == "GET" and path == "/api/v1/config/public":
        return auth_handlers.handle_public_config(conn)
    if method == "GET" and path == "/api/v1/maps/search":
        _enforce_rate_limit(f"maps:{client_ip}", limit=120, window_seconds=60, msg="تم تجاوز حد طلبات البحث على الخريطة، يرجى الانتظار")
        return shared_handlers.handle_maps_search(conn, query)
    if method == "GET" and path == "/api/v1/maps/reverse":
        _enforce_rate_limit(f"maps:{client_ip}", limit=120, window_seconds=60, msg="تم تجاوز حد طلبات الخريطة، يرجى الانتظار")
        return shared_handlers.handle_maps_reverse(conn, query)
    if method == "POST" and path == "/api/v1/maps/route":
        _enforce_rate_limit(f"maps:{client_ip}", limit=120, window_seconds=60, msg="تم تجاوز حد طلبات المسار، يرجى الانتظار")
        return shared_handlers.handle_maps_route(conn, body)

    # SSE Ticket & Logout & Shared
    if method == "POST" and path == "/api/v1/events/ticket":
        return auth_handlers.handle_issue_sse_ticket(conn, headers)
    if method == "POST" and path in (
        "/api/v1/auth/logout",
        "/api/v1/customer/auth/logout",
        "/api/v1/captain/auth/logout",
        "/api/v1/admin/auth/logout",
    ):
        return auth_handlers.handle_logout(conn, headers)
    if method == "GET" and path == "/api/v1/notifications":
        return shared_handlers.handle_notifications_list(conn, headers)
    if method == "POST" and path == "/api/v1/notifications/read":
        return shared_handlers.handle_notifications_read(conn, headers, body)
    if (m := re.fullmatch(r"/api/v1/trips/(\d+)/messages", path)):
        if method in ("GET", "POST"):
            return shared_handlers.handle_trip_messages(conn, headers, int(m.group(1)), method, body)

    # Customer Auth
    if method == "POST" and path == "/api/v1/customer/auth/request-otp":
        _enforce_rate_limit(f"request_otp_ip:{client_ip}", limit=120, window_seconds=600, msg="تم تجاوز حد طلبات رمز التحقق، يرجى الانتظار")
        return auth_handlers.handle_customer_request_otp(conn, body)
    if method == "POST" and path == "/api/v1/customer/auth/verify-otp":
        _enforce_rate_limit(f"verify_otp_ip:{client_ip}", limit=60, window_seconds=60, msg="تم تجاوز عدد محاولات التحقق، يرجى الانتظار")
        raw_phone = str(body.get("phone", "")).strip()
        norm_phone = normalize_phone(raw_phone, resolved_default_country_code(conn)) or raw_phone[:20]
        _enforce_rate_limit(f"verify_otp:customer:{client_ip}:{norm_phone}", limit=10, window_seconds=300, msg="تم تجاوز محاولات التحقق لهذا الرقم، يرجى الانتظار")
        return auth_handlers.handle_customer_verify_otp(conn, body)

    # Customer Protected
    if method == "GET" and path == "/api/v1/customer/profile":
        return customer_handlers.handle_get_profile(conn, headers)
    if method == "POST" and path == "/api/v1/customer/profile/update":
        return customer_handlers.handle_update_profile(conn, headers, body)
    if method == "GET" and path == "/api/v1/customer/home":
        return customer_handlers.handle_customer_home(conn, headers)
    if method == "GET" and path == "/api/v1/customer/addresses":
        return customer_handlers.handle_list_addresses(conn, headers)
    if method == "POST" and path == "/api/v1/customer/addresses":
        return customer_handlers.handle_create_address(conn, headers, body)
    if method == "PUT" and (m := re.fullmatch(r"/api/v1/customer/addresses/(\d+)", path)):
        return customer_handlers.handle_update_address(conn, headers, int(m.group(1)), body)
    if method == "DELETE" and (m := re.fullmatch(r"/api/v1/customer/addresses/(\d+)", path)):
        return customer_handlers.handle_delete_address(conn, headers, int(m.group(1)))

    # Customer Taxi
    if method == "POST" and path == "/api/v1/customer/taxi/estimate-fares":
        return customer_handlers.handle_estimate_fares(conn, headers, body)
    if method == "POST" and path == "/api/v1/customer/taxi/request-trip":
        return customer_handlers.handle_request_trip(conn, headers, body)
    if method == "GET" and path == "/api/v1/customer/taxi/active-trip":
        return customer_handlers.handle_customer_active_trip(conn, headers)
    if method == "POST" and (m := re.fullmatch(r"/api/v1/customer/taxi/trips/(\d+)/cancel", path)):
        return customer_handlers.handle_customer_cancel_trip(conn, headers, int(m.group(1)), body)
    if method == "POST" and (m := re.fullmatch(r"/api/v1/customer/taxi/trips/(\d+)/rate", path)):
        return customer_handlers.handle_customer_rate_trip(conn, headers, int(m.group(1)), body)
    if method == "GET" and path == "/api/v1/customer/taxi/history":
        return customer_handlers.handle_customer_trip_history(conn, headers, query)

    # Customer Wallet & Complaints
    if method == "GET" and path == "/api/v1/customer/wallet":
        return customer_handlers.handle_get_wallet(conn, headers, query)
    if method == "POST" and path == "/api/v1/customer/wallet/topup":
        return customer_handlers.handle_wallet_topup(conn, headers, body)
    if method == "POST" and path == "/api/v1/customer/wallet/apply-coupon":
        return customer_handlers.handle_apply_coupon(conn, headers, body)
    if path == "/api/v1/customer/complaints" and method in ("GET", "POST"):
        return customer_handlers.handle_customer_complaints(conn, headers, method, body)

    # Customer Food, Market, Delivery
    if method == "GET" and path == "/api/v1/customer/shops":
        return customer_handlers.handle_list_shops(conn, headers, query)
    if method == "GET" and (m := re.fullmatch(r"/api/v1/customer/shops/(\d+)", path)):
        return customer_handlers.handle_shop_details(conn, headers, int(m.group(1)))
    if method == "POST" and path == "/api/v1/customer/orders/place":
        return customer_handlers.handle_place_order(conn, headers, body)
    if method == "GET" and path == "/api/v1/customer/orders/active":
        return customer_handlers.handle_active_orders(conn, headers)
    if method == "POST" and (m := re.fullmatch(r"/api/v1/customer/orders/(\d+)/cancel", path)):
        return customer_handlers.handle_cancel_order(conn, headers, int(m.group(1)))
    if method == "GET" and (m := re.fullmatch(r"/api/v1/customer/orders/(\d+)/track", path)):
        return customer_handlers.handle_track_order(conn, headers, int(m.group(1)))
    if method == "POST" and path == "/api/v1/customer/delivery/estimate":
        return customer_handlers.handle_delivery_estimate(conn, headers, body)
    if method == "POST" and path == "/api/v1/customer/delivery/request":
        return customer_handlers.handle_delivery_request(conn, headers, body)
    if method == "POST" and (m := re.fullmatch(r"/api/v1/customer/delivery/packages/(\d+)/cancel", path)):
        return customer_handlers.handle_cancel_package(conn, headers, int(m.group(1)))
    if method == "GET" and (m := re.fullmatch(r"/api/v1/customer/delivery/packages/(\d+)/track", path)):
        return customer_handlers.handle_track_package(conn, headers, int(m.group(1)))

    # Captain Auth & App
    if method == "POST" and path == "/api/v1/captain/auth/request-otp":
        _enforce_rate_limit(f"request_otp_ip:{client_ip}", limit=120, window_seconds=600, msg="تم تجاوز حد طلبات رمز التحقق، يرجى الانتظار")
        return auth_handlers.handle_captain_request_otp(conn, body)
    if method == "POST" and path == "/api/v1/captain/auth/verify-otp":
        _enforce_rate_limit(f"verify_otp_ip:{client_ip}", limit=60, window_seconds=60, msg="تم تجاوز عدد محاولات التحقق، يرجى الانتظار")
        raw_phone = str(body.get("phone", "")).strip()
        norm_phone = normalize_phone(raw_phone, resolved_default_country_code(conn)) or raw_phone[:20]
        _enforce_rate_limit(f"verify_otp:captain:{client_ip}:{norm_phone}", limit=10, window_seconds=300, msg="تم تجاوز محاولات التحقق لهذا الرقم، يرجى الانتظار")
        return auth_handlers.handle_captain_verify_otp(conn, body)
    if method == "POST" and path == "/api/v1/captain/auth/register":
        return auth_handlers.handle_captain_register(conn, body)
    if path == "/api/v1/captain/profile" and method in ("GET", "POST"):
        return captain_handlers.handle_captain_profile(conn, headers, method, body)
    if method == "POST" and path == "/api/v1/captain/documents":
        return captain_handlers.handle_captain_documents(conn, headers, body)
    if method == "GET" and path == "/api/v1/captain/dashboard":
        return captain_handlers.handle_captain_dashboard(conn, headers)
    if method == "POST" and path == "/api/v1/captain/status":
        return captain_handlers.handle_captain_status(conn, headers, body)
    if method == "POST" and path == "/api/v1/captain/destination-mode":
        return captain_handlers.handle_captain_destination_mode(conn, headers, body)
    if method == "POST" and path == "/api/v1/captain/location/update":
        return captain_handlers.handle_captain_location_update(conn, headers, body)
    if method == "GET" and path == "/api/v1/captain/trips/pending":
        return captain_handlers.handle_captain_pending_trips(conn, headers)
    if method == "POST" and (m := re.fullmatch(r"/api/v1/captain/trips/(\d+)/accept", path)):
        return captain_handlers.handle_captain_accept_trip(conn, headers, int(m.group(1)))
    if method == "POST" and (m := re.fullmatch(r"/api/v1/captain/trips/(\d+)/reject", path)):
        return captain_handlers.handle_captain_reject_trip(conn, headers, int(m.group(1)))
    if method == "POST" and (m := re.fullmatch(r"/api/v1/captain/trips/(\d+)/update-status", path)):
        return captain_handlers.handle_captain_update_status(conn, headers, int(m.group(1)), body)
    if method == "GET" and path == "/api/v1/captain/trips/history":
        return captain_handlers.handle_captain_trip_history(conn, headers)
    if method == "GET" and path == "/api/v1/captain/wallet":
        return captain_handlers.handle_captain_wallet(conn, headers)
    if method == "POST" and path == "/api/v1/captain/payouts":
        return captain_handlers.handle_captain_request_payout(conn, headers, body)
    if path == "/api/v1/captain/complaints" and method in ("GET", "POST"):
        return captain_handlers.handle_captain_complaints(conn, headers, method, body)

    # Admin Auth & App
    if method == "POST" and path == "/api/v1/admin/auth/login":
        _enforce_rate_limit(f"admin_login_ip:{client_ip}", limit=40, window_seconds=60, msg="تم تجاوز حد طلبات تسجيل الدخول، يرجى الانتظار")
        return auth_handlers.handle_admin_login(conn, body, client_ip=client_ip)
    if method == "POST" and path == "/api/v1/admin/auth/demo-login":
        return auth_handlers.handle_admin_demo_login(conn)
    if method == "GET" and path == "/api/v1/admin/overview":
        return admin_handlers.handle_admin_overview(conn, headers)
    if method == "GET" and path == "/api/v1/admin/trips":
        return admin_handlers.handle_admin_trips(conn, headers, query)
    if method == "POST" and (m := re.fullmatch(r"/api/v1/admin/trips/(\d+)/assign", path)):
        return admin_handlers.handle_admin_assign_trip(conn, headers, int(m.group(1)), body)
    if method == "POST" and (m := re.fullmatch(r"/api/v1/admin/trips/(\d+)/cancel", path)):
        return admin_handlers.handle_admin_cancel_trip(conn, headers, int(m.group(1)), body)
    if method == "GET" and path == "/api/v1/admin/captains":
        return admin_handlers.handle_admin_captains(conn, headers)
    if method == "POST" and (m := re.fullmatch(r"/api/v1/admin/captains/(\d+)/status", path)):
        return admin_handlers.handle_admin_captain_status(conn, headers, int(m.group(1)), body)
    if method == "GET" and path == "/api/v1/admin/kyc":
        return admin_handlers.handle_admin_kyc_list(conn, headers)
    if method == "POST" and (m := re.fullmatch(r"/api/v1/admin/kyc/(\d+)/decision", path)):
        return admin_handlers.handle_admin_kyc_decision(conn, headers, int(m.group(1)), body)
    if method == "GET" and path == "/api/v1/admin/customers":
        return admin_handlers.handle_admin_customers(conn, headers)
    if method == "POST" and (m := re.fullmatch(r"/api/v1/admin/customers/(\d+)/wallet", path)):
        return admin_handlers.handle_admin_customer_wallet(conn, headers, int(m.group(1)), body)
    if method == "GET" and path == "/api/v1/admin/complaints":
        return admin_handlers.handle_admin_complaints(conn, headers)
    if method == "POST" and (m := re.fullmatch(r"/api/v1/admin/complaints/(\d+)/resolve", path)):
        return admin_handlers.handle_admin_resolve_complaint(conn, headers, int(m.group(1)), body)
    if path == "/api/v1/admin/categories" and method in ("GET", "POST"):
        return admin_handlers.handle_admin_categories(conn, headers, method, None, body)
    if (m := re.fullmatch(r"/api/v1/admin/categories/(\d+)", path)) and method in ("PUT", "DELETE"):
        return admin_handlers.handle_admin_categories(conn, headers, method, int(m.group(1)), body)
    if method == "PUT" and (m := re.fullmatch(r"/api/v1/admin/pricing/categories/(\d+)", path)):
        return admin_handlers.handle_admin_categories(conn, headers, "PUT", int(m.group(1)), body)
    if method == "GET" and path == "/api/v1/admin/zones":
        return admin_handlers.handle_admin_zones(conn, headers)
    if method == "PUT" and (m := re.fullmatch(r"/api/v1/admin/zones/(\d+)", path)):
        return admin_handlers.handle_admin_update_zone(conn, headers, int(m.group(1)), body)
    if method == "POST" and path == "/api/v1/admin/zones/reset-surge":
        return admin_handlers.handle_admin_reset_surge(conn, headers)
    if path == "/api/v1/admin/settings" and method in ("GET", "PUT"):
        return admin_handlers.handle_admin_settings(conn, headers, method, body)
    if path == "/api/v1/admin/coupons" and method in ("GET", "POST"):
        return admin_handlers.handle_admin_coupons(conn, headers, method, None, body)
    if (m := re.fullmatch(r"/api/v1/admin/coupons/(\d+)", path)) and method in ("PUT", "DELETE"):
        return admin_handlers.handle_admin_coupons(conn, headers, method, int(m.group(1)), body)
    if method == "GET" and path == "/api/v1/admin/payouts":
        return admin_handlers.handle_admin_payouts(conn, headers)
    if method == "POST" and (m := re.fullmatch(r"/api/v1/admin/payouts/(\d+)/decision", path)):
        return admin_handlers.handle_admin_payout_decision(conn, headers, int(m.group(1)), body)
    if method == "GET" and path == "/api/v1/admin/reports/finance":
        return admin_handlers.handle_admin_finance_report(conn, headers, query)
    if method == "GET" and path == "/api/v1/admin/orders":
        return admin_handlers.handle_admin_orders(conn, headers, query)
    if method == "POST" and (m := re.fullmatch(r"/api/v1/admin/orders/(\d+)/status", path)):
        return admin_handlers.handle_admin_order_status(conn, headers, int(m.group(1)), body)
    if method == "GET" and path == "/api/v1/admin/packages":
        return admin_handlers.handle_admin_packages(conn, headers, query)
    if method == "POST" and (m := re.fullmatch(r"/api/v1/admin/packages/(\d+)/status", path)):
        return admin_handlers.handle_admin_package_status(conn, headers, int(m.group(1)), body)
    if method == "GET" and path == "/api/v1/admin/audit-logs":
        return admin_handlers.handle_admin_audit_logs(conn, headers)

    return fail(404, f"المسار غير موجود: {method} {path}")
