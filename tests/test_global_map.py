"""Global coordinates, configurable service area, and worldwide map search.

Default DARBI_SERVICE_AREA is global: Dubai/London/New York service
requests are accepted. An operator-configured bbox restricts service
requests (only) to that area. Invalid coordinates are always rejected.
"""

from __future__ import annotations

import math
import os
import subprocess
import sys
import tempfile
import urllib.parse
from pathlib import Path

import pytest

from helpers import api_request, login_customer, wait_for_server

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from darbi_server import maps  # noqa: E402
from darbi_server.config import in_service_area, map_country_codes, service_area_bbox  # noqa: E402
from darbi_server.http_utils import ApiError, require_in_service_area, validate_lat_lng  # noqa: E402

DUBAI = (25.2048, 55.2708)
LONDON = (51.5074, -0.1278)
NEW_YORK = (40.7128, -74.0060)
BAGHDAD = (33.3152, 44.3661)


# --- unit: coordinate validation -----------------------------------------

@pytest.mark.parametrize("lat,lng", [DUBAI, LONDON, NEW_YORK, BAGHDAD, (0.0, 0.0), (-90.0, -180.0), (90.0, 180.0), ("51.5074", "-0.1278")])
def test_validate_lat_lng_accepts_global_coordinates(lat, lng) -> None:
    out_lat, out_lng = validate_lat_lng(lat, lng)
    assert out_lat == float(lat) and out_lng == float(lng)


@pytest.mark.parametrize("lat,lng", [
    (90.0001, 0.0), (-90.0001, 0.0), (0.0, 180.0001), (0.0, -180.0001),
    (math.nan, 0.0), (0.0, math.inf), ("nan", 0.0), ("inf", 0.0),
    ("abc", 0.0), (None, 0.0), (0.0, None), (True, 0.0), (0.0, False), ("", 0.0),
])
def test_validate_lat_lng_rejects_invalid_coordinates(lat, lng) -> None:
    with pytest.raises(ApiError) as exc:
        validate_lat_lng(lat, lng)
    assert exc.value.status == 422


# --- unit: service-area configuration ------------------------------------

def test_service_area_defaults_to_global(monkeypatch) -> None:
    monkeypatch.delenv("DARBI_SERVICE_AREA", raising=False)
    assert service_area_bbox() is None
    for lat, lng in (DUBAI, LONDON, NEW_YORK, BAGHDAD):
        assert in_service_area(lat, lng)
        require_in_service_area(lat, lng)  # must not raise
    monkeypatch.setenv("DARBI_SERVICE_AREA", "global")
    assert service_area_bbox() is None


def test_configured_bbox_restricts_service_area(monkeypatch) -> None:
    monkeypatch.setenv("DARBI_SERVICE_AREA", "bbox:29.0,38.8,37.5,48.6")  # Iraq
    assert service_area_bbox() == (29.0, 38.8, 37.5, 48.6)
    assert in_service_area(*BAGHDAD)
    for lat, lng in (DUBAI, LONDON, NEW_YORK):
        assert not in_service_area(lat, lng)
        with pytest.raises(ApiError) as exc:
            require_in_service_area(lat, lng)
        assert exc.value.status == 422
        assert exc.value.code == "OUTSIDE_SERVICE_AREA"


def test_antimeridian_bbox(monkeypatch) -> None:
    monkeypatch.setenv("DARBI_SERVICE_AREA", "bbox:-20,170,-10,-170")  # Fiji area
    assert in_service_area(-17.0, 178.0)
    assert in_service_area(-17.0, -179.0)
    assert not in_service_area(-17.0, 0.0)


@pytest.mark.parametrize("raw", ["bbox:1,2,3", "bbox:a,b,c,d", "bbox:40,0,30,10", "bbox:0,0,91,10", "bbox:0,0,10,181", "iraq"])
def test_invalid_service_area_config_fails_closed(monkeypatch, raw) -> None:
    monkeypatch.setenv("DARBI_SERVICE_AREA", raw)
    with pytest.raises(ValueError):
        service_area_bbox()


