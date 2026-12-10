"""Global phone (E.164) + configurable currency/locale contract.

Defaults preserve the Iraqi deployment (+964 / IQD / د.ع / ar_IQ).
DARBI_DEFAULT_COUNTRY_CODE / DARBI_CURRENCY / DARBI_CURRENCY_SYMBOL /
DARBI_LOCALE override them (env > admin setting > default) and are
exposed via GET /api/v1/config/public as default_country_code,
currency, currency_symbol, locale for the web/Flutter clients.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from helpers import WEB_PREVIEW_DIR, api_request, login_admin, login_customer, wait_for_server

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from darbi_server.config import (  # noqa: E402
    app_locale,
    currency_code,
    currency_symbol,
    default_country_code,
    validate_global_config,
)
from darbi_server.security import normalize_iraqi_phone, normalize_phone  # noqa: E402

GLOBAL_ENV = (
    "DARBI_DEFAULT_COUNTRY_CODE",
    "DARBI_CURRENCY",
    "DARBI_CURRENCY_SYMBOL",
    "DARBI_LOCALE",
)


@pytest.fixture(autouse=True)
def _clean_global_env(monkeypatch):
    for name in GLOBAL_ENV:
        monkeypatch.delenv(name, raising=False)


# --- unit: phone normalization --------------------------------------------

@pytest.mark.parametrize("raw,expected", [
    # Iraqi local convenience (historic behaviour, unchanged)
    ("07701234567", "+9647701234567"),
    ("07801234567", "+9647801234567"),
    ("7701234567", "+9647701234567"),
    ("+9647701234567", "+9647701234567"),
    ("9647701234567", "+9647701234567"),
    ("+964 770 123 4567", "+9647701234567"),
    ("009647701234567", "+9647701234567"),
    # E.164 worldwide
    ("+971501234567", "+971501234567"),   # AE
    ("+14155552671", "+14155552671"),     # US
    ("+442071234567", "+442071234567"),   # GB
    ("+33612345678", "+33612345678"),     # FR
    ("00442071234567", "+442071234567"),
])
def test_normalize_phone_accepts_iraqi_and_global_e164(raw, expected) -> None:
    assert normalize_phone(raw) == expected
    # Backwards-compatible alias used across the handlers.
    assert normalize_iraqi_phone(raw) == expected


@pytest.mark.parametrize("raw", [
    "", "12345", "abc", "+0123456789", "+123", "+" + "1" * 16,
    "06123456789",        # Iraqi trunk form but not a mobile
    "0770123456",         # too short for an Iraqi mobile
    "077012345678",       # too long for an Iraqi mobile
    "++9647701234567", "+964-770-ABC-4567", None,
])
def test_normalize_phone_rejects_invalid(raw) -> None:
    assert normalize_phone(raw) is None


def test_default_country_code_env_override_local_format(monkeypatch) -> None:
    monkeypatch.setenv("DARBI_DEFAULT_COUNTRY_CODE", "+971")
    assert default_country_code() == "+971"
    assert normalize_phone("0501234567") == "+971501234567"   # trunk-0 local
    assert normalize_phone("501234567") == "+971501234567"    # bare national
    assert normalize_phone("971501234567") == "+971501234567"  # intl, no +
    # Iraqi numbers still work in full E.164 form.
    assert normalize_phone("+9647701234567") == "+9647701234567"

    monkeypatch.setenv("DARBI_DEFAULT_COUNTRY_CODE", "1")  # bare digits ok
    assert default_country_code() == "+1"
    assert normalize_phone("(415) 555-2671") == "+14155552671"
    assert normalize_phone("14155552671") == "+14155552671"


# --- unit: currency / locale config ----------------------------------------

def test_global_config_defaults_are_iraqi() -> None:
    assert default_country_code() == "+964"
    assert currency_code() == "IQD"
    assert currency_symbol() == "د.ع"
    assert app_locale() == "ar_IQ"
    validate_global_config()  # must not raise


def test_global_config_env_overrides(monkeypatch) -> None:
    monkeypatch.setenv("DARBI_DEFAULT_COUNTRY_CODE", "+971")
    monkeypatch.setenv("DARBI_CURRENCY", "aed")  # normalized to upper
    monkeypatch.setenv("DARBI_CURRENCY_SYMBOL", "د.إ")
    monkeypatch.setenv("DARBI_LOCALE", "ar-AE")  # normalized to ar_AE
    assert default_country_code() == "+971"
    assert currency_code() == "AED"
    assert currency_symbol() == "د.إ"
    assert app_locale() == "ar_AE"


@pytest.mark.parametrize("name,value", [
    ("DARBI_DEFAULT_COUNTRY_CODE", "+0"),
    ("DARBI_DEFAULT_COUNTRY_CODE", "iraq"),
    ("DARBI_CURRENCY", "DINAR"),
    ("DARBI_CURRENCY", "IQ"),
    ("DARBI_LOCALE", "not a locale!"),
])
def test_invalid_global_config_fails_closed(monkeypatch, name, value) -> None:
    monkeypatch.setenv(name, value)
    with pytest.raises(ValueError):
        validate_global_config()


# --- API: default server ----------------------------------------------------

def test_public_config_defaults() -> None:
    status, body, _ = api_request("GET", "/api/v1/config/public")
    assert status == 200, body
    data = body["data"]
    assert data["default_country_code"] == "+964"
    assert data["currency"] == "IQD"
    assert data["currency_symbol"] == "د.ع"
    assert data["locale"] == "ar_IQ"
    assert data["support_phone"]  # backwards compatible


def test_otp_accepts_global_e164_and_rejects_invalid() -> None:
    # Unique-ish AE number; sandbox OTP is returned in development.
    status, body, _ = api_request(
        "POST", "/api/v1/customer/auth/request-otp",
        json_body={"phone": "+971509876543"},
    )
    assert status == 200, body
    assert body["data"]["phone"] == "+971509876543"

    for bad in ("12345", "+0123456789", "not-a-phone"):
        status, body, _ = api_request(
            "POST", "/api/v1/customer/auth/request-otp", json_body={"phone": bad},
        )
        assert status == 422, (bad, body)


# --- API: env-overridden server (AE / AED) ----------------------------------

def test_env_override_server_currency_and_local_phone() -> None:
    port = 18088
    base = f"http://127.0.0.1:{port}"
    with tempfile.TemporaryDirectory(prefix="darbi-global-") as tmp:
        env = dict(os.environ)
        env.update({
            "DARBI_ENV": "development",
            "DARBI_OTP_PEPPER": "test-only-pepper",
            "DARBI_DEFAULT_COUNTRY_CODE": "+971",
            "DARBI_CURRENCY": "AED",
            "DARBI_CURRENCY_SYMBOL": "د.إ",
            "DARBI_LOCALE": "ar_AE",
            "OSRM_BASE_URL": "http://127.0.0.1:9",
            "NOMINATIM_BASE_URL": "http://127.0.0.1:9",
            "PHOTON_BASE_URL": "http://127.0.0.1:9",
        })
        env.pop("GOOGLE_MAPS_API_KEY", None)
        proc = subprocess.Popen(
            [sys.executable, "-m", "darbi_server", "--host", "127.0.0.1",
             "--port", str(port), "--db", str(Path(tmp) / "global.db")],
            cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        try:
            assert wait_for_server(base, timeout_sec=15.0)

            status, body, _ = api_request("GET", "/api/v1/config/public", base_url=base)
            assert status == 200, body
            data = body["data"]
            assert data["default_country_code"] == "+971"
            assert data["currency"] == "AED"
            assert data["currency_symbol"] == "د.إ"
            assert data["locale"] == "ar_AE"

            # Local AE format logs in and is stored as E.164.
            token, auth = login_customer(phone="0501234567", base_url=base)
            assert auth["user"]["phone"] == "+971501234567"

            # New wallet + pricing use the configured currency.
            status, body, _ = api_request("GET", "/api/v1/customer/wallet", base_url=base, token=token)
            assert status == 200, body
            assert body["data"]["currency"] == "AED"

            status, body, _ = api_request(
                "POST", "/api/v1/customer/taxi/estimate-fares", base_url=base, token=token,
                json_body={
                    "pickup_lat": 25.2048, "pickup_lng": 55.2708,
                    "dropoff_lat": 25.1972, "dropoff_lng": 55.2744,
                },
            )
            assert status == 200, body
            categories = body["data"]["categories"] if isinstance(body["data"], dict) else body["data"]
            assert categories and all(c.get("currency") == "AED" for c in categories), body

            # Env takes precedence over the admin currency setting, and
            # admin settings report the resolved (env) values.
            admin_token, _ = login_admin(base_url=base)
            status, body, _ = api_request(
                "PUT", "/api/v1/admin/settings", base_url=base, token=admin_token,
                json_body={"currency": "USD"},
            )
            assert status == 200, body
            assert body["data"]["settings"]["currency"] == "AED"
            assert body["data"]["settings"]["default_country_code"] == "+971"
            status, body, _ = api_request("GET", "/api/v1/config/public", base_url=base)
            assert body["data"]["currency"] == "AED"

            # Invalid admin currency is rejected, not stored.
            status, body, _ = api_request(
                "PUT", "/api/v1/admin/settings", base_url=base, token=admin_token,
                json_body={"currency": "DINAR"},
            )
            assert status == 422, body
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()


# --- web: config-driven formatting ------------------------------------------

def test_web_apps_use_shared_global_config() -> None:
    shared = (WEB_PREVIEW_DIR / "darbi-config.js").read_text(encoding="utf-8")
    assert "DarbiConfig" in shared
    assert "Intl.NumberFormat" in shared
    assert "normalizePhone" in shared
    for name in ("index.html", "captain.html", "admin.html"):
        html = (WEB_PREVIEW_DIR / name).read_text(encoding="utf-8")
        assert "darbi-config.js" in html, name
        assert "DarbiConfig" in html, name
        assert "formatMoney" in html, name
        # No hard-coded IQD formatter remains.
        assert "fmtIQD" not in html and "formatIQD" not in html, name
    for name in ("index.html", "captain.html"):
        html = (WEB_PREVIEW_DIR / name).read_text(encoding="utf-8")
        assert "data-darbi-country-code" in html, name
        assert "data-darbi-phone-input" in html, name
