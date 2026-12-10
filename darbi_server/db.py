"""SQLite WAL connection manager, schema creation, and idempotent non-dummy seeder."""

from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from typing import Iterator

from .config import (
    DEFAULT_DB_PATH,
    app_locale,
    currency_code,
    currency_env_override,
    currency_symbol,
    country_code_env_override,
    currency_symbol_env_override,
    default_country_code,
    normalize_country_code,
    is_production,
    locale_env_override,
    normalize_currency_code,
    normalize_locale,
    seed_demo_data,
)
from .security import hash_password, utc_now_iso

SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    phone TEXT NOT NULL UNIQUE,
    email TEXT UNIQUE,
    password_hash TEXT,
    avatar TEXT,
    role TEXT NOT NULL DEFAULT 'customer' CHECK (role IN ('customer', 'captain', 'admin', 'dispatcher')),
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'inactive', 'suspended', 'pending_verification')),
    rating REAL NOT NULL DEFAULT 5.0,
    locale TEXT NOT NULL DEFAULT 'ar',
    fcm_token TEXT,
    phone_verified_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    deleted_at TEXT
);

CREATE TABLE IF NOT EXISTS auth_tokens (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role TEXT NOT NULL,
    name TEXT NOT NULL DEFAULT 'api',
    token_hash TEXT NOT NULL UNIQUE,
    last_used_at TEXT,
    expires_at TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS otp_codes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    phone TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('customer', 'captain')),
    code_hash TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    expires_at TEXT NOT NULL,
    verified_at TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_otp_phone_role ON otp_codes(phone, role, created_at);

CREATE TABLE IF NOT EXISTS registration_grants (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    phone TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('customer', 'captain')),
    token_hash TEXT NOT NULL UNIQUE,
    expires_at TEXT NOT NULL,
    used_at TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_reg_grants_phone ON registration_grants(phone, role);

CREATE TABLE IF NOT EXISTS cities (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name_ar TEXT NOT NULL,
    name_en TEXT NOT NULL UNIQUE,
    country_code TEXT NOT NULL DEFAULT 'IQ',
    center_lat REAL NOT NULL,
    center_lng REAL NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS zones (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    city_id INTEGER NOT NULL REFERENCES cities(id) ON DELETE CASCADE,
    name_ar TEXT NOT NULL,
    name_en TEXT NOT NULL,
    center_lat REAL NOT NULL,
    center_lng REAL NOT NULL,
    radius_km REAL NOT NULL DEFAULT 4.5,
    polygon_coordinates TEXT,
    surge_multiplier REAL NOT NULL DEFAULT 1.0,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(city_id, name_en)
);

CREATE TABLE IF NOT EXISTS vehicle_categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name_ar TEXT NOT NULL,
    name_en TEXT NOT NULL,
    code TEXT NOT NULL UNIQUE,
    base_fare REAL NOT NULL,
    per_km_rate REAL NOT NULL,
    per_minute_rate REAL NOT NULL,
    minimum_fare REAL NOT NULL,
    cancellation_fee REAL NOT NULL DEFAULT 1500.0,
    free_waiting_minutes INTEGER NOT NULL DEFAULT 5,
    waiting_fee_per_min REAL NOT NULL DEFAULT 250.0,
    commission_rate REAL,
    capacity INTEGER NOT NULL DEFAULT 4,
    icon_url TEXT,
    description_ar TEXT,
    description_en TEXT,
    sort_order INTEGER NOT NULL DEFAULT 0,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS captains (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    city_id INTEGER REFERENCES cities(id) ON DELETE SET NULL,
    national_id_number TEXT,
    license_number TEXT,
    gender TEXT CHECK (gender IN ('female', 'male')),
    license_expiry TEXT,
    is_active INTEGER NOT NULL DEFAULT 1,
    is_online INTEGER NOT NULL DEFAULT 0,
    auto_accept INTEGER NOT NULL DEFAULT 0,
    destination_mode_enabled INTEGER NOT NULL DEFAULT 0,
    destination_lat REAL,
    destination_lng REAL,
    destination_label TEXT,
    current_lat REAL,
    current_lng REAL,
    heading REAL DEFAULT 0.0,
    last_location_at TEXT,
    online_started_at TEXT,
    total_online_seconds INTEGER NOT NULL DEFAULT 0,
    total_trips_completed INTEGER NOT NULL DEFAULT 0,
    acceptance_rate REAL NOT NULL DEFAULT 100.0,
    cancellation_rate REAL NOT NULL DEFAULT 0.0,
    verification_status TEXT NOT NULL DEFAULT 'pending' CHECK (verification_status IN ('pending', 'approved', 'rejected')),
    rejection_reason TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_captains_dispatch ON captains(is_online, is_active, verification_status);

CREATE TABLE IF NOT EXISTS captain_documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    captain_id INTEGER NOT NULL REFERENCES captains(id) ON DELETE CASCADE,
    doc_type TEXT NOT NULL CHECK (doc_type IN ('national_id', 'driver_license', 'vehicle_registration', 'vehicle_photo', 'profile_photo')),
    file_url TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'rejected')),
    rejection_reason TEXT,
    reviewed_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    reviewed_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(captain_id, doc_type)
);