def test_map_country_codes_config(monkeypatch) -> None:
    monkeypatch.delenv("DARBI_MAP_COUNTRY_CODES", raising=False)
    assert map_country_codes() == []  # worldwide by default
    monkeypatch.setenv("DARBI_MAP_COUNTRY_CODES", "iq,ae")
    assert map_country_codes() == ["iq", "ae"]
    monkeypatch.setenv("DARBI_MAP_COUNTRY_CODES", "iraq")
    with pytest.raises(ValueError):
        map_country_codes()


# --- unit: map search has no Iraq-only bias -------------------------------

def _capture_search(monkeypatch, query, lat, lng, env=None):
    urls: list[str] = []

    def fake_get(url, timeout=4.5, headers=None):
        urls.append(url)
        if "nominatim" in url or "/search?" in url:
            return [{"name": "Somewhere", "display_name": "Somewhere, Earth", "lat": "51.5", "lon": "-0.12"}]
        return {}

    monkeypatch.setattr(maps, "GOOGLE_MAPS_API_KEY", "")
    monkeypatch.setattr(maps, "_http_get_json", fake_get)
    monkeypatch.setattr(maps, "_cache_get", lambda conn, key: None)
    monkeypatch.setattr(maps, "_cache_set", lambda *a, **k: None)
    monkeypatch.setattr(maps, "_nominatim_throttle", lambda: None)
    monkeypatch.delenv("DARBI_MAP_COUNTRY_CODES", raising=False)
    for k, v in (env or {}).items():
        monkeypatch.setenv(k, v)
    out = maps.search_places(None, query, lat, lng)  # type: ignore[arg-type]
    return out, urls


def test_search_places_worldwide_by_default(monkeypatch) -> None:
    out, urls = _capture_search(monkeypatch, "Big Ben", *LONDON)
    assert out["results"] and out["source"] == "nominatim"
    qs = urllib.parse.parse_qs(urllib.parse.urlparse(urls[0]).query)
    assert "countrycodes" not in qs  # no Iraq-only restriction
    assert qs["bounded"] == ["0"]  # bias only, never restrict


def test_search_places_zero_coordinates_not_moved_to_baghdad(monkeypatch) -> None:
    _, urls = _capture_search(monkeypatch, "Null Island", 0.0, 0.0)
    qs = urllib.parse.parse_qs(urllib.parse.urlparse(urls[0]).query)
    viewbox = [float(v) for v in qs["viewbox"][0].split(",")]
    assert viewbox == [-0.5, 0.5, 0.5, -0.5]


def test_search_places_country_codes_only_when_configured(monkeypatch) -> None:
    _, urls = _capture_search(monkeypatch, "المنصور", *BAGHDAD, env={"DARBI_MAP_COUNTRY_CODES": "iq"})
    qs = urllib.parse.parse_qs(urllib.parse.urlparse(urls[0]).query)
    assert qs["countrycodes"] == ["iq"]


# --- API: global service requests on the default (global) server ----------

@pytest.mark.parametrize("pickup,dropoff,label", [
    (DUBAI, (25.1972, 55.2744), "Dubai"),
    (LONDON, (51.5155, -0.0922), "London"),
    (NEW_YORK, (40.7614, -73.9776), "New York"),
])
def test_estimate_fares_accepts_global_cities(pickup, dropoff, label) -> None:
    token, _ = login_customer()
    status, body, _ = api_request(
        "POST", "/api/v1/customer/taxi/estimate-fares", token=token,
        json_body={
            "pickup_lat": pickup[0], "pickup_lng": pickup[1],
            "dropoff_lat": dropoff[0], "dropoff_lng": dropoff[1],
        },
    )
    assert status == 200, f"{label}: {body}"
    assert body["data"]["categories"]


def test_delivery_estimate_accepts_global_cities() -> None:
    token, _ = login_customer()
    status, body, _ = api_request(
        "POST", "/api/v1/customer/delivery/estimate", token=token,
        json_body={
            "pickup_lat": LONDON[0], "pickup_lng": LONDON[1],
            "dropoff_lat": 51.5155, "dropoff_lng": -0.0922,
            "package_type": "small_box",
        },
    )
    assert status == 200, body


