# DARBI Platform — Target Enterprise Architecture

> **Design Objective:** Evolve DARBI from a single-process Python `ThreadingHTTPServer` + SQLite prototype and standalone customer app into a horizontally scalable, secure, multi-app enterprise platform while preserving `/api/v1/*` backward compatibility (`{success, message, data, code, errors}`, 250-step `IQD` rounding, 8-state trip lifecycle, and SSE event parity) during transition.

---

## 1. High-Level Target Architecture

```mermaid
flowchart TB
    subgraph Apps["Unified Client Applications"]
        M_CUST["Flutter Customer App<br/>(Android / iOS / Web)"]
        M_CAPT["Flutter Captain App<br/>(Foreground/Background GPS + KYC)"]
        M_ADM["Flutter Admin Web Console<br/>(Live Ops, Dispatch, Finance, KYC)"]
        WEB_PV["web_preview/ Fallback<br/>(Pre-compiled Tailwind CSS)"]
    end

    subgraph Packages["Flutter Melos Monorepo (packages/darbi_*)"]
        PKG["darbi_core | darbi_api | darbi_models | darbi_auth<br/>darbi_maps | darbi_ui | darbi_localization | darbi_notifications"]
    end

    subgraph Edge["Ingress & Security"]
        TLS["Reverse Proxy / TLS 1.3<br/>Strict CORS Allowlist | WAF | Body Limits"]
    end

    subgraph Backend["FastAPI Modular Monolith (Uvicorn / Gunicorn Workers)"]
        API["FastAPI Domains<br/>auth | trips | pricing | wallet | maps | commerce | delivery | admin"]
        RT["Realtime Gateway<br/>SSE (POST /events/ticket) + WebSocket (/api/v1/ws)"]
        WRK["Async Background Workers (arq / Celery)<br/>5s Trip Timeout | TTL Purge | FCM Push | Backups"]
    end

    subgraph Infra["Stateful Data & External Services"]
        PG["PostgreSQL 16 (+ PostGIS)<br/>BIGINT/NUMERIC(14,2) Money | Partial Unique Indexes | Alembic"]
        REDIS["Redis 7<br/>Streams/PubSub | Rate Limits | Maps TTL Cache | Token Revocation"]
        S3["Private Object Storage (S3 / MinIO)<br/>KYC Docs (Presigned URLs + Magic-Byte Check)"]
        EXT["Google Maps / OSRM / Nominatim<br/>+ FCM Push Gateway"]
    end

    M_CUST & M_CAPT & M_ADM --> PKG
    PKG & WEB_PV -->|HTTPS + WSS + SSE| TLS
    TLS --> API
    TLS --> RT
    API & WRK --> PG
    API & RT & WRK --> REDIS
    API --> S3
    API & WRK --> EXT
```

---

## 2. Backend Modular Monolith (`FastAPI` + `SQLAlchemy 2.0` + `Alembic`)

