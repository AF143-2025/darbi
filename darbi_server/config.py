"""Configuration and canonical state-machine constants for DARBI server."""

import math
import os
import re
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BASE_DIR.parent
WEB_PREVIEW_DIR = PROJECT_ROOT / "web_preview"
DEFAULT_DB_PATH = str(BASE_DIR / "darbi.db")

GOOGLE_MAPS_API_KEY = os.environ.get("GOOGLE_MAPS_API_KEY", "").strip()
OSRM_BASE_URL = os.environ.get("OSRM_BASE_URL", "https://router.project-osrm.org")
NOMINATIM_BASE_URL = os.environ.get("NOMINATIM_BASE_URL", "https://nominatim.openstreetmap.org")
PHOTON_BASE_URL = os.environ.get("PHOTON_BASE_URL", "https://photon.komoot.io")


def env_name() -> str:
    """Deployment environment: development (default), staging, or production."""
    return os.environ.get("DARBI_ENV", "development").strip().lower() or "development"


def is_production() -> bool:
    return env_name() in ("production", "prod")


def env_flag(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def seed_demo_data() -> bool:
    """Demo captain/coupons/shops are seeded outside production unless disabled."""
    return (not is_production()) and env_flag("DARBI_SEED_DEMO_DATA", default=True)


def cors_allowed_origins() -> list[str]:
    raw = os.environ.get("DARBI_CORS_ORIGINS", "").strip()
    if raw:
        return [o.strip().rstrip("/") for o in raw.split(",") if o.strip()]
    # Same-origin web apps need no CORS. Development keeps the historic
    # permissive behaviour for local Flutter/web tooling; production does not.
    return [] if is_production() else ["*"]


def trust_proxy_headers() -> bool:
    """Only honour X-Forwarded-For behind a proxy the operator controls."""
    return env_flag("DARBI_TRUST_PROXY", default=False)


# --- Global map / service area -------------------------------------------
# Coordinates are validated globally (lat -90..90, lng -180..180). By
# default DARBI serves the whole world: DARBI_SERVICE_AREA is unset/empty
# or "global". An operator who launches in one region can restrict
# *service requests* (taxi/order/parcel) to a bounding box, e.g.
#   DARBI_SERVICE_AREA=bbox:29.0,38.8,37.5,48.6   # min_lat,min_lng,max_lat,max_lng
# A bbox whose min_lng > max_lng crosses the antimeridian (e.g. Fiji).
# Invalid values raise ValueError so the server fails closed at startup
# instead of silently serving (or rejecting) the wrong area.

ServiceAreaBBox = tuple[float, float, float, float]  # min_lat, min_lng, max_lat, max_lng


def service_area_bbox() -> ServiceAreaBBox | None:
    """Configured service-area bbox, or None for global (no restriction)."""
    raw = os.environ.get("DARBI_SERVICE_AREA", "").strip()
    if not raw or raw.lower() in ("global", "world", "*", "none"):
        return None
    spec = raw[5:].strip() if raw.lower().startswith("bbox:") else raw
    parts = [p.strip() for p in spec.split(",")]
    if len(parts) != 4:
        raise ValueError(
            "DARBI_SERVICE_AREA must be 'global' or "
            "'bbox:min_lat,min_lng,max_lat,max_lng'"
        )
    try:
        min_lat, min_lng, max_lat, max_lng = (float(p) for p in parts)
    except ValueError as exc:
        raise ValueError("DARBI_SERVICE_AREA bbox values must be numbers") from exc
    if not all(math.isfinite(v) for v in (min_lat, min_lng, max_lat, max_lng)):
        raise ValueError("DARBI_SERVICE_AREA bbox values must be finite")
    if not (-90.0 <= min_lat <= 90.0 and -90.0 <= max_lat <= 90.0):
        raise ValueError("DARBI_SERVICE_AREA latitudes must be within -90..90")
    if not (-180.0 <= min_lng <= 180.0 and -180.0 <= max_lng <= 180.0):
        raise ValueError("DARBI_SERVICE_AREA longitudes must be within -180..180")
    if min_lat >= max_lat:
        raise ValueError("DARBI_SERVICE_AREA min_lat must be below max_lat")
    if min_lng == max_lng:
        raise ValueError("DARBI_SERVICE_AREA min_lng and max_lng must differ")
    return (min_lat, min_lng, max_lat, max_lng)


def in_service_area(lat: float, lng: float) -> bool:
    """True when (lat, lng) is inside the configured area (always, if global)."""
    bbox = service_area_bbox()
    if bbox is None:
        return True
    min_lat, min_lng, max_lat, max_lng = bbox
    if not (min_lat <= lat <= max_lat):
        return False
    if min_lng <= max_lng:
        return min_lng <= lng <= max_lng
    # Antimeridian-crossing bbox, e.g. min_lng=170, max_lng=-170.
    return lng >= min_lng or lng <= max_lng


def map_country_codes() -> list[str]:
    """Optional ISO country codes biasing/restricting place search.

    Unset/empty (default) searches worldwide. Set e.g.
    DARBI_MAP_COUNTRY_CODES=iq or =iq,ae to limit Nominatim results and
    bias Google Places to that region.
    """
    raw = os.environ.get("DARBI_MAP_COUNTRY_CODES", "").strip().lower()
    if not raw:
        return []
    codes = [c.strip() for c in raw.split(",") if c.strip()]
    if not all(re.fullmatch(r"[a-z]{2}", c) for c in codes):
        raise ValueError("DARBI_MAP_COUNTRY_CODES must be comma-separated ISO 3166-1 alpha-2 codes")
    return codes


def map_language() -> str:
    """Preferred language for map provider results (default Arabic UI)."""
    return os.environ.get("DARBI_MAP_LANGUAGE", "ar").strip() or "ar"

OTP_TTL_SECONDS = 300
OTP_MAX_ATTEMPTS = 5
OTP_RATE_LIMIT_MAX = 5
OTP_RATE_LIMIT_WINDOW_SECONDS = 600
LOCATION_STALE_MINUTES = 5

ACTIVE_TRIP_STATUSES = (
    "pending",
    "accepted",
    "arriving",
    "arrived",
    "waiting",
    "in_progress",
    "completed",
)

CAPTAIN_BUSY_STATUSES = (
    "accepted",
    "arriving",
    "arrived",
    "waiting",
    "in_progress",
    "completed",
)

CANCELLABLE_TRIP_STATUSES = (
    "pending",
    "accepted",
    "arriving",
    "arrived",
    "waiting",
)

TERMINAL_OR_SETTLED_STATUSES = (
    "payment_confirmed",
    "cancelled",
    "no_driver_found",
)

ALLOWED_TRIP_TRANSITIONS = {
    "pending": {"accepted", "cancelled", "no_driver_found"},
    "accepted": {"arriving", "cancelled"},
    "arriving": {"arrived", "cancelled"},
    "arrived": {"waiting", "in_progress", "cancelled"},
    "waiting": {"in_progress", "cancelled"},
    "in_progress": {"completed"},
    "completed": {"payment_confirmed"},
    "payment_confirmed": set(),
    "cancelled": set(),
    "no_driver_found": set(),
}

ALLOWED_PAYMENT_METHODS = ("cash", "wallet", "zain_cash", "qi_card")
ALLOWED_ROLES = ("customer", "captain", "admin", "dispatcher")
ALLOWED_GATEWAYS = ("zain_cash", "qi_card", "mastercard", "voucher")
ALLOWED_PAYOUT_GATEWAYS = ("zain_cash", "qi_card", "bank_transfer")
