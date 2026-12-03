# مخطط قاعدة البيانات الموحدة (Database Schema) | مشروع DARBI

قاعدة بيانات موحدة تدعم **SQLite (WAL Mode)** للتشغيل المباشر في `D:\DARBI\darbi_server\darbi.db` ومتوافقة مع **PostgreSQL / MySQL** عبر `D:\DARBI\darbi_backend\database\migrations\`.

---

## 1. مخطط العلاقات الرئيسي (ERD)

```mermaid
erDiagram
    USERS ||--o{ AUTH_TOKENS : "authenticates"
    USERS ||--o| CAPTAINS : "has one"
    USERS ||--o| WALLETS : "has one"
    USERS ||--o{ SAVED_ADDRESSES : "saves"
    USERS ||--o{ TRIPS : "requests"
    USERS ||--o{ ORDERS : "places"
    USERS ||--o{ DELIVERY_PACKAGES : "sends"
    USERS ||--o{ COMPLAINTS : "files"
    USERS ||--o{ NOTIFICATIONS : "receives"

    CITIES ||--o{ ZONES : "contains"
    CITIES ||--o{ CAPTAINS : "operates in"

    VEHICLE_CATEGORIES ||--o{ CAPTAIN_VEHICLES : "classifies"
    VEHICLE_CATEGORIES ||--o{ TRIPS : "prices"

    CAPTAINS ||--o{ CAPTAIN_VEHICLES : "drives"
    CAPTAINS ||--o{ CAPTAIN_DOCUMENTS : "submits KYC"
    CAPTAINS ||--o{ TRIPS : "executes"
    CAPTAINS ||--o{ PAYOUT_REQUESTS : "withdraws"

    TRIPS ||--o{ TRIP_MESSAGES : "has chat"
    TRIPS ||--o| REVIEWS : "receives"
    WALLETS ||--o{ WALLET_TRANSACTIONS : "logs"
```

---

## 2. الجداول الأساسية (27 جدولاً)

1. **`users`**: `id`, `name`, `phone (UNIQUE)`, `email (UNIQUE)`, `password_hash`, `role (customer|captain|admin|dispatcher)`, `status`, `rating`, `locale`, `fcm_token`, `phone_verified_at`, `deleted_at`.
2. **`auth_tokens`** / **`personal_access_tokens`**: توكنات Bearer مشفرة (`token_hash` / `token`).
3. **`otp_codes`** / **`otp_verifications`**: رموز التحقق المؤقتة (`phone`, `role`, `code_hash`, `attempts`, `expires_at`, `verified_at`).
4. **`cities`** و **`zones`**: المدن ومناطق بغداد مع `center_lat`, `center_lng`, `radius_km`, `surge_multiplier`.
5. **`vehicle_categories`**: `code` (`eco`, `comfort`, `vip`, `women`), `base_fare`, `per_km_rate`, `per_minute_rate`, `minimum_fare`, `cancellation_fee`, `free_waiting_minutes`, `waiting_fee_per_min`, `commission_rate (nullable override)`.
6. **`captains`**: `user_id (UNIQUE FK)`, `city_id`, `is_active`, `is_online`, `auto_accept`, `destination_mode_enabled`, `destination_lat/lng/label`, `current_lat/lng/heading`, `last_location_at`, `online_started_at`, `total_online_seconds`, `total_trips_completed`, `verification_status (pending|approved|rejected)`, `rejection_reason`.
7. **`captain_documents`**: وثائق KYC (`national_id`, `driver_license`, `vehicle_registration`, `vehicle_photo`, `profile_photo`) مع حالة المراجعة والمراجع.
8. **`captain_vehicles`**: بيانات مركبة الكابتن وفئتها (`ON DELETE RESTRICT` على `vehicle_category_id`).
9. **`trips`**: دورة 8 حالات (`pending -> accepted -> arriving -> arrived -> waiting -> in_progress -> completed -> payment_confirmed`, `+ cancelled`, `no_driver_found`), `idempotency_key (UNIQUE)`, `waiting_minutes`, `waiting_fee`, `surge_multiplier`, `coupon_code`, `discount_amount`, `estimated_fare`, `final_fare`, `commission_rate`, `commission_amount`, `captain_net_amount`, `tip_amount`, `rejected_captain_ids`.
10. **`trip_messages`**: محادثة الرحلة بين الزبون والكابتن.
11. **`shops`**, **`product_categories`**, **`products`**, **`orders`**, **`order_items`**: كتالوج وطلبات الطعام والتسوق.
12. **`delivery_packages`**: توصيل الطرود.
13. **`wallets`** و **`wallet_transactions`**: رصيد المحفظة وسجل الحركات المالية الذري (`topup_*`, `trip_payment`, `captain_earning`, `commission_deduction`, `captain_withdrawal`, `admin_adjustment`, `tip_credit`, `tip_debit`, `cancellation_fee`, `refund`).
14. **`payout_requests`**: طلبات سحب أرباح الكباتن (`zain_cash`, `qi_card`, `bank_transfer`).
15. **`saved_addresses`**: العناوين المحفوظة للزبون.
16. **`reviews`**: تقييمات فريدة لكل مستخدم/رحلة (`UNIQUE(user_id, reviewable_type, reviewable_id)`).
17. **`coupons`**: أكواد الخصم مع `valid_from`, `valid_until`, `min_spend`, `max_discount`, `max_uses`, `uses_count`.
18. **`system_settings`**: إعدادات التسعير والعمولة العالمية (`captain_commission_rate`, `sandbox_otp_enabled`, `free_waiting_minutes`, `waiting_fee_per_min`, ...).
19. **`complaints`**: شكاوى الزبائن والكباتن وحلول الإدارة.
20. **`notifications`**: إشعارات التطبيق.
21. **`audit_logs`**: سجل تدقيق إجراءات الإدارة والكباتن.
22. **`maps_cache`**: تخزين مؤقت لنتائج البحث والعناوين والمسارات لتقليل استدعاءات Nominatim/OSRM.