### 2.1 Process & Domain Architecture
- **Runtime**: `FastAPI` + `Pydantic v2` running on `Uvicorn`/`Gunicorn` (`ASGI`) with async I/O, replacing thread-per-connection `ThreadingHTTPServer`.
- **Modular Monolith Boundaries (`darbi_api/app/`)**:
  - `core/`: `settings` (`pydantic-settings`), structured JSON access/error logger with request correlation IDs, exception handlers returning uniform `{success, message, code, data, errors}` (never exposing raw tracebacks or SQLite/SQL errors), strict CORS allowlist, Redis sliding-window rate limiter.
  - `domains/auth/`: Phone OTP (HMAC-peppered hash), mandatory OTP verification on `/captain/auth/register`, Argon2id/PBKDF2 admin auth, short-lived `access_token` (`15m`) + rotating `refresh_token` (`POST /api/v1/auth/refresh`), `POST /api/v1/auth/logout-all`, `POST /api/v1/devices/fcm-token`, scoped single-use SSE/WS tickets (`POST /api/v1/events/ticket`, 30s TTL).
  - `domains/trips/`: 8-state trip machine, `Idempotency-Key` protection, `SELECT ... FOR UPDATE` / conditional atomic accept & admin assign, booking-time fare snapshot (`base_fare`, `per_km_rate`, `per_minute_rate`, `surge_multiplier`, `commission_rate` immutable after booking), cancellation fee + cash/wallet debt enforcement, customer/captain ratings & tips.
  - `domains/pricing/` & `domains/wallet/`: Deterministic `Decimal`/integer IQD arithmetic, double-entry ledger reconciliation, optional escrow reservation on wallet-funded trips, payment gateway webhook verification (`sandbox` gated strictly to non-prod `APP_ENV`).
  - `domains/commerce/` & `domains/delivery/`: Complete customer/captain/admin lifecycles for Food/Market orders and Parcel Delivery (creation, captain assignment, status transitions, cancellation & wallet refund, history, `PUT /api/v1/customer/addresses/{id}`).
  - `domains/maps/`: Async `httpx` client with strict timeouts, provider abstraction (`Google Places/Routes v2`, `Nominatim`, `Photon`, `OSRM`, geometric `fallback`), distributed Redis rate-limiter (replacing global `threading.Lock` sleep) + Redis TTL cache decoupled from database transactions.
  - `domains/admin/`: Paginated queries eliminating N+1 loops, sargable `TIMESTAMPTZ` range filters, KYC decision workflow, zone surge management, system settings, coupon CRUD, payout approval/rejection, audit logs with actor IP/user-agent/request ID.
  - `domains/realtime/`: Unified Redis Streams/PubSub broker powering both SSE (`GET /api/v1/events/stream`) with cluster-wide monotonic IDs and bidirectional WebSockets (`WS /api/v1/ws`), enforcing strict room scoping (`trip:{id}`, `captain:{id}`, `user:{id}`, `admin:ops`).

---

## 3. PostgreSQL 16 Target Data Architecture

### 3.1 Schema & Type Modernization (`Alembic`)
| Concern | Current SQLite (`darbi_server/db.py`) | Target PostgreSQL 16 |
|---|---|---|
| **Monetary Columns** | IEEE-754 `REAL` (`float`) | `BIGINT` IQD integer minor units or `NUMERIC(14, 2)` across all 11 money tables |
| **Timestamps** | ISO-8601 `TEXT` (`substr` filters) | Native `TIMESTAMPTZ` with B-tree indexes for range scans |
| **Booleans & JSON** | `INTEGER (0/1)` and raw `TEXT` | Native `BOOLEAN` and `JSONB` (e.g. `rejected_captain_ids`, `audit_logs.details`, `notifications.data`) |
| **Active Trip Uniqueness** | App-level query checks only | Partial `UNIQUE` indexes: `uq_one_active_trip_per_customer` & `uq_one_active_trip_per_captain` |
| **Active Vehicle & Plates** | Duplicate active vehicles possible | Partial `UNIQUE(captain_id) WHERE is_active = TRUE` and `UNIQUE(plate_number, plate_governorate)` |
| **Soft-Deleted Users** | Global `UNIQUE` on `phone`, `email` | Partial `UNIQUE(phone) WHERE deleted_at IS NULL` & `UNIQUE(email) WHERE deleted_at IS NULL` |
| **Missing FK/Query Indexes** | Only 8 secondary indexes across 28 tables | Indexed FKs & hot paths (`auth_tokens(user_id, expires_at)`, `captain_vehicles`, `captain_documents`, `payout_requests`, `complaints`, `orders`, `order_items`, `delivery_packages`, `saved_addresses`, `reviews(reviewable_type, reviewable_id)`, `trips(created_at)`, `audit_logs(created_at)`, `otp_codes(expires_at)`) |
| **Ledger Integrity** | `payout_requests` dual FK mismatch; no balance invariant | Composite FK or derived `captain_id`; transactional `SELECT ... FOR UPDATE` on `wallets` + check constraints preventing unintended negative balances |
| **Zone Surge & Dispatch** | Python Haversine over full table scan | PostGIS `GEOGRAPHY(Point, 4326)` + `GiST` spatial indexes (with pure-SQL/Python fallback when PostGIS unavailable) |
| **Table Hygiene** | Unbounded `otp_codes`, `maps_cache`, `auth_tokens` | Periodic worker TTL purge; `maps_cache` offloaded to Redis (PG fallback optional) |

---

## 4. Flutter Enterprise Monorepo & Multi-App Architecture

