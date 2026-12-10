"""Cached geocoding, reverse geocoding, and road routing proxy (OSRM/Nominatim/Photon + optional Google Maps API)."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import timedelta
from typing import Any

from .config import (
    GOOGLE_MAPS_API_KEY,
    NOMINATIM_BASE_URL,
    OSRM_BASE_URL,
    PHOTON_BASE_URL,
    map_country_codes,
    map_language,
)
from .db import write_tx
from .pricing import estimate_duration_mins, haversine_km
from .security import parse_iso, utc_now, utc_now_iso

_nominatim_lock = threading.Lock()
_last_nominatim_ts = 0.0

BAGHDAD_FALLBACK_PLACES = [
    {"title": "ساحة كهرمانة - الكرادة", "address": "بغداد، الكرادة، ساحة كهرمانة", "lat": 33.3050, "lng": 44.4250},
    {"title": "مول المنصور - المنصور", "address": "بغداد، المنصور، شارع 14 رمضان", "lat": 33.3128, "lng": 44.3615},
    {"title": "مطار بغداد الدولي", "address": "بغداد، طريق المطار، صالة المسافرين", "lat": 33.2625, "lng": 44.2344},
    {"title": "جامعة بغداد - الجادرية", "address": "بغداد، الجادرية، مجمع جامعة بغداد", "lat": 33.2750, "lng": 44.3800},
    {"title": "ساحة الفردوس", "address": "بغداد، الكرادة، ساحة الفردوس", "lat": 33.3120, "lng": 44.4210},
    {"title": "مول بغداد - الحارثية", "address": "بغداد، الحارثية، شارع الكندي", "lat": 33.3080, "lng": 44.3650},
    {"title": "ساحة الزهراء - الكاظمية", "address": "بغداد، الكاظمية المقدسة", "lat": 33.3850, "lng": 44.3450},
    {"title": "شارع الربيعي - زيونة", "address": "بغداد، زيونة، شارع الربيعي", "lat": 33.3300, "lng": 44.4500},
]


def _http_get_json(url: str, timeout: float = 4.5, headers: dict[str, str] | None = None) -> Any:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "DARBI-Platform/1.0 (contact@darbi.iq)",
            "Accept": "application/json",
            **(headers or {}),
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read(2_000_000).decode("utf-8"))


def _http_post_json(url: str, payload: dict[str, Any], timeout: float = 5.0, headers: dict[str, str] | None = None) -> Any:
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={
            "User-Agent": "DARBI-Platform/1.0",
            "Content-Type": "application/json",
            "Accept": "application/json",
            **(headers or {}),
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read(2_000_000).decode("utf-8"))


def _cache_get(conn: sqlite3.Connection, cache_key: str) -> Any | None:
    row = conn.execute("SELECT payload, expires_at FROM maps_cache WHERE cache_key = ?", (cache_key,)).fetchone()
    if not row:
        return None
    exp = parse_iso(row["expires_at"])
    if exp and utc_now() > exp:
        return None
    try:
        return json.loads(row["payload"])
    except json.JSONDecodeError:
        return None


def _cache_set(conn: sqlite3.Connection, cache_key: str, kind: str, payload: Any, ttl_hours: int = 24) -> None:
    now = utc_now()
    expires = (now + timedelta(hours=ttl_hours)).strftime("%Y-%m-%dT%H:%M:%SZ")
    sql = """
        INSERT OR REPLACE INTO maps_cache (cache_key, kind, payload, expires_at, created_at)
        VALUES (?, ?, ?, ?, ?)
    """
    params = (cache_key, kind, json.dumps(payload, ensure_ascii=False), expires, now.strftime("%Y-%m-%dT%H:%M:%SZ"))
    try:
        conn.execute("DELETE FROM maps_cache WHERE expires_at < ?", (now.strftime("%Y-%m-%dT%H:%M:%SZ"),))
    except Exception:
        pass
    try:
        if getattr(conn, "in_transaction", False):
            # Never nest BEGIN IMMEDIATE inside an active transaction (avoids SQLite OperationalError + outer ROLLBACK)
            conn.execute("SAVEPOINT darbi_maps_cache")
            try:
                conn.execute(sql, params)
                conn.execute("RELEASE SAVEPOINT darbi_maps_cache")
            except Exception:
                conn.execute("ROLLBACK TO SAVEPOINT darbi_maps_cache")
                conn.execute("RELEASE SAVEPOINT darbi_maps_cache")
        else:
            with write_tx(conn):
                conn.execute(sql, params)
    except Exception:
        pass


def _nominatim_throttle() -> None:
    global _last_nominatim_ts
    with _nominatim_lock:
        elapsed = time.monotonic() - _last_nominatim_ts
        if elapsed < 1.05:
            time.sleep(1.05 - elapsed)
        _last_nominatim_ts = time.monotonic()


def search_places(conn: sqlite3.Connection, query: str, lat: float | None = None, lng: float | None = None) -> dict[str, Any]:
    """Worldwide place search.

    No country is baked in: providers are queried globally, optionally
    biased toward the caller's (lat, lng) when supplied, and only
    restricted when the operator sets DARBI_MAP_COUNTRY_CODES.
    """
    clean_q = (query or "").strip()
    if len(clean_q) < 2:
        return {"results": [], "source": "none"}

    country_codes = map_country_codes()
    language = map_language()
    # NB: `lat or <default>` would silently move 0.0 (equator/Greenwich)
    # searches to Baghdad; only None means "no bias point".
    bias = f"{round(lat, 2)}:{round(lng, 2)}" if lat is not None and lng is not None else "global"
    cache_key = f"search:{clean_q.lower()}:{bias}:{','.join(country_codes) or 'world'}:{language}"
    cached = _cache_get(conn, cache_key)
    if cached is not None:
        return cached

    results: list[dict[str, Any]] = []
    source = "fallback"

    if GOOGLE_MAPS_API_KEY:
        try:
            params_dict: dict[str, Any] = {
                "query": clean_q,
                "key": GOOGLE_MAPS_API_KEY,
                "language": language,
            }
            if len(country_codes) == 1:
                params_dict["region"] = country_codes[0]
            if lat is not None and lng is not None:
                params_dict["location"] = f"{lat},{lng}"
                params_dict["radius"] = 50000
            params = urllib.parse.urlencode(params_dict)
            data = _http_get_json(f"https://maps.googleapis.com/maps/api/place/textsearch/json?{params}", timeout=4.5)
            for item in data.get("results", [])[:8]:
                loc = item.get("geometry", {}).get("location", {})
                if "lat" in loc and "lng" in loc:
                    results.append({
                        "title": item.get("name", clean_q),
                        "address": item.get("formatted_address", item.get("name", clean_q)),
                        "lat": float(loc["lat"]),
                        "lng": float(loc["lng"]),
                    })
            if results:
                source = "google_places"
        except Exception:
            results = []

    if not results:
        try:
            _nominatim_throttle()
            params_dict = {
                "q": clean_q,
                "format": "jsonv2",
                "limit": 8,
                "addressdetails": 1,
                "accept-language": f"{language},en",
            }
            if country_codes:
                params_dict["countrycodes"] = ",".join(country_codes)
            if lat is not None and lng is not None:
                # Bias (bounded=0), never restrict, toward the caller.
                params_dict["viewbox"] = (
                    f"{max(-180.0, lng - 0.5)},{min(90.0, lat + 0.5)},"
                    f"{min(180.0, lng + 0.5)},{max(-90.0, lat - 0.5)}"
                )
                params_dict["bounded"] = 0
            params = urllib.parse.urlencode(params_dict)
            data = _http_get_json(f"{NOMINATIM_BASE_URL}/search?{params}", timeout=4.5)
            for item in data:
                results.append({
                    "title": item.get("name") or item.get("display_name", "").split(",")[0].strip(),
                    "address": item.get("display_name", ""),
                    "lat": float(item["lat"]),
                    "lng": float(item["lon"]),
                })
            if results:
                source = "nominatim"
        except Exception:
            results = []

    if not results:
        try:
            # Photon only supports de/en/fr/it; omit lang otherwise (local names).
            params_dict = {"q": clean_q, "limit": 8}
            if language in ("de", "en", "fr", "it"):
                params_dict["lang"] = language
            if lat is not None and lng is not None:
                params_dict["lat"] = lat
                params_dict["lon"] = lng
            params = urllib.parse.urlencode(params_dict)
            data = _http_get_json(f"{PHOTON_BASE_URL}/api/?{params}", timeout=4.5)
            for feat in data.get("features", []):
                coords = feat.get("geometry", {}).get("coordinates", [])
                props = feat.get("properties", {})
                if len(coords) >= 2:
                    label_parts = [props.get("name"), props.get("street"), props.get("city"), props.get("country")]
                    addr = "، ".join([p for p in label_parts if p])
                    results.append({
                        "title": props.get("name") or addr or clean_q,
                        "address": addr or clean_q,
                        "lat": float(coords[1]),
                        "lng": float(coords[0]),
                    })
            if results:
                source = "photon"
        except Exception:
            results = []

    if not results:
        # Offline/demo fallback: known Baghdad places, text-matched only,
        # and never presented to a caller known to be far from Baghdad.
        near_baghdad = (
            lat is None or lng is None
            or haversine_km(lat, lng, 33.3152, 44.3661) <= 100.0
        )
        if near_baghdad:
            ql = clean_q.lower()
            for item in BAGHDAD_FALLBACK_PLACES:
                if ql in item["title"].lower() or ql in item["address"].lower():
                    results.append(dict(item))
        # Never present unrelated places as search results.
        source = "local_baghdad_fallback" if results else "none"

    out = {"results": results, "source": source}
    if source != "local_baghdad_fallback":
        _cache_set(conn, cache_key, "search", out, ttl_hours=24)
    return out


def reverse_geocode(conn: sqlite3.Connection, lat: float, lng: float) -> dict[str, Any]:
    cache_key = f"rev:{round(lat, 4)}:{round(lng, 4)}"
    cached = _cache_get(conn, cache_key)
    if cached is not None:
        return cached

    address = None
    source = "fallback"

    if GOOGLE_MAPS_API_KEY:
        try:
            params = urllib.parse.urlencode({
                "latlng": f"{lat},{lng}",
                "key": GOOGLE_MAPS_API_KEY,
                "language": map_language(),
            })
            data = _http_get_json(f"https://maps.googleapis.com/maps/api/geocode/json?{params}", timeout=4.5)
            if data.get("results"):
                address = data["results"][0].get("formatted_address")
                source = "google_geocoding"
        except Exception:
            address = None

    if not address:
        try:
            _nominatim_throttle()
            params = urllib.parse.urlencode({
                "lat": lat,
                "lon": lng,
                "format": "jsonv2",
                "accept-language": f"{map_language()},en",
            })
            data = _http_get_json(f"{NOMINATIM_BASE_URL}/reverse?{params}", timeout=4.5)
            addr_obj = data.get("address", {})
            parts = [
                addr_obj.get("road") or addr_obj.get("neighbourhood") or addr_obj.get("suburb"),
                addr_obj.get("city") or addr_obj.get("town") or addr_obj.get("state"),
            ]
            short_addr = "، ".join([p for p in parts if p])
            address = short_addr or data.get("display_name")
            if address:
                source = "nominatim"
        except Exception:
            address = None

    if not address:
        nearest = min(
            BAGHDAD_FALLBACK_PLACES,
            key=lambda p: haversine_km(lat, lng, p["lat"], p["lng"]),
        )
        dist = haversine_km(lat, lng, nearest["lat"], nearest["lng"])
        address = f"قرب {nearest['title']}" if dist < 3.0 else f"({lat:.4f}, {lng:.4f})"
        source = "coordinate_fallback"

    out = {"lat": lat, "lng": lng, "address": address, "source": source}
    if source in ("google_geocoding", "nominatim"):
        _cache_set(conn, cache_key, "reverse", out, ttl_hours=48)
    return out


def compute_route(
    conn: sqlite3.Connection,
    pickup_lat: float,
    pickup_lng: float,
    dropoff_lat: float,
    dropoff_lng: float,
) -> dict[str, Any]:
    cache_key = f"route:{round(pickup_lat, 4)},{round(pickup_lng, 4)}->{round(dropoff_lat, 4)},{round(dropoff_lng, 4)}"
    cached = _cache_get(conn, cache_key)
    if cached is not None:
        return cached

    if GOOGLE_MAPS_API_KEY:
        try:
            payload = {
                "origin": {"location": {"latLng": {"latitude": pickup_lat, "longitude": pickup_lng}}},
                "destination": {"location": {"latLng": {"latitude": dropoff_lat, "longitude": dropoff_lng}}},
                "travelMode": "DRIVE",
                "routingPreference": "TRAFFIC_AWARE",
            }
            data = _http_post_json(
                "https://routes.googleapis.com/directions/v2:computeRoutes",
                payload,
                timeout=5.0,
                headers={
                    "X-Goog-Api-Key": GOOGLE_MAPS_API_KEY,
                    "X-Goog-FieldMask": "routes.duration,routes.distanceMeters,routes.polyline.encodedPolyline",
                },
            )
            routes = data.get("routes", [])
            if routes:
                r0 = routes[0]
                dist_km = round(float(r0.get("distanceMeters", 0)) / 1000.0, 2)
                dur_str = str(r0.get("duration", "0s")).rstrip("s")
                dur_min = max(3, round(float(dur_str) / 60.0))
                out = {
                    "distance_km": dist_km,
                    "duration_min": dur_min,
                    "geometry": [[pickup_lat, pickup_lng], [dropoff_lat, dropoff_lng]],
                    "encoded_polyline": r0.get("polyline", {}).get("encodedPolyline"),
                    "route_source": "google_routes",
                }
                _cache_set(conn, cache_key, "route", out, ttl_hours=12)
                return out
        except Exception:
            pass

    try:
        url = (
            f"{OSRM_BASE_URL}/route/v1/driving/"
            f"{pickup_lng},{pickup_lat};{dropoff_lng},{dropoff_lat}"
            "?overview=full&geometries=geojson&steps=false"
        )
        data = _http_get_json(url, timeout=4.5)
        if data.get("code") == "Ok" and data.get("routes"):
            r0 = data["routes"][0]
            dist_km = round(float(r0["distance"]) / 1000.0, 2)
            dur_min = max(3, round(float(r0["duration"]) / 60.0))
            coords = r0.get("geometry", {}).get("coordinates", [])
            latlng_poly = [[float(c[1]), float(c[0])] for c in coords if len(c) >= 2]
            if not latlng_poly:
                latlng_poly = [[pickup_lat, pickup_lng], [dropoff_lat, dropoff_lng]]
            out = {
                "distance_km": dist_km,
                "duration_min": dur_min,
                "geometry": latlng_poly,
                "route_source": "osrm",
            }
            _cache_set(conn, cache_key, "route", out, ttl_hours=12)
            return out
    except Exception:
        pass

    straight_km = haversine_km(pickup_lat, pickup_lng, dropoff_lat, dropoff_lng)
    road_est_km = round(max(0.5, straight_km * 1.3), 2)
    dur_min = estimate_duration_mins(road_est_km)
    return {
        "distance_km": road_est_km,
        "duration_min": dur_min,
        "geometry": [[pickup_lat, pickup_lng], [dropoff_lat, dropoff_lng]],
        "route_source": "fallback_estimate",
    }
