"""Configuration and canonical state-machine constants for DARBI server."""

import os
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