CREATE TABLE IF NOT EXISTS captain_vehicles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    captain_id INTEGER NOT NULL REFERENCES captains(id) ON DELETE CASCADE,
    vehicle_category_id INTEGER NOT NULL REFERENCES vehicle_categories(id) ON DELETE RESTRICT,
    make TEXT NOT NULL,
    model TEXT NOT NULL,
    year INTEGER NOT NULL,
    color TEXT NOT NULL,
    plate_number TEXT NOT NULL,
    plate_letter TEXT,
    plate_governorate TEXT NOT NULL DEFAULT 'بغداد',
    registration_card_url TEXT,
    vehicle_photo_url TEXT,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS trips (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    trip_number TEXT NOT NULL UNIQUE,
    idempotency_key TEXT UNIQUE,
    customer_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    captain_id INTEGER REFERENCES captains(id) ON DELETE SET NULL,
    vehicle_category_id INTEGER NOT NULL REFERENCES vehicle_categories(id) ON DELETE RESTRICT,
    pickup_lat REAL NOT NULL,
    pickup_lng REAL NOT NULL,
    pickup_address TEXT NOT NULL,
    dropoff_lat REAL NOT NULL,
    dropoff_lng REAL NOT NULL,
    dropoff_address TEXT NOT NULL,
    estimated_distance_km REAL NOT NULL,
    estimated_duration_mins INTEGER NOT NULL,
    actual_distance_km REAL,
    actual_duration_mins INTEGER,
    waiting_minutes INTEGER NOT NULL DEFAULT 0,
    base_fare REAL NOT NULL,
    base_fare_rate REAL,
    per_km_rate REAL,
    per_minute_rate REAL,
    minimum_fare REAL,
    free_waiting_minutes INTEGER,
    waiting_fee_per_min REAL,
    distance_fare REAL NOT NULL,
    time_fare REAL NOT NULL,
    waiting_fee REAL NOT NULL DEFAULT 0.0,
    surge_multiplier REAL NOT NULL DEFAULT 1.0,
    coupon_code TEXT,
    discount_amount REAL NOT NULL DEFAULT 0.0,
    estimated_fare REAL NOT NULL,
    final_fare REAL,
    commission_rate REAL NOT NULL DEFAULT 0.0,
    commission_amount REAL NOT NULL DEFAULT 0.0,
    captain_net_amount REAL NOT NULL DEFAULT 0.0,
    tip_amount REAL NOT NULL DEFAULT 0.0,
    wallet_hold_amount REAL NOT NULL DEFAULT 0.0,
    currency TEXT NOT NULL DEFAULT 'IQD',
    payment_method TEXT NOT NULL DEFAULT 'cash' CHECK (payment_method IN ('cash', 'wallet', 'zain_cash', 'qi_card')),
    payment_status TEXT NOT NULL DEFAULT 'pending' CHECK (payment_status IN ('pending', 'paid', 'refunded', 'failed')),
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN (
        'pending', 'accepted', 'arriving', 'arrived', 'waiting',
        'in_progress', 'completed', 'payment_confirmed', 'cancelled', 'no_driver_found'
    )),
    rejected_captain_ids TEXT NOT NULL DEFAULT '[]',
    cancellation_reason TEXT,
    cancelled_by TEXT CHECK (cancelled_by IN ('customer', 'captain', 'admin', 'system')),
    cancellation_fee_applied REAL NOT NULL DEFAULT 0.0,
    accepted_at TEXT,
    arriving_at TEXT,
    arrived_at TEXT,
    waiting_started_at TEXT,
    started_at TEXT,
    completed_at TEXT,
    payment_confirmed_at TEXT,
    cancelled_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_trips_status ON trips(status);
CREATE INDEX IF NOT EXISTS idx_trips_customer ON trips(customer_id, status);
CREATE INDEX IF NOT EXISTS idx_trips_captain ON trips(captain_id, status);
CREATE INDEX IF NOT EXISTS idx_trips_pending_created ON trips(status, created_at);

CREATE TABLE IF NOT EXISTS trip_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    trip_id INTEGER NOT NULL REFERENCES trips(id) ON DELETE CASCADE,
    sender_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    sender_role TEXT NOT NULL CHECK (sender_role IN ('customer', 'captain', 'admin')),
    message TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_trip_messages_trip ON trip_messages(trip_id, id);