### 4.1 Workspace Layout (`Melos`)
```text
D:\DARBI\
├── melos.yaml
├── pubspec.yaml                  # Dart workspace root
├── apps/
│   ├── darbi_customer_app/       # Migrated & repaired Customer Android/iOS/Web app
│   ├── darbi_captain_app/        # New native Captain app (foreground GPS, KYC camera, ride alerts)
│   └── darbi_admin_app/          # New Flutter Web Ops Dashboard
└── packages/
    ├── darbi_core/               # Env config, ErrorBoundary, Logger, Result/Failure, DI helpers
    ├── darbi_models/             # Immutable DTOs matching exact darbi_server / FastAPI contracts
    ├── darbi_api/                # Dio client (X-App-Locale, Idempotency-Key, token refresh interceptor, SSE/WS client)
    ├── darbi_auth/               # Secure token storage, refresh rotation, biometric lock, role session state
    ├── darbi_maps/               # Google Maps widget + OSRM/OSM tile fallback + background Geolocator foreground service
    ├── darbi_ui/                 # Design system, bundled IBM Plex Sans Arabic TTFs, offline banner, responsive layouts
    ├── darbi_localization/       # Unified AR (RTL) / EN (LTR) AppLocalizations across all 3 apps
    └── darbi_notifications/      # firebase_messaging + flutter_local_notifications + deep-link routing
```

### 4.2 Client Reliability & Real-Time Upgrades
- **Riverpod Repository Isolation**: Move direct `ApiClient` singleton calls out of `StatefulWidget` screens into testable Riverpod repositories/controllers.
- **Native Build & Secret Hygiene**: Generate complete Android (`build.gradle`, `settings.gradle`, `gradlew`, `MainActivity.kt`, release keystore config), iOS (`Runner.xcodeproj`, `AppDelegate.swift` with `GMSServices.provideAPIKey`, `Podfile`), and Web runners; inject `GOOGLE_MAPS_API_KEY` via `local.properties` / `.xcconfig` / `--dart-define` (zero keys committed to Git).
- **Offline & Background Resilience**: `connectivity_plus` triggers immediate REST + SSE/WS state resync on reconnect; Captain app configures Android Foreground Service notification for continuous GPS location updates during online/active trips.

---

## 5. Security, Storage, Observability & CI/CD Architecture

### 5.1 Security Controls
- **Transport & CORS**: HTTPS + WSS only in production (`usesCleartextTraffic=false`, `NSAllowsLocalNetworking=false`, optional SSL/certificate pinning); explicit `CORS_ALLOWED_ORIGINS`.
- **Auth & OTP**: `15m` access tokens + `30d` single-use rotating refresh tokens with reuse detection; `POST /events/ticket` eliminates `?token=` query leaks; 4-digit/6-digit OTPs hashed with `HMAC-SHA256(OTP_PEPPER, ...)` + Redis IP/phone/account rate limits on `/auth/*`, `/admin/auth/login`, `/maps/*`.
- **KYC Storage**: `POST /captain/documents` uploads binary images (`JPEG`/`PNG`/`PDF`) to backend validator -> checks magic bytes & max byte limit -> writes to private S3/MinIO bucket -> serves via short-lived authorized presigned URLs only to owner/admin.
- **Production Guardrails**: Boot-time fail-fast check prevents starting in `APP_ENV=production` with `sandbox_otp_enabled=1` or default admin credentials.

### 5.2 Observability, Backups & CI/CD
- **CI/CD (`.github/workflows/`)**:
  - Backend pipeline: `ruff` / `mypy` + `pytest` (unit, contract, concurrency, `429` rate limits, Alembic upgrade/downgrade against ephemeral Postgres/Redis containers).
  - Flutter pipeline: `melos bootstrap`, `melos run analyze` (`--fatal-infos`), `melos run test`, `flutter build apk --debug`, `flutter build web`.
  - Load/E2E gate: `k6`/`locust` dispatch & GPS throughput suite + Playwright/Chrome CDP checks.
- **Containerization & Backups (`infrastructure/`)**: `Dockerfile`, `docker-compose.yml` (FastAPI, Worker, PostgreSQL 16, Redis 7, MinIO, Nginx/Caddy), automated daily `pg_dump` / continuous WAL archiving + restore verification drill, and pre-compiled Tailwind CSS build step for `web_preview/` fallback.
