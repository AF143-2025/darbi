# DARBI Platform — Current State Architecture & Phase 1 Audit

> **Document Scope:** Phase 1 Read-Only Audit Synthesis (consolidated from Backend/DB Audit `#106`, Flutter/Mobile Audit `#105`, and QA/DevOps Audit `#104` on `D:\DARBI\`). Zero application source files, tests, or database rows were modified.

---

## 1. Current System Architecture

```mermaid
flowchart TB
    subgraph Clients["Client Surfaces"]
        CUST_WEB["web_preview/index.html<br/>(Customer Web, Tailwind CDN, EventSource)"]
        CAPT_WEB["web_preview/captain.html<br/>(Captain Web, Tailwind CDN, EventSource)"]
        ADM_WEB["web_preview/admin.html<br/>(Admin Web, Tailwind CDN, EventSource)"]
        FLUTTER["darbi_customer_app/<br/>(Flutter/Dart, Dio + EventSource, Google Maps)"]
    end

    subgraph Runtime["DARBI Central Server (Single Process Python 3.15)"]
        HTTP["ThreadingHTTPServer (:8085)<br/>CORS * | 5MB body cap | Static web_preview"]
        ROUTER["router.py<br/>(64 REST endpoints /api/v1/*)"]
        BROKER["events.py: EventBroker<br/>(In-memory deque 500 + Queue 256/client)"]
        SWEEP["dispatch.py<br/>(5s timeout sweeper thread)"]
        MAPS_M["maps.py<br/>(1.05s global Nominatim lock)"]
    end

    subgraph Data["Persistence & External Services"]
        SQLITE["darbi.db (SQLite WAL)<br/>28 tables | 8 secondary indexes | REAL money"]
        EXT_MAPS["Google Places/Routes (optional) or<br/>Nominatim / Photon / OSRM + Baghdad fallback"]
    end

    subgraph Reference["Non-Runnable Blueprint"]
        LARAVEL["darbi_backend/ (35 PHP files)<br/>Missing vendor/, artisan, composer.json, .env"]
    end

    CUST_WEB -->|REST + SSE ?token=| HTTP
    CAPT_WEB -->|REST + SSE ?token=| HTTP
    ADM_WEB -->|REST + SSE ?token=| HTTP
    FLUTTER -->|REST + SSE ?token=| HTTP

    HTTP --> ROUTER
    HTTP --> BROKER
    ROUTER --> SQLITE
    ROUTER --> MAPS_M
    MAPS_M --> SQLITE
    MAPS_M --> EXT_MAPS
    SWEEP --> SQLITE
    SWEEP --> BROKER
```

---

## 2. Complete Repository & Toolchain Inventory

### 2.1 Host Environment (`D:\DARBI\`)
| Tool / Runtime | Status | Version / Notes |
|---|---|---|
| Python | **Installed** | `Python 3.15.2` (`pytest 9.2.0`, `psutil 7.2.2`, `PySide6_Essentials 6.12.0`, `pip 26.2.2`) |
| Java / Git | **Installed** | Eclipse Adoptium OpenJDK `25.0.5.1`, `git` (`WindowsApps\python.exe` store alias fails in PS) |
| Flutter / Mobile CLI | **Missing** | `flutter`, `dart`, `melos`, `gradle`, `adb` all `NOT FOUND` |
| Backend / DB / Infra CLI | **Missing** | `docker`, `psql`, `alembic`, `uvicorn`, `fastapi`, `php`, `composer` all `NOT FOUND` |

### 2.2 Workspace File Inventory
- **`D:\DARBI\darbi_server\` (`19` `.py` files + `darbi.db` `294,912 B`)**:
  - Core: `__init__.py`, `__main__.py`, `config.py`, `db.py`, `dispatch.py`, `events.py`, `http_utils.py`, `maps.py`, `pricing.py`, `router.py`, `security.py`, `serializers.py`, `server.py`.
  - Handlers (`handlers/`): `__init__.py`, `admin_handlers.py`, `auth_handlers.py`, `captain_handlers.py`, `customer_handlers.py`, `shared_handlers.py`.
  - Serves `64` method+path combinations across `/api/v1/*`, `GET /api/v1/events/stream`, and static files from `web_preview/`.
- **`D:\DARBI\web_preview\`**:
  - `index.html` (`4,434` lines / `279,635 B`), `captain.html` (`3,826` lines / `224,289 B`), `admin.html` (`4,275` lines / `252,532 B`).
  - All 3 use `EventSource` SSE (`WebSocket=False`), lack FCM push (`FCM=False`), and load `cdn.tailwindcss.com` at runtime.
- **`D:\DARBI\darbi_customer_app\` (`55` files total)**:
  - `49` Dart files in `lib/` + `1` in `test/` = `50` `.dart` files (`11,120` lines), `pubspec.yaml`, `analysis_options.yaml`, `android/app/build.gradle`, `android/app/src/main/AndroidManifest.xml`, `ios/Runner/Info.plist`.
  - Empty directories: `assets/images/`, `assets/icons/`, `android/app/src/main/res/values/`.
  - Missing: `pubspec.lock`, `web/`, root `android/` & `ios/` build scaffolding, `melos.yaml`, `darbi_captain_app/`, `darbi_admin_app/`.
- **`D:\DARBI\darbi_backend\` (`35` `.php` files + empty `config/`)**:
  - `9` controllers, `1` middleware (`EnsureUserHasRole`), `19` models, `2` services (`CaptainMatcherService`, `PricingEngineService`), `1` migration, `1` seeder, `routes/api.php` (`36` routes: `25` customer, `5` captain, `6` admin).
  - Non-runnable Laravel skeleton: missing `composer.json`, `artisan`, `.env`, `vendor/`, `bootstrap/`, `config/*.php`, `public/index.php`. Lags behind `darbi_server` on auth/captain/admin/maps/chat/SSE routes.
- **`D:\DARBI\tests\` (`24` tests total)**:
  - `test_api_contracts.py` (`9`), `test_concurrency_and_maps.py` (`5`), `test_web_frontend_static.py` (`7`), `test_darbi_e2e.py` (`3`).
  - Baseline read-only run on isolated `127.0.0.1:8099`: **`21 passed in 17.94s`** (3 E2E Chrome CDP tests require external CDN/tile access outside sandbox).
- **`D:\DARBI\docs\`**: `API_DOCUMENTATION.md` (`8,566 B`), `DATABASE_SCHEMA.md` (`4,890 B`), `SYSTEM_ARCHITECTURE.md` (`3,884 B`). Note: `DATABASE_SCHEMA.md:39` states `27` tables while `darbi.db` actually contains `28`.
- **DevOps / CI-CD**: `.gitignore` (`319 B`) exists; `.github/workflows/`, `infrastructure/`, `Dockerfile`, `docker-compose.yml` are all missing.

---

## 3. Functionality Audit — Implemented vs Missing

### 3.1 What Works Today (`darbi_server` + Web/Flutter)
- **Auth & RBAC**: Customer OTP (`request-otp`/`verify-otp`), Captain OTP + registration + profile/documents, Admin email/PBKDF2 login + conditional `demo-login`, single-token logout, route-level role enforcement (`customer`, `captain`, `admin`, `dispatcher`).
- **8-State Taxi Core**: Server-computed fare estimation (`estimate-fares`), booking with `Idempotency-Key` (`request-trip`), atomic captain accept (`BEGIN IMMEDIATE` + `status='pending' AND captain_id IS NULL`), reject list, destination filter, `pending -> accepted -> arriving -> arrived -> waiting -> in_progress -> completed -> payment_confirmed` + `cancelled` + `5s` `no_driver_found` sweeper, waiting fee, dynamic category/global commission split, ratings/tips, in-trip chat, complaints, notifications.
- **Wallet, Zones, Admin & Maps**: Wallet balance/history, promo coupons, zone surge multipliers + surge reset, KYC approval/rejection, captain payouts + refund on reject, admin finance reporting & audit log view, cached Nominatim/Photon/OSRM + optional Google Places/Routes proxy, SSE with `Last-Event-ID` in-process replay.

### 3.2 Missing Features & Enterprise Gaps
- **CRITICAL — Missing `darbi_captain_app/` & `darbi_admin_app/` Flutter Apps**: Captain and Admin exist only as single-file HTML previews; mobile Captain lacks native background/foreground GPS tracking (`geolocator` service), ride alert ringtone/overlay, KYC camera upload (`image_picker`), and turn-by-turn navigation integration.
- **CRITICAL — Non-Buildable `darbi_customer_app` Native Runners**: Missing Android Gradle root files (`build.gradle`, `settings.gradle`, `gradle.properties`, `gradlew`, `MainActivity.kt`, `res/*`), iOS runner (`Runner.xcodeproj`, `AppDelegate.swift`, `Podfile`, `Assets.xcassets`), and `web/`. `android/app/build.gradle:34` targets Java 1.8 against host JDK 25, and `:48` configures release with `signingConfigs.debug`.
- **HIGH — No Melos Monorepo / Shared Packages**: `darbi_customer_app` is standalone without `packages/darbi_{core,api,models,auth,maps,ui,localization,notifications}` or `melos.yaml`.
- **HIGH — Missing Domain Endpoints & Dispatch**:
  - `PUT /api/v1/customer/addresses/{id}` missing in `router.py` (`GET/POST/DELETE` only).
  - Food/market orders (`orders`) and parcel delivery (`delivery_packages`) only have customer `place`/`active`/`track` and `estimate`/`request`/`track` — no customer cancel/history/rating and no captain/admin order/parcel dispatch or status progression endpoints.
  - No token refresh (`/auth/refresh`), device FCM registration endpoint (`/devices/fcm-token`), or bidirectional WebSocket channel (`/ws`).
- **HIGH — Missing FCM Push & Offline Resilience**: `darbi_server` stores `fcm_token` (`auth_handlers.py:120`) but never sends pushes; Flutter lacks `firebase_messaging`, `flutter_local_notifications`, and `connectivity_plus` reconnect sync.
- **MEDIUM — Runtime CDN/Font Dependencies**: `web_preview/` depends on `cdn.tailwindcss.com`; `darbi_customer_app` (`app_theme.dart:22`) fetches `GoogleFonts.ibmPlexSansArabic()` over network without bundled TTF assets.

---

## 4. Database Audit (`darbi.db` & `darbi_server/db.py` — 28 Tables)

### 4.1 Baseline Table Inventory & Verified Row Counts
`darbi.db` contains **28 tables** (`maps_cache` is #28) and only **8 explicit secondary indexes**:
- **Auth & Users**: `users` (3), `auth_tokens` (10), `otp_codes` (11).
- **Geography & Fleet**: `cities` (3), `zones` (6), `vehicle_categories` (4), `captains` (1), `captain_documents` (4), `captain_vehicles` (1).
- **Trips & Comms**: `trips` (3), `trip_messages` (0), `reviews` (0), `complaints` (0), `notifications` (3), `saved_addresses` (0).
- **Food/Market & Delivery**: `shops` (2), `product_categories` (2), `products` (2), `orders` (0), `order_items` (0), `delivery_packages` (0).
- **Wallet, Promos & Ops**: `wallets` (3), `wallet_transactions` (0), `payout_requests` (0), `coupons` (2), `system_settings` (12), `audit_logs` (1), `maps_cache` (26).
- **Existing Secondary Indexes (8)**: `idx_otp_phone_role`, `idx_captains_dispatch`, `idx_trips_status`, `idx_trips_customer`, `idx_trips_captain`, `idx_trip_messages_trip`, `idx_wallet_tx_wallet`, `idx_notifications_user`.

### 4.2 Database Findings by Severity
- **CRITICAL — IEEE-754 `REAL` Monetary Columns (`db.py:86-406`, `pricing.py:164-229`)**:
  All monetary values use `REAL` (`float`) across `vehicle_categories`, `trips` (`base_fare`, `distance_fare`, `time_fare`, `waiting_fee`, `discount_amount`, `estimated_fare`, `final_fare`, `commission_amount`, `captain_net_amount`, `tip_amount`, `cancellation_fee_applied`), `shops`, `products`, `orders`, `order_items`, `delivery_packages`, `wallets.balance`, `wallet_transactions.amount`/`balance_after`, `payout_requests.amount`, and `coupons`. Binary floating-point drift corrupts financial reconciliation at scale. Must migrate to integer IQD minor units (`BIGINT`) or `NUMERIC(14,2)`.
- **CRITICAL — Nested `write_tx` Corrupts Outer Transaction (`customer_handlers.py:263,285` -> `maps.py:82,306,332` -> `db.py:525-531`)**:
  `handle_request_trip` starts `with write_tx(conn):` (`BEGIN IMMEDIATE`), then calls `compute_route(...)`. On cache miss, `_cache_set(...)` opens a nested `with write_tx(conn):` (`BEGIN IMMEDIATE`), raising `sqlite3.OperationalError`, executing `conn.execute("ROLLBACK")` (`db.py:530`) on the active connection, and swallowing the exception in `maps.py:90-91` — silently rolling back outer trip transaction state.
- **HIGH — Missing Partial Unique Constraints**:
  - `trips`: No partial unique indexes enforcing 1 active trip per customer (`WHERE status IN (...)`) or 1 active trip per captain (`WHERE captain_id IS NOT NULL AND status IN (...)`); enforced only in Python (`customer_handlers.py:273-278`, `captain_handlers.py:363`).
  - `captain_vehicles` (`db.py:153-169`): Missing partial unique `(captain_id) WHERE is_active = 1` and missing unique `(plate_number, plate_governorate)`.
  - `users` (`db.py:20-21`): `phone` and `email` have table-wide `UNIQUE` instead of partial `WHERE deleted_at IS NULL`, preventing re-signup after soft deletion.
  - `payout_requests` (`db.py:393-396`): Stores both `captain_id` and `user_id` without composite FK consistency guarantee.
- **HIGH — Missing Indexes Across Hot Foreign Keys & Queries**:
  - `auth_tokens(user_id)`, `auth_tokens(expires_at)` (full table scan on expiry/cleanup/session listing).
  - `captain_vehicles(captain_id, is_active)`, `captain_vehicles(vehicle_category_id)`.
  - `captain_documents(captain_id)` (queries by `captain_id` rely only on left prefix of `UNIQUE`, missing status filter).
  - `payout_requests(captain_id, status)` and `(status, id)`.
  - `complaints(status, user_id)` and `(trip_id)`.
  - `orders(customer_id, status)`, `orders(shop_id)`, `orders(captain_id)`, `order_items(order_id)`, `order_items(product_id)`.
  - `delivery_packages(customer_id, status)`, `delivery_packages(captain_id)`.
  - `saved_addresses(user_id)`.
  - `reviews(reviewable_type, reviewable_id)` (`format_trip` runs `SELECT 1 FROM reviews WHERE reviewable_type='trip' AND reviewable_id=?` per trip!).
  - `trips(created_at)`, `audit_logs(created_at)`, `maps_cache(expires_at)`, `otp_codes(expires_at)`.
- **HIGH — Single-Writer Lock Contention & Missing Row-Level Locks**:
  SQLite WAL serializes all writes (`BEGIN IMMEDIATE`), creating a write bottleneck across concurrent GPS updates (`captain/location/update`), trip dispatch, wallet transactions, and `maps_cache` writes inside GET handlers (`maps.py:113-332`).
- **MEDIUM — Query Bottlenecks, Index Busting & Unbounded Table Growth**:
  - `admin_handlers.py:683-687,715`: `substr(created_at, 1, 10)` prevents index usage on `trips.created_at`.
  - `admin_handlers.py:81`: Leading wildcard `LIKE '%q%'` on `trips` triggers full scan.
  - N+1 query loops: `admin_handlers.py:65-66` (`overview` calls `format_captain`/`format_trip` per row), `admin_handlers.py:247` (`SELECT COUNT(*)` per customer), `customer_handlers.py:208` (`estimate_fares` calls `find_nearby_captains` inside every vehicle category iteration), `serializers.py:32-135` (per-trip subqueries for category, customer, captain, vehicle, wallet, review).
  - Full-table Python filters: `pricing.py:36-47` (`determine_zone_surge`) loads all active zones per fare calc; `dispatch.py:107` reads all `pending` trips every `5s`.
  - Unbounded growth: No scheduled retention/TTL cleanup for `otp_codes`, expired `auth_tokens`, `maps_cache`, or `audit_logs`.

---

## 5. Security, Real-Time & DevOps Audit (`CRITICAL | HIGH | MEDIUM | LOW`)

### 5.1 CRITICAL Findings
1. **Transaction Corruption via Nested `write_tx`** (`customer_handlers.py:285`, `maps.py:82,90`, `db.py:530`): Uncached route calculation rolls back active booking transactions silently.
2. **Default Admin Password, Demo Login & Sandbox Top-Up Minting** (`db.py:610,636,645`, `auth_handlers.py:367-377`, `customer_handlers.py:535-565`): `sandbox_otp_enabled` defaults to `'1'`, enabling `POST /admin/auth/demo-login`, seeded `admin@darbi.iq` / `darbi2026`, `demo_otp` disclosure, and unverified `POST /customer/wallet/topup` up to `1,000,000 IQD` per call without payment gateway verification.
3. **In-Memory Single-Process SSE Broker & Thread-per-Connection Exhaustion** (`server.py:23,112-155`, `events.py:24-108`): `ThreadingHTTPServer` holds an OS thread per SSE client (`15s` keepalive loop); `EventBroker` stores `deque(maxlen=500)` and `Queue(maxsize=256)` in RAM only (lost on restart, drops events on slow clients, zero multi-worker/horizontal fanout).
4. **Cleartext HTTP & Missing TLS Pinning in Flutter** (`api_endpoints.dart:8`, `AndroidManifest.xml:32`, `Info.plist:45`): Defaults to `http://10.0.2.2:8085/api/v1` with `usesCleartextTraffic="true"` and `NSAllowsLocalNetworking`.
5. **Hardcoded Placeholder Maps API Keys & Non-Buildable Mobile Config** (`AndroidManifest.xml:36-37`, `Info.plist:34-35`, `android/app/build.gradle:34,48`): Static `YOUR_GOOGLE_MAPS_API_KEY` tracked in manifests instead of secret injection; missing native Gradle/Xcode/Web runners; debug signing on release.
6. **Zero CI/CD, Containerization & DB Backup/Restore** (`.github/workflows/`, `Dockerfile`, `docker-compose.yml` absent): No automated test/analyze/build gates and no automated SQLite `.backup` or WAL shipping.

### 5.2 HIGH Findings
1. **Unverified Captain Registration Mints Valid Tokens** (`auth_handlers.py:209-210,309`): `POST /captain/auth/register` wraps `_verify_otp_row` in `if body.get("otp"):` — omitting `otp` issues a real `role='captain'` Bearer token without verifying phone ownership.
2. **Unsalted Deterministic 4-Digit OTP Hash** (`security.py:80-81`): `sha256(f"{phone}:{role}:{otp}")` without secret HMAC pepper allows instant offline brute-force of all `9,000` PINs if `otp_codes` leaks.
3. **Bearer Session Token in URL Query String** (`http_utils.py:44-45`, `server.py:115`, `sse_service.dart:61`, `api_endpoints.dart:21`): `?token=<TOKEN>` exposes 30-day session credentials in server/proxy/browser logs and referrers.
4. **Unvalidated KYC File URLs & 2MB Data URIs** (`captain_handlers.py:73-113`, `auth_handlers.py:245-261`): `captain_documents.file_url` stores arbitrary raw URLs/strings without MIME/magic-byte inspection or private object storage (risk of `javascript:` / `<svg>` stored XSS and SSRF).
5. **No Brute-Force Rate Limiting**: Only OTP *request* checks DB counts (`auth_handlers.py:59-65`); zero IP/account throttling on `/admin/auth/login` (`auth_handlers.py:351-364`), `verify-otp`, `/maps/*`, or general APIs, and no `429` load/abuse tests.
6. **Mid-Ride Pricing Mutation** (`captain_handlers.py:482-491`): Transitioning to `completed` recalculates fare using *live* `zones.surge_multiplier` and `vehicle_categories` instead of booking-time snapshot rates, allowing admin edits mid-trip to change customer fare.
7. **SSE Cross-Captain PII & Broad Admin Event Broadcasts** (`captain_handlers.py:392-397`, `customer_handlers.py:406-412`, `events.py:86-87`): `trip.updated`/`trip.cancelled` publish to `roles=["captain", "admin"]` (sending customer phone/addresses to unrelated online captains); `events.py:86` sends every `wallet.updated` and `notification.created` to all `admin`/`dispatcher` connections.
8. **Global Maps Lock Bottleneck & External Free-Tier Dependency** (`maps.py:94-100`): `_nominatim_lock` sleeps `1.05s` synchronously per thread, stalling concurrent requests; Nominatim/OSRM lack production SLA.
9. **Access Log Suppression & Sparse Audit Trail** (`server.py:37-38`, `db.py:744-752`): `log_message` is a no-op; `audit_logs` captures only admin/captain subset without IP, user-agent, or trace ID.
10. **No Offline / Connectivity Resync & Missing Load Tests**: Flutter lacks `connectivity_plus` reconnect sync; no `k6`/`locust` performance benchmarks exist.

### 5.3 MEDIUM Findings
1. **Wildcard CORS (`server.py:41`)**: `Access-Control-Allow-Origin: *` must be restricted to allowlisted domains (critical prerequisite if cookies/credentials are ever enabled).
2. **Token Lifecycle Gaps (`security.py:84-118`, `api_client.dart:150-158`)**: 30-day static tokens never update `last_used_at`, have no refresh/rotation (`/auth/refresh`), and have no revoke-all-sessions mechanism; client `401` causes immediate mid-trip logout.
3. **Cancellation Fee & Wallet Escrow Gaps (`customer_handlers.py:303-306,382-391`)**: `wallet_debit` return value (`None`) is ignored on cancellation fee (records `cancellation_fee_applied` with zero debit on insufficient wallet, and skips fee entirely on cash trips); `request_trip` checks balance without reserving an escrow hold, letting concurrent food/delivery orders drain wallet before trip settlement.
4. **Exception Detail Leakage & Unguarded `int()` Casts (`router.py:27-28`, `customer_handlers.py:489,708,727`)**: Malformed `?page=abc` / IDs throw uncaught `ValueError`, returning HTTP `500` with raw `{err}` string to callers instead of `422`.
5. **Slowloris Risk on HTTP Body Read (`server.py:92`)**: No per-socket read timeout on `rfile.read(length)`.
6. **Flutter Architecture & Error Handling**: `api_client.dart:18` singleton coupled into `StatefulWidget` screens; missing `ErrorWidget.builder` / `PlatformDispatcher.onError`; `Accept-Language` sent (`api_client.dart:54`) instead of whitelisted `X-App-Locale` (`server.py:43`).

### 5.4 LOW Findings
1. **Static Path Prefix Check (`server.py:159`)**: `str(target).startswith(str(self.server.web_dir))` risks sibling-prefix match (use `Path.is_relative_to`).
2. **SSE Sequence Reset on Restart (`events.py:27,41`)**: `_seq` resets to `0` on server restart, causing reconnecting clients with higher `Last-Event-ID` to miss new events.
3. **Doc Table Count Drift (`docs/DATABASE_SCHEMA.md:39`)**: States `27` tables instead of `28` (`maps_cache`).
4. **Missing Automated Rate-Limit/WS/Flutter CI Coverage**: No tests for `429` limits, WebSockets, or `flutter test` in CI.

---

## 6. Confirmed Flutter ↔ Backend Live Contract Mismatches (`#105`)

| Area | Client Expectation (`darbi_customer_app/`) | Server Reality (`darbi_server/`) | Impact | Severity |
|---|---|---|---|---|
| **Trip History** | `ApiClient.getTripHistory` (`api_client.dart:466-473`) expects list/ignores `items` | `customer_handlers.py:507` returns `data: {"items": [...], "pagination": ...}` | History always empty | **HIGH** |
| **Create Address** | `ApiClient.createAddress` (`:550-557`) sends `{label, address}` | `customer_handlers.py:149-156` requires `{title, type, address_text}` | `422 Unprocessable` | **HIGH** |
| **Wallet Gateways & Top-Up** | `WalletScreen` (`wallet_screen.dart:160-173`) sends `'zaincash'`/`'qicard'`; `:516` expects `transactions` | `config.py:70` requires `'zain_cash'`/`'qi_card'`; `topup` omits `transactions` | `422` + clears list | **HIGH** |
| **Notifications** | `NotificationItemModel` (`account_models.dart:44-53`) reads `title`/`body`/`is_read` | `shared_handlers.py:88-96` returns `title_ar`/`title_en`/`body_ar`/`body_en`/`read_at` | Blank notifications | **HIGH** |
| **SSE Envelope** | `SseService` (`sse_service.dart:80-95`) forwards `{id, event, data}` directly | `events.py:62-68` wraps payload in `{"id":..,"event":..,"data":{...}}` | Breaks trip/GPS/chat sync | **HIGH** |
| **Orders & Delivery** | `placeOrder` (`:613-635`) omits lat/lng, reads `id`, `getShops` sends `q`; `delivery` (`:650-703`) omits coords & sends `notes` | Requires `delivery_lat`/`delivery_lng`, returns `order_id`, expects `search`, `pickup_lat/lng`, `dropoff_lat/lng`, `package_description` | `422` / broken parse | **HIGH** |
| **Locale Header** | `api_client.dart:54` sends `Accept-Language` | `server.py:43` CORS allows `X-App-Locale` | Locale header blocked | **MEDIUM** |