CREATE TABLE IF NOT EXISTS shops (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name_ar TEXT NOT NULL,
    name_en TEXT NOT NULL UNIQUE,
    type TEXT NOT NULL CHECK (type IN ('food', 'market')),
    category_tag TEXT,
    logo_url TEXT,
    cover_url TEXT,
    rating REAL NOT NULL DEFAULT 4.8,
    review_count INTEGER NOT NULL DEFAULT 0,
    estimated_delivery_mins INTEGER NOT NULL DEFAULT 30,
    delivery_fee REAL NOT NULL DEFAULT 2500.0,
    min_order_amount REAL NOT NULL DEFAULT 5000.0,
    lat REAL NOT NULL,
    lng REAL NOT NULL,
    address_text TEXT NOT NULL,
    is_open INTEGER NOT NULL DEFAULT 1,
    is_featured INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS product_categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    shop_id INTEGER NOT NULL REFERENCES shops(id) ON DELETE CASCADE,
    name_ar TEXT NOT NULL,
    name_en TEXT NOT NULL,
    sort_order INTEGER NOT NULL DEFAULT 0,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(shop_id, name_en)
);

CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    shop_id INTEGER NOT NULL REFERENCES shops(id) ON DELETE CASCADE,
    product_category_id INTEGER NOT NULL REFERENCES product_categories(id) ON DELETE CASCADE,
    name_ar TEXT NOT NULL,
    name_en TEXT NOT NULL,
    description_ar TEXT,
    description_en TEXT,
    price REAL NOT NULL,
    discount_price REAL,
    image_url TEXT,
    is_available INTEGER NOT NULL DEFAULT 1,
    calories INTEGER,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(shop_id, name_en)
);

CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_number TEXT NOT NULL UNIQUE,
    customer_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    shop_id INTEGER NOT NULL REFERENCES shops(id) ON DELETE RESTRICT,
    captain_id INTEGER REFERENCES captains(id) ON DELETE SET NULL,
    order_type TEXT NOT NULL CHECK (order_type IN ('food', 'market')),
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'confirmed', 'preparing', 'ready_for_pickup', 'out_for_delivery', 'delivered', 'cancelled')),
    delivery_address TEXT NOT NULL,
    delivery_lat REAL NOT NULL,
    delivery_lng REAL NOT NULL,
    customer_phone TEXT NOT NULL,
    notes TEXT,
    subtotal REAL NOT NULL,
    delivery_fee REAL NOT NULL,
    coupon_code TEXT,
    discount_amount REAL NOT NULL DEFAULT 0.0,
    total_amount REAL NOT NULL,
    currency TEXT NOT NULL DEFAULT 'IQD',
    payment_method TEXT NOT NULL DEFAULT 'cash' CHECK (payment_method IN ('cash', 'wallet', 'zain_cash', 'qi_card')),
    payment_status TEXT NOT NULL DEFAULT 'pending' CHECK (payment_status IN ('pending', 'paid', 'refunded')),
    estimated_delivery_mins INTEGER NOT NULL DEFAULT 35,
    delivered_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS order_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE RESTRICT,
    product_name_ar TEXT NOT NULL,
    unit_price REAL NOT NULL,
    quantity INTEGER NOT NULL,
    total_price REAL NOT NULL,
    special_notes TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS delivery_packages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tracking_number TEXT NOT NULL UNIQUE,
    customer_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    captain_id INTEGER REFERENCES captains(id) ON DELETE SET NULL,
    sender_name TEXT NOT NULL,
    sender_phone TEXT NOT NULL,
    pickup_address TEXT NOT NULL,
    pickup_lat REAL NOT NULL,
    pickup_lng REAL NOT NULL,
    recipient_name TEXT NOT NULL,
    recipient_phone TEXT NOT NULL,
    dropoff_address TEXT NOT NULL,
    dropoff_lat REAL NOT NULL,
    dropoff_lng REAL NOT NULL,
    package_type TEXT NOT NULL DEFAULT 'small_box' CHECK (package_type IN ('documents', 'small_box', 'medium_box', 'large_cargo', 'fragile')),
    weight_kg REAL NOT NULL DEFAULT 1.0,
    is_fragile INTEGER NOT NULL DEFAULT 0,
    package_description TEXT,
    distance_km REAL NOT NULL,
    delivery_fee REAL NOT NULL,
    currency TEXT NOT NULL DEFAULT 'IQD',
    payment_method TEXT NOT NULL DEFAULT 'wallet' CHECK (payment_method IN ('cash_pickup', 'cash_delivery', 'wallet', 'zain_cash', 'qi_card')),
    payment_status TEXT NOT NULL DEFAULT 'pending' CHECK (payment_status IN ('pending', 'paid', 'refunded', 'failed')),
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'assigned', 'picked_up', 'in_transit', 'delivered', 'cancelled')),
    delivered_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS wallets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    balance REAL NOT NULL DEFAULT 0.0,
    currency TEXT NOT NULL DEFAULT 'IQD',
    points INTEGER NOT NULL DEFAULT 0,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS wallet_transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    transaction_number TEXT NOT NULL UNIQUE,
    wallet_id INTEGER NOT NULL REFERENCES wallets(id) ON DELETE CASCADE,
    type TEXT NOT NULL CHECK (type IN ('credit', 'debit')),
    category TEXT NOT NULL CHECK (category IN (
        'topup_zain_cash', 'topup_qi_card', 'topup_mastercard', 'topup_voucher',
        'trip_payment', 'order_payment', 'delivery_payment',
        'captain_earning', 'commission_deduction', 'captain_withdrawal',
        'admin_adjustment', 'tip_credit', 'tip_debit', 'cancellation_fee',
        'refund', 'cashback', 'bonus'
    )),
    amount REAL NOT NULL,
    balance_after REAL NOT NULL,
    currency TEXT NOT NULL DEFAULT 'IQD',
    reference_id TEXT,
    description_ar TEXT NOT NULL,
    description_en TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'completed' CHECK (status IN ('completed', 'pending', 'failed')),
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_wallet_tx_wallet ON wallet_transactions(wallet_id, id);