@pytest.mark.parametrize("bad", [
    {"pickup_lat": 91.0, "pickup_lng": 0.0},
    {"pickup_lat": 0.0, "pickup_lng": -181.0},
    {"pickup_lat": "abc", "pickup_lng": 0.0},
    {"pickup_lat": None, "pickup_lng": 0.0},
    {"pickup_lat": True, "pickup_lng": 0.0},
])
def test_estimate_fares_rejects_invalid_coordinates(bad) -> None:
    token, _ = login_customer()
    status, body, _ = api_request(
        "POST", "/api/v1/customer/taxi/estimate-fares", token=token,
        json_body={**bad, "dropoff_lat": LONDON[0], "dropoff_lng": LONDON[1]},
    )
    assert status == 422, body


def test_maps_reverse_and_route_global() -> None:
    status, body, _ = api_request("GET", f"/api/v1/maps/reverse?lat={LONDON[0]}&lng={LONDON[1]}")
    assert status == 200 and body["data"]["address"]
    status, body, _ = api_request(
        "POST", "/api/v1/maps/route",
        json_body={
            "pickup_lat": DUBAI[0], "pickup_lng": DUBAI[1],
            "dropoff_lat": 25.1972, "dropoff_lng": 55.2744,
        },
    )
    assert status == 200 and float(body["data"]["distance_km"]) > 0


def test_maps_search_partial_or_zero_coordinates() -> None:
    status, body, _ = api_request("GET", "/api/v1/maps/search?q=London&lat=51.5074")
    assert status == 422, body  # lat without lng
    status, body, _ = api_request("GET", "/api/v1/maps/search?q=Greenwich&lat=0&lng=0")
    assert status == 200, body


def test_public_config_reports_global_service_area() -> None:
    status, body, _ = api_request("GET", "/api/v1/config/public")
    assert status == 200
    assert body["data"]["service_area"] == {"mode": "global", "bbox": None}


# --- API: operator-restricted server rejects outside, accepts inside -----

def test_restricted_service_area_server() -> None:
    port = 18087
    base = f"http://127.0.0.1:{port}"
    with tempfile.TemporaryDirectory(prefix="darbi-restricted-") as tmp:
        env = dict(os.environ)
        env.update({
            "DARBI_ENV": "development",
            "DARBI_OTP_PEPPER": "test-only-pepper",
            "DARBI_SERVICE_AREA": "bbox:29.0,38.8,37.5,48.6",
            "OSRM_BASE_URL": "http://127.0.0.1:9",
            "NOMINATIM_BASE_URL": "http://127.0.0.1:9",
            "PHOTON_BASE_URL": "http://127.0.0.1:9",
        })
        env.pop("GOOGLE_MAPS_API_KEY", None)
        proc = subprocess.Popen(
            [sys.executable, "-m", "darbi_server", "--host", "127.0.0.1",
             "--port", str(port), "--db", str(Path(tmp) / "restricted.db")],
            cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        try:
            assert wait_for_server(base, timeout_sec=15.0)
            token, _ = login_customer(base_url=base)

            status, body, _ = api_request(
                "POST", "/api/v1/customer/taxi/estimate-fares", base_url=base, token=token,
                json_body={
                    "pickup_lat": DUBAI[0], "pickup_lng": DUBAI[1],
                    "dropoff_lat": 25.1972, "dropoff_lng": 55.2744,
                },
            )
            assert status == 422, body
            assert body.get("code") == "OUTSIDE_SERVICE_AREA"

            status, body, _ = api_request(
                "POST", "/api/v1/customer/taxi/estimate-fares", base_url=base, token=token,
                json_body={
                    "pickup_lat": BAGHDAD[0], "pickup_lng": BAGHDAD[1],
                    "dropoff_lat": 33.3050, "dropoff_lng": 44.4250,
                },
            )
            assert status == 200, body

            status, body, _ = api_request("GET", "/api/v1/config/public", base_url=base)
            assert status == 200
            assert body["data"]["service_area"]["mode"] == "bbox"
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