CREATE TABLE IF NOT EXISTS payout_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    captain_id INTEGER NOT NULL REFERENCES captains(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    gateway TEXT NOT NULL CHECK (gateway IN ('zain_cash', 'qi_card', 'bank_transfer')),
    account_number TEXT NOT NULL,
    amount REAL NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'rejected')),
    admin_notes TEXT,
    processed_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    processed_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS saved_addresses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    type TEXT NOT NULL DEFAULT 'other' CHECK (type IN ('home', 'work', 'other')),
    address_text TEXT NOT NULL,
    lat REAL NOT NULL,
    lng REAL NOT NULL,
    floor_or_apartment TEXT,
    is_default INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS reviews (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    reviewable_type TEXT NOT NULL,
    reviewable_id INTEGER NOT NULL,
    rating REAL NOT NULL,
    comment TEXT,
    created_at TEXT NOT NULL,
    UNIQUE(user_id, reviewable_type, reviewable_id)
);

CREATE TABLE IF NOT EXISTS coupons (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,
    discount_type TEXT NOT NULL CHECK (discount_type IN ('percentage', 'fixed')),
    discount_value REAL NOT NULL,
    min_spend REAL NOT NULL DEFAULT 0.0,
    max_discount REAL,
    service_type TEXT NOT NULL DEFAULT 'all' CHECK (service_type IN ('all', 'taxi', 'food', 'market', 'delivery')),
    valid_from TEXT,
    valid_until TEXT,
    max_uses INTEGER NOT NULL DEFAULT 1000,
    uses_count INTEGER NOT NULL DEFAULT 0,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS system_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    group_name TEXT NOT NULL DEFAULT 'general',
    description TEXT,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS complaints (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    trip_id INTEGER REFERENCES trips(id) ON DELETE SET NULL,
    role TEXT NOT NULL CHECK (role IN ('customer', 'captain')),
    subject TEXT NOT NULL,
    description TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'in_review', 'resolved', 'dismissed')),
    resolution_notes TEXT,
    resolved_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    resolved_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title_ar TEXT NOT NULL,
    title_en TEXT NOT NULL,
    body_ar TEXT NOT NULL,
    body_en TEXT NOT NULL,
    type TEXT NOT NULL DEFAULT 'general',
    data TEXT,
    read_at TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_notifications_user ON notifications(user_id, id);

CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    action TEXT NOT NULL,
    target_type TEXT,
    target_id INTEGER,
    details TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS idempotency_keys (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    endpoint TEXT NOT NULL,
    idem_key TEXT NOT NULL,
    response_json TEXT,
    created_at TEXT NOT NULL,
    UNIQUE(user_id, endpoint, idem_key)
);

CREATE TABLE IF NOT EXISTS maps_cache (
    cache_key TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    payload TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_orders_customer_status ON orders(customer_id, status);
CREATE INDEX IF NOT EXISTS idx_packages_customer_status ON delivery_packages(customer_id, status);
CREATE INDEX IF NOT EXISTS idx_payouts_status ON payout_requests(status, id);
CREATE INDEX IF NOT EXISTS idx_complaints_status ON complaints(status, id);
"""


def get_db_path(db_path: str | None = None) -> str:
    return db_path or os.environ.get("DARBI_DB_PATH") or DEFAULT_DB_PATH


def connect(db_path: str | None = None) -> sqlite3.Connection:
    path = get_db_path(db_path)
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    conn = sqlite3.connect(path, timeout=15.0, isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA synchronous = NORMAL;")
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 10000;")
    return conn


@contextmanager
def write_tx(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
        conn.execute("COMMIT")
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise


def _ensure_schema_migrations(conn: sqlite3.Connection) -> None:
    cap_cols = {row["name"] for row in conn.execute("PRAGMA table_info(captains)").fetchall()}
    if "gender" not in cap_cols:
        conn.execute("ALTER TABLE captains ADD COLUMN gender TEXT CHECK (gender IN ('female', 'male'))")
    cols = {row["name"] for row in conn.execute("PRAGMA table_info(trips)").fetchall()}
    if "wallet_hold_amount" not in cols:
        conn.execute("ALTER TABLE trips ADD COLUMN wallet_hold_amount REAL NOT NULL DEFAULT 0.0")
    snapshot_cols = (
        ("base_fare_rate", "REAL"),
        ("per_km_rate", "REAL"),
        ("per_minute_rate", "REAL"),
        ("minimum_fare", "REAL"),
        ("free_waiting_minutes", "INTEGER"),
        ("waiting_fee_per_min", "REAL"),
    )
    for col_name, col_type in snapshot_cols:
        if col_name not in cols:
            conn.execute(f"ALTER TABLE trips ADD COLUMN {col_name} {col_type}")


def init_db(db_path: str | None = None) -> None:
    conn = connect(db_path)
    try:
        conn.executescript(SCHEMA_SQL)
        with write_tx(conn):
            _ensure_schema_migrations(conn)
            seed_database(conn)
    finally:
        conn.close()


def seed_database(conn: sqlite3.Connection) -> None:
    now = utc_now_iso()

    # 1. Cities
    cities = [
        ("بغداد", "Baghdad", 33.3152, 44.3661),
        ("البصرة", "Basra", 30.5085, 47.8177),
        ("أربيل", "Erbil", 36.1911, 44.0092),
    ]
    for name_ar, name_en, lat, lng in cities:
        conn.execute(
            """
            INSERT OR IGNORE INTO cities (name_ar, name_en, country_code, center_lat, center_lng, is_active, created_at, updated_at)
            VALUES (?, ?, 'IQ', ?, ?, 1, ?, ?)
            """,
            (name_ar, name_en, lat, lng, now, now),
        )
    baghdad_id = conn.execute("SELECT id FROM cities WHERE name_en = 'Baghdad'").fetchone()["id"]

    # 2. Baghdad Zones (default baseline 1.0x surge; zero fake demand)
    zones = [
        ("الكرادة والعرصات", "Karrada & Arasat", 33.3050, 44.4250, 4.5),
        ("المنصور والداوودي", "Mansour & Dawoodi", 33.3150, 44.3500, 4.5),
        ("الجادرية وجامعة بغداد", "Jadriya & Baghdad Univ", 33.2750, 44.3800, 4.0),
        ("الكاظمية المقدسة", "Kadhimiya", 33.3850, 44.3450, 4.5),
        ("زيونة وشارع فلسطين", "Zayouna & Palestine St", 33.3400, 44.4350, 4.5),
        ("مطار بغداد الدولي", "Baghdad Airport", 33.2625, 44.2344, 5.0),
    ]
    for z_ar, z_en, lat, lng, radius in zones:
        conn.execute(
            """
            INSERT OR IGNORE INTO zones (city_id, name_ar, name_en, center_lat, center_lng, radius_km, surge_multiplier, is_active, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, 1.0, 1, ?, ?)
            """,
            (baghdad_id, z_ar, z_en, lat, lng, radius, now, now),
        )

    # 3. Vehicle Categories
    categories = [
        ("داربي إيكو (توفير)", "DARBI Eco", "eco", 3000.0, 500.0, 100.0, 3500.0, 1500.0, 5, 250.0, 4,
         "سيارات اقتصادية وموثوقة لمشاويرك اليومية بأفضل سعر", "Affordable and reliable cars for daily commutes", 1),
        ("داربي كومفورت (راحة)", "DARBI Comfort", "comfort", 4500.0, 750.0, 150.0, 5000.0, 2000.0, 5, 250.0, 4,
         "سيارات حديثة ورحبة ومكيفة لرحلة مريحة وهادئة", "Modern, spacious and air-conditioned sedans", 2),
        ("داربي VIP (رجال أعمال)", "DARBI VIP", "vip", 8000.0, 1200.0, 250.0, 10000.0, 3000.0, 5, 500.0, 4,
         "سيارات فارهة وكباتن متميزون لرحلات العمل والمناسبات", "Premium luxury vehicles and top rated captains", 3),
        ("داربي نواعم (للسيدات)", "DARBI Women", "women", 4000.0, 650.0, 120.0, 4500.0, 2000.0, 5, 250.0, 4,
         "رحلات مخصصة للعائلات والسيدات تقودها كابتن سيدة", "Exclusive rides driven by female captains", 4),
    ]
    for cat in categories:
        conn.execute(
            """
            INSERT OR IGNORE INTO vehicle_categories (
                name_ar, name_en, code, base_fare, per_km_rate, per_minute_rate, minimum_fare,
                cancellation_fee, free_waiting_minutes, waiting_fee_per_min, commission_rate,
                capacity, description_ar, description_en, sort_order, is_active, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?, ?, ?, 1, ?, ?)
            """,
            (*cat, now, now),
        )

    # 4. System Settings (seeded before conditional sandbox demo accounts)
    settings = [
        ("app_name", "DARBI | دَرْبي", "general", "Platform display name"),
        ("support_phone", "+9647800000000", "general", "Customer and captain support phone"),
        ("currency", currency_code(), "pricing", "Default platform currency (ISO 4217)"),
        ("currency_symbol", currency_symbol(), "pricing", "Display symbol for the platform currency"),
        ("default_country_code", default_country_code(), "general", "Default E.164 country calling code for local phone numbers"),
        ("locale", app_locale(), "general", "Default app locale, e.g. ar_IQ"),
        ("captain_commission_rate", "15", "commissions", "Default platform commission percentage"),
        ("sandbox_otp_enabled", "0" if is_production() else "1", "auth", "Expose demo_otp in OTP request response during sandbox/testing"),
        ("free_waiting_minutes", "5", "pricing", "Default free waiting minutes before fee starts"),
        ("waiting_fee_per_min", "250", "pricing", "Default waiting fee per minute in the configured currency"),
        ("delivery_base_fare", "3000", "pricing", "Base parcel delivery fare in the configured currency"),
        ("delivery_per_km_rate", "500", "pricing", "Parcel delivery rate per km in the configured currency"),
        ("delivery_fragile_fee", "1000", "pricing", "Extra fragile parcel fee in the configured currency"),
        ("min_payout_iqd", "10000", "commissions", "Minimum captain payout request in the configured currency (legacy key name)"),
        ("trip_search_timeout_seconds", "90", "dispatch", "Timeout before pending trip marks no_driver_found"),
    ]
    for key, val, grp, desc in settings:
        conn.execute(
            """
            INSERT OR IGNORE INTO system_settings (key, value, group_name, description, updated_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (key, val, grp, desc, now),
        )

    # 5. Admin Account (hashed password; zero fake trips/earnings)
    if is_production():
        # Fail closed: production must supply its own admin password and OTP
        # pepper, and sandbox/demo access is forcibly disabled even if an
        # older development database is reused.
        admin_password = os.environ.get("DARBI_ADMIN_PASSWORD", "")
        if len(admin_password) < 12:
            raise RuntimeError("DARBI_ADMIN_PASSWORD (min 12 chars) is required in production")
        if len(os.environ.get("DARBI_OTP_PEPPER", "").strip()) < 16:
            raise RuntimeError("DARBI_OTP_PEPPER (min 16 chars) is required in production")
        conn.execute(
            "UPDATE system_settings SET value = '0', updated_at = ? WHERE key = 'sandbox_otp_enabled'",
            (now,),
        )
        conn.execute(
            "UPDATE captains SET is_online = 0, is_active = 0, updated_at = ? "
            "WHERE user_id IN (SELECT id FROM users WHERE phone = '+9647801234567')",
            (now,),
        )
    admin_row = conn.execute("SELECT id FROM users WHERE email = 'admin@darbi.iq'").fetchone()
    if admin_row and os.environ.get("DARBI_ADMIN_PASSWORD"):
        # Operator-supplied password also rotates an existing admin account.
        conn.execute(
            "UPDATE users SET password_hash = ?, updated_at = ? WHERE id = ?",
            (hash_password(os.environ["DARBI_ADMIN_PASSWORD"]), now, admin_row["id"]),
        )
    if not admin_row:
        cur = conn.execute(
            """
            INSERT INTO users (name, phone, email, password_hash, role, status, rating, locale, phone_verified_at, created_at, updated_at)
            VALUES (?, ?, ?, ?, 'admin', 'active', 5.0, 'ar', ?, ?, ?)
            """,
            ("المدير العام | دَرْبي", "+9647800000001", "admin@darbi.iq", hash_password(os.environ.get("DARBI_ADMIN_PASSWORD") or "darbi2026"), now, now, now),
        )
        admin_id = cur.lastrowid
        conn.execute(
            "INSERT OR IGNORE INTO wallets (user_id, balance, currency, points, is_active, created_at, updated_at) VALUES (?, 0.0, ?, 0, 1, ?, ?)",
            (admin_id, resolved_currency(conn), now, now),
        )

    # 5b. Demo Approved Captain (+9647801234567) when sandbox_otp_enabled == '1' (0 fake trips/earnings, offline by default)
    if seed_demo_data() and get_setting(conn, "sandbox_otp_enabled", "1") == "1":
        demo_cap_user = conn.execute("SELECT id FROM users WHERE phone = '+9647801234567' AND deleted_at IS NULL").fetchone()
        if not demo_cap_user:
            cur_u = conn.execute(
                """
                INSERT INTO users (name, phone, role, status, rating, locale, phone_verified_at, created_at, updated_at)
                VALUES (?, '+9647801234567', 'captain', 'active', 5.0, 'ar', ?, ?, ?)
                """,
                ("الكابتن علي حسين الشمري", now, now, now),
            )
            demo_uid = int(cur_u.lastrowid)
            conn.execute(
                "INSERT OR IGNORE INTO wallets (user_id, balance, currency, points, is_active, created_at, updated_at) VALUES (?, 0.0, ?, 0, 1, ?, ?)",
                (demo_uid, resolved_currency(conn), now, now),
            )
            comfort_cat = conn.execute("SELECT id FROM vehicle_categories WHERE code = 'comfort' LIMIT 1").fetchone()
            comfort_id = int(comfort_cat["id"]) if comfort_cat else 1
            cur_c = conn.execute(
                """
                INSERT INTO captains (
                    user_id, city_id, national_id_number, license_number, is_active, is_online,
                    total_trips_completed, acceptance_rate, cancellation_rate, verification_status, created_at, updated_at
                ) VALUES (?, ?, '199018273645', 'BG-782910', 1, 0, 0, 100.0, 0.0, 'approved', ?, ?)
                """,
                (demo_uid, baghdad_id, now, now),
            )
            demo_cap_id = int(cur_c.lastrowid)
            conn.execute(
                """
                INSERT INTO captain_vehicles (
                    captain_id, vehicle_category_id, make, model, year, color,
                    plate_number, plate_letter, plate_governorate, is_active, created_at, updated_at
                ) VALUES (?, ?, 'تويوتا', 'كامري', 2023, 'أسود ملوكي', '14829', 'ب', 'بغداد', 1, ?, ?)
                """,
                (demo_cap_id, comfort_id, now, now),
            )
            for dtype in ("national_id", "driver_license", "vehicle_registration", "vehicle_photo"):
                conn.execute(
                    """
                    INSERT OR IGNORE INTO captain_documents (captain_id, doc_type, file_url, status, reviewed_at, created_at, updated_at)
                    VALUES (?, ?, ?, 'approved', ?, ?, ?)
                    """,
                    (demo_cap_id, dtype, f"sandbox://verified/{dtype}.jpg", now, now, now),
                )

    if seed_demo_data():
        # 6. Promo Coupons
        coupons = [
            ("DARBI25", "percentage", 25.0, 5000.0, 3000.0, "all", 10000),
            ("BAGHDAD", "fixed", 2000.0, 6000.0, None, "taxi", 5000),
        ]
        for code, dtype, dval, min_sp, max_d, stype, max_u in coupons:
            conn.execute(
                """
                INSERT OR IGNORE INTO coupons (code, discount_type, discount_value, min_spend, max_discount, service_type, max_uses, uses_count, is_active, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, 0, 1, ?, ?)
                """,
                (code, dtype, dval, min_sp, max_d, stype, max_u, now, now),
            )

        # 7. Shops & Menu Catalog (for customer app food/market browsing; 0 fake orders)
        shops = [
            ("مطعم زرزور للمشاوي العراقية", "Zarzour Grill Restaurant", "food", "مشاوي وكباب", 4.9, 30, 2500.0, 10000.0, 33.3050, 44.3720, "بغداد، الكرادة، شارع المسبح"),
            ("سوبرماركت المنصور المركزي", "Mansour Central Market", "market", "مواد غذائية وألبان", 4.85, 25, 2000.0, 5000.0, 33.3110, 44.3600, "بغداد، المنصور، ساحة أبو جعفر"),
        ]
        for s_ar, s_en, s_type, tag, rating, mins, fee, min_ord, lat, lng, addr in shops:
            conn.execute(
                """
                INSERT OR IGNORE INTO shops (name_ar, name_en, type, category_tag, rating, review_count, estimated_delivery_mins, delivery_fee, min_order_amount, lat, lng, address_text, is_open, is_featured, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, 0, ?, ?, ?, ?, ?, ?, 1, 1, ?, ?)
                """,
                (s_ar, s_en, s_type, tag, rating, mins, fee, min_ord, lat, lng, addr, now, now),
            )
        zarzour_id = conn.execute("SELECT id FROM shops WHERE name_en = 'Zarzour Grill Restaurant'").fetchone()["id"]
        market_id = conn.execute("SELECT id FROM shops WHERE name_en = 'Mansour Central Market'").fetchone()["id"]
        conn.execute(
            "INSERT OR IGNORE INTO product_categories (shop_id, name_ar, name_en, sort_order, is_active, created_at, updated_at) VALUES (?, 'أطباق المشاوي الرئيسية', 'Main Grills', 1, 1, ?, ?)",
            (zarzour_id, now, now),
        )
        conn.execute(
            "INSERT OR IGNORE INTO product_categories (shop_id, name_ar, name_en, sort_order, is_active, created_at, updated_at) VALUES (?, 'ألبان وأجبان طازجة', 'Fresh Dairy', 1, 1, ?, ?)",
            (market_id, now, now),
        )
        grill_cat = conn.execute("SELECT id FROM product_categories WHERE shop_id = ? AND name_en = 'Main Grills'", (zarzour_id,)).fetchone()["id"]
        dairy_cat = conn.execute("SELECT id FROM product_categories WHERE shop_id = ? AND name_en = 'Fresh Dairy'", (market_id,)).fetchone()["id"]
        conn.execute(
            "INSERT OR IGNORE INTO products (shop_id, product_category_id, name_ar, name_en, description_ar, price, is_available, calories, created_at, updated_at) VALUES (?, ?, 'كباب عراقي فاخر (نفر)', 'Premium Iraqi Kebab', 'أربعة أسياخ لحم غنم طازج مع الخبز والسلطات', 16000.0, 1, 680, ?, ?)",
            (zarzour_id, grill_cat, now, now),
        )
        conn.execute(
            "INSERT OR IGNORE INTO products (shop_id, product_category_id, name_ar, name_en, description_ar, price, is_available, calories, created_at, updated_at) VALUES (?, ?, 'قيمر عرب عراقي فاخر (500 غرام)', 'Fresh Iraqi Qaimar (500g)', 'قيمر سدة الهندية الطازج', 7500.0, 1, 420, ?, ?)",
            (market_id, dairy_cat, now, now),
        )


def get_setting(conn: sqlite3.Connection, key: str, default: str = "") -> str:
    row = conn.execute("SELECT value FROM system_settings WHERE key = ?", (key,)).fetchone()
    return str(row["value"]) if row else default


def resolved_currency(conn: sqlite3.Connection) -> str:
    """Platform currency: DARBI_CURRENCY env > admin setting > IQD default."""
    override = currency_env_override()
    if override:
        return override
    try:
        return normalize_currency_code(get_setting(conn, "currency", currency_code()))
    except ValueError:
        return currency_code()


def resolved_currency_symbol(conn: sqlite3.Connection) -> str:
    """Display symbol: DARBI_CURRENCY_SYMBOL env > admin setting > د.ع."""
    override = currency_symbol_env_override()
    if override:
        return override
    return get_setting(conn, "currency_symbol", currency_symbol()).strip() or currency_symbol()


def resolved_locale(conn: sqlite3.Connection) -> str:
    """App locale: DARBI_LOCALE env > admin setting > ar_IQ."""
    override = locale_env_override()
    if override:
        return override
    try:
        return normalize_locale(get_setting(conn, "locale", app_locale()))
    except ValueError:
        return app_locale()


def resolved_default_country_code(conn: sqlite3.Connection | None = None) -> str:
    """Default calling code: DARBI_DEFAULT_COUNTRY_CODE env > admin
    setting > +964. Handlers pass this to normalize_phone() so the value
    exposed to clients is exactly the one normalization uses."""
    override = country_code_env_override()
    if override:
        return override
    if conn is not None:
        try:
            return normalize_country_code(get_setting(conn, "default_country_code", default_country_code()))
        except ValueError:
            return default_country_code()
    return default_country_code()


def log_audit(conn: sqlite3.Connection, actor_id: int | None, action: str, target_type: str | None = None,
              target_id: int | None = None, details: dict | None = None) -> None:
    conn.execute(
        """
        INSERT INTO audit_logs (actor_id, action, target_type, target_id, details, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (actor_id, action, target_type, target_id, json.dumps(details or {}, ensure_ascii=False), utc_now_iso()),
    )
