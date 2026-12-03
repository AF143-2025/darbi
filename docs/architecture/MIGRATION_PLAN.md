# DARBI Platform — Phased Migration Plan & Change Specifications (Phases 2–10)

> **Execution Strategy:** Incremental, backward-compatible migration preserving `/api/v1/*` availability and `21+` passing `pytest` contracts at every milestone. Every phase maintains a verified fallback to `darbi_server` + `darbi.db` + `web_preview/` until target verification gates pass.
>
> **Pre-Phase-2 Environment Note:** Host `D:\DARBI\` currently has `Python 3.15.2`, `pytest 9.2.0`, OpenJDK `25.0.5.1`, and `git`, while `flutter`, `dart`, `melos`, `gradle`, `adb`, `docker`, `psql`, `alembic`, `uvicorn`, and `fastapi` are missing. Phase 2 starts immediately with Python stdlib hotfixes and CI/container specs; Phases 3–10 require installing/provisioning the corresponding SDKs/containers (`Docker`, `PostgreSQL`, `Redis`, `Flutter SDK`).

---

## 1. Phase Sequence Overview

| Phase | Focus | Primary Gate / Outcome |
|---|---|---|
| **Phase 2** | Critical `darbi_server` Hotfixes, CI/Docker Skeleton & `429`/Contract Tests | Zero nested `write_tx` rollbacks, secure OTP/captain auth, snapshot fares, Docker/GH Actions definitions |
| **Phase 3** | Flutter Contract Fixes & Native Build Restoration | `darbi_customer_app` aligns with all 6+ API/SSE contracts and compiles Android/iOS/Web |
| **Phase 4** | PostgreSQL 16 + Alembic Schema & SQLite ETL Reconciliation | `BIGINT`/`NUMERIC` money, partial unique indexes, 18+ new indexes, verified checksum ETL |
| **Phase 5** | FastAPI Modular Monolith, Async Maps & Redis Auth/Rate Limits | Full `pytest` contract parity on ASGI + rotating refresh tokens + Redis throttling |
| **Phase 6** | Redis Pub/Sub SSE + WebSocket Hub, Background Workers, KYC S3 & Backups | Cluster-safe `Last-Event-ID`, room-isolated SSE/WS, private KYC storage, automated PG backups |
| **Phase 7** | Flutter Melos Monorepo & 8 Shared `packages/darbi_*` Extraction | Shared core/API/models/auth/maps/UI/l10n + bundled Arabic TTF fonts + `connectivity_plus` |
| **Phase 8** | New `darbi_captain_app` & `darbi_admin_app` + Commerce/Delivery Completion + Pre-compiled `web_preview/` | Native Captain GPS/KYC + Admin Web Ops + `PUT /addresses/{id}` + order/delivery flows |
| **Phase 9** | FCM Push Notifications & Bi-directional WebSocket Chat/Telemetry | End-to-end terminated/background alerts (`darbi_notifications`) + live WS chat/GPS |
| **Phase 10** | Production Hardening, Load Testing (`k6`/`locust`), Signing & Cutover | Release keystore, TLS/cert pinning, load SLA sign-off, production switchover |

---

## 2. Detailed Change Specifications (Every Change Requires 6 Mandatory Criteria)

### Change 2.1 [CRITICAL] — `darbi_server` Integrity, Transaction & Auth Safety Hotfixes (Phase 2)
- **Why needed:** Fixes critical production defects immediately inside runnable `darbi_server`: nested `write_tx` corrupting `request_trip` via `maps.py:_cache_set`; unverified OTP-less token minting on `/captain/auth/register`; unsalted 4-digit OTP hashes; mid-trip fare mutation when live surge/rates change; cross-captain SSE PII leaks (`roles=["captain"]` on `trip.updated`/`cancelled`); unguarded `int()` HTTP `500`s leaking raw exceptions; silent `cancellation_fee` misses and lack of wallet escrow holds; `Path.is_relative_to` static check; and unsafe default `sandbox` / `admin@darbi.iq` flags.
- **Files affected:** `darbi_server/maps.py`, `darbi_server/db.py`, `darbi_server/security.py`, `darbi_server/http_utils.py`, `darbi_server/router.py`, `darbi_server/server.py`, `darbi_server/events.py`, `darbi_server/handlers/{auth_handlers,customer_handlers,captain_handlers}.py`, `tests/test_api_contracts.py`, `tests/test_concurrency_and_maps.py`.
- **Potential breaking changes:** `POST /api/v1/captain/auth/register` rejects requests missing a valid `otp` (`422`); setting `sandbox_otp_enabled=0` or `DARBI_ENV=production` disables `demo-login`, `demo_otp`, and sandbox wallet topups; `?token=` query auth on SSE transitions to `POST /events/ticket` (with temporary backwards-compat toggle during Phase 3 Flutter rollout).
- **Dependencies:** None (Python 3.15 stdlib only).
- **Testing strategy:** Run existing `24` `pytest` specs plus new tests for: uncached-route `request_trip` atomicity, OTP-less captain registration `422`, mid-ride surge-edit fare invariance, cash/insufficient-balance cancellation debt, unrelated-captain SSE non-delivery, and `?page=abc` returning `422` without traceback.
- **Rollback strategy:** Feature-toggle `LEGACY_SSE_QUERY_TOKEN` / git revert commit on `darbi_server/` with zero database schema migration impact.

### Change 2.2 [CRITICAL] — Containerization, CI/CD Gates & Pre-Compiled Web Assets (Phase 2 & 8)
- **Why needed:** Eliminate "works only on one host" blind spots (`0` CI pipelines, `0` Dockerfiles) and remove runtime `cdn.tailwindcss.com` dependency in `web_preview/` (`#104`).
- **Files affected:** New `Dockerfile`, `docker-compose.yml` (FastAPI/darbi_server, Postgres, Redis, MinIO, worker), new `.github/workflows/ci.yml`, `web_preview/{index,captain,admin}.html`, new `web_preview/assets/tailwind.css`.
- **Potential breaking changes:** Requires Docker Engine / GitHub runners for automated builds; `web_preview/` shifts from inline CDN `<script>` to compiled static CSS asset.
- **Dependencies:** Docker, Docker Compose, Tailwind standalone CLI (or Node/npm in build stage only).
- **Testing strategy:** CI executes `pytest` (`test_api_contracts.py`, `test_concurrency_and_maps.py`, `test_web_frontend_static.py`), container health checks, and headless Chrome E2E verification.
- **Rollback strategy:** Continue running `python -m darbi_server` directly on host port `8085` and keep backup of pre-compiled HTML header tags until verified.

### Change 3.1 [CRITICAL] — Flutter Live Contract Fixes & Native Android/iOS/Web Runner Restoration (Phase 3)
- **Why needed:** Fix all `6` confirmed API/SSE payload mismatches + `X-App-Locale` mismatch preventing `darbi_customer_app` from working against `darbi_server`, restore missing native build scaffolding, and remove hardcoded `YOUR_GOOGLE_MAPS_API_KEY` and cleartext/debug-signing defaults (`#105`).
- **Files affected:** `darbi_customer_app/lib/core/network/{api_endpoints,api_client}.dart`, `lib/core/services/sse_service.dart`, `lib/models/account_models.dart`, `lib/features/{wallet,taxi,food_market,delivery}/*.dart`, `darbi_customer_app/android/` (root Gradle, `MainActivity.kt`, `res/*`, `app/build.gradle`), `darbi_customer_app/ios/` (`Runner.xcodeproj`, `AppDelegate.swift`, `Podfile`, `Assets.xcassets`), `darbi_customer_app/web/`, `.gitignore`.
- **Potential breaking changes:** Requires CI/developer setup of `local.properties` / `DartDefines.xcconfig` with `GOOGLE_MAPS_API_KEY` and release keystore properties; release builds disallow cleartext `http://`.
- **Dependencies:** Flutter SDK (`>=3.2.0` / current stable), Android SDK 34 + Gradle (compatible with JDK), Xcode (macOS runner for iOS).
- **Testing strategy:** `Dio` mock adapter unit tests covering all 6 fixed endpoints & SSE unwrap, live integration against `darbi_server`, `flutter analyze --fatal-infos`, `flutter test`, `flutter build apk --debug`, and `flutter build web`.
- **Rollback strategy:** Maintain dual-key fallbacks in model `fromJson` factories (`title_ar ?? title`, `data['items'] ?? data`) and fall back to OSM tiles (`flutter_map`) if Google Maps SDK key is absent.

### Change 4.1 [CRITICAL] — PostgreSQL 16 + SQLAlchemy 2.0 + Alembic + Minor-Unit Money & Indexes (Phase 4)
- **Why needed:** Remove SQLite single-writer lock bottleneck, eliminate IEEE-754 `REAL` floating-point drift in financial tables, add missing partial unique constraints (`uq_one_active_trip_*`, `uq_one_active_vehicle_per_captain`, soft-delete `phone`/`email`) and `18+` missing FK/query indexes, replace `substr(created_at, 1, 10)` and N+1 scans, and guarantee ledger consistency.
- **Files affected:** New `darbi_api/app/models/*.py`, `darbi_api/alembic/versions/*`, new `scripts/migrate_sqlite_to_pg.py`, `docs/DATABASE_SCHEMA.md` (fix `28` tables count and document PG schema).
- **Potential breaking changes:** None on external `/api/v1/*` JSON contracts (API continues emitting `IQD` numbers and ISO UTC timestamps); internal data access switches from `sqlite3` SQL strings to async SQLAlchemy repositories (`SELECT ... FOR UPDATE`).
- **Dependencies:** PostgreSQL 16 (+ optional PostGIS), `sqlalchemy[asyncio]>=2.0`, `asyncpg`, `alembic`.
- **Testing strategy:** CI Alembic `upgrade head` -> `downgrade base` -> `upgrade head`; automated SQLite-to-PG parity verifier checking row counts, foreign keys, and `SUM(wallets.balance) == SUM(wallet_transactions credits - debits)`; concurrency tests proving DB partial unique index blocks double booking/accept even under parallel transactions.
- **Rollback strategy:** Take verified `sqlite3 .backup` snapshot prior to cutover; keep dual-read/smoke check window and revert upstream proxy to `darbi_server` + `darbi.db` if parity discrepancies appear (with reverse export playbook for any cutover window writes).

### Change 5.1 [CRITICAL] — FastAPI Modular Monolith, Async Maps Proxy & Redis Rate Limiting / Auth Rotation (Phase 5)
- **Why needed:** Replace `ThreadingHTTPServer` thread-per-connection model with async FastAPI domains, remove global `1.05s` blocking `_nominatim_lock` via async `httpx` + Redis cache, add `15m` access + rotating refresh tokens, restrict CORS allowlist, and block brute force via Redis `429` rate limits.
- **Files affected:** New `darbi_api/app/main.py`, `app/core/{config,security,rate_limit,cors,logging}.py`, `app/domains/{auth,trips,pricing,wallet,maps,admin}/*.py`.
- **Potential breaking changes:** Auth responses add `refresh_token` and `expires_in`; `/admin/auth/login`, OTP, and `/maps/*` enforce `429 Too Many Requests`; strict `CORS_ALLOWED_ORIGINS` rejects unlisted browser origins. Existing 30-day opaque tokens retain configurable grace validation during client upgrade.
- **Dependencies:** `fastapi`, `uvicorn[standard]`, `pydantic-settings`, `httpx`, `redis[hiredis]`, Redis 7.
- **Testing strategy:** Run entire `pytest` contract & concurrency suite against FastAPI ASGI app, add dedicated `429` rate-limit tests, token rotation + reuse-revocation tests, and mocked OSRM/Nominatim timeout fallback tests.
- **Rollback strategy:** Route traffic back to `darbi_server` on port `8085` via Nginx/Docker Compose upstream switch (shared Postgres or pre-cutover SQLite depending on Phase 4/5 cutover order).

### Change 6.1 [HIGH] — Redis Pub/Sub SSE + WebSocket Hub, Worker Queue, Private KYC Storage & Backups (Phase 6)
- **Why needed:** Enable horizontal multi-worker scaling (`events.py` in-memory broker replacement), prevent lost `Last-Event-ID` replays across restarts using Redis Stream IDs, isolate SSE/WS room targets, enforce binary MIME/magic-byte validation & private S3/MinIO KYC storage, offload `5s` trip timeout sweepers/TTL purges to async workers, and automate encrypted DB backups.
- **Files affected:** `darbi_api/app/domains/realtime/{broker,sse,ws}.py`, `app/domains/captains/kyc_storage.py`, `app/workers/tasks.py`, `infrastructure/backup/pg_backup.sh`.
- **Potential breaking changes:** `POST /captain/documents` requires multipart file upload (with time-boxed migration toggle for legacy client metadata) and returns short-lived presigned URLs instead of raw strings; adds additive `WS /api/v1/ws` endpoint.
- **Dependencies:** Redis 7 (Streams/PubSub), `arq` (or `celery`), S3/MinIO + `boto3`, `pg_dump` / `wal-g`.
- **Testing strategy:** Multi-worker Uvicorn pub/sub delivery test, worker-restart `Last-Event-ID` replay test, SVG/polyglot KYC upload rejection (`422`), unauthorized presigned URL `403`, and automated backup + `pg_restore` drill in CI/staging.
- **Rollback strategy:** Keep REST polling fallback + SSE (`POST /events/ticket`) operational if WebSockets fail; retain legacy KYC URL read compatibility during transition.

### Change 7.1 [HIGH] — Flutter Melos Monorepo & 8 Shared Packages + Offline/Font Resilience (Phase 7)
- **Why needed:** Eliminate code/contract drift across upcoming Captain and Admin Flutter apps, remove runtime Google Fonts network dependency (`app_theme.dart:22`), decouple UI widgets from `ApiClient` singleton (`#105`), and guarantee offline/reconnect state recovery via `connectivity_plus`.
- **Files affected:** New `melos.yaml`, root `pubspec.yaml`, `packages/darbi_{core,models,api,auth,maps,ui,localization,notifications}/`, migrate `darbi_customer_app/` -> `apps/darbi_customer_app/`, bundled `IBM Plex Sans Arabic` `.ttf` fonts.
- **Potential breaking changes:** All Dart imports shift from relative/local paths to `package:darbi_*/...`; requires Dart SDK supporting pub/Melos workspaces.
- **Dependencies:** `flutter`, `dart`, `melos`, `flutter_riverpod`, `dio`, `flutter_secure_storage`, `connectivity_plus`.
- **Testing strategy:** Independent package unit tests (`darbi_models`, `darbi_api` interceptors, `darbi_auth` refresh rotation, `darbi_localization`), `melos run analyze`, `melos run test`.
- **Rollback strategy:** Preserve pre-monorepo `darbi_customer_app/` snapshot on protected Git branch/tag until `apps/darbi_customer_app` reaches 100% widget/integration test parity.

### Change 8.1 [CRITICAL/MEDIUM] — Build `darbi_captain_app` & `darbi_admin_app` + Commerce/Delivery Parity (Phase 8)
- **Why needed:** Replace web-only Captain/Admin prototypes with native Captain mobile (background foreground-service GPS, KYC camera upload, incoming trip alert) and Flutter Web Admin, while closing backend domain gaps (`PUT /customer/addresses/{id}`, order/delivery cancellation, history, and captain fulfillment endpoints).
- **Files affected:** New `apps/darbi_captain_app/`, new `apps/darbi_admin_app/`, `packages/darbi_maps/` background `geolocator` service, `darbi_api/app/domains/{addresses,commerce,delivery}/*.py`, `darbi_backend/` & `docs/API_DOCUMENTATION.md`.
- **Potential breaking changes:** Additive REST endpoints (`PUT /customer/addresses/{id}`, `/orders/{id}/cancel`, `/captain/orders/*`, `/captain/deliveries/*`); native Captain requires background location permission justifications for Play Store / App Store review.
- **Dependencies:** Phase 7 Melos packages, `geolocator` Android foreground service permissions, `image_picker`.
- **Testing strategy:** Captain 8-state machine & KYC-gate widget/unit tests, Admin role-guard & live dispatch tests, backend contract tests for order/delivery cancellation & wallet refunds, and cross-app E2E tests.
- **Rollback strategy:** Keep `web_preview/captain.html` and `web_preview/admin.html` (pre-compiled Tailwind) served by backend until Flutter Captain and Admin apps pass full QA acceptance.

### Change 9.1 [HIGH] — FCM Push Notifications & Bi-Directional WebSocket Chat/Telemetry (Phase 9)
- **Why needed:** Deliver ride offers, driver arrivals, and chat notifications when mobile apps are backgrounded or killed (`#104`, `#105`), and lower latency/server overhead for high-frequency captain GPS updates and in-trip chat (typing/read state).
- **Files affected:** `packages/darbi_notifications/`, `apps/darbi_{customer,captain}_app/`, `darbi_api/app/domains/auth/devices.py`, `app/workers/push.py`, `app/domains/realtime/ws.py`.
- **Potential breaking changes:** Requires Firebase project credentials (`google-services.json`, `GoogleService-Info.plist`, server service account JSON) and `POST /api/v1/devices/fcm-token`.
- **Dependencies:** `firebase_core`, `firebase_messaging`, `flutter_local_notifications`, `web_socket_channel`, `firebase-admin` (backend).
- **Testing strategy:** Mocked FCM dispatch worker tests, WebSocket auth/room isolation tests, mobile notification foreground/background tap routing tests, and E2E reconnect sync tests.
- **Rollback strategy:** Automatic fallback to existing SSE + `5s` REST polling if WebSocket handshake or FCM fails.

### Change 10.1 [HIGH] — Production Security Hardening, Load Testing (`k6`/`locust`), Release Signing & Cutover (Phase 10)
- **Why needed:** Verify cluster capacity under concurrent dispatch/SSE/GPS load, enforce production TLS/certificate pinning, replace debug Android release signing (`android/app/build.gradle:48`), enforce `sandbox=0` boot checks, and execute controlled cutover.
- **Files affected:** New `tests/load/{locustfile.py,k6_dispatch.js}`, `apps/darbi_{customer,captain}_app/android/app/build.gradle` (release `signingConfig`), `darbi_api/app/core/config.py` (prod boot assertions), TLS/reverse-proxy configs in `infrastructure/`.
- **Potential breaking changes:** Production refuses `http://` traffic and rejects self-signed/unpinned certs when pinning enabled; requires CI secrets for Android upload keystore and production env vars.
- **Dependencies:** `k6` or `locust`, release keystore, production domain TLS certificates.
- **Testing strategy:** Run load test suite hitting target SLA (`p95 < 250ms` dispatch/fare, concurrent SSE/WS stability), run full Chrome CDP + Playwright/Flutter integration suite, verify `pg_restore` drill, and complete security checklist.
- **Rollback strategy:** Blue/green container tag + Nginx upstream switch back to prior stable deployment + pre-cutover PG snapshot.

---

## 3. Summary Risk Register
| Risk | Likelihood | Impact | Mitigation Built Into Plan |
|---|---|---|---|
| **Financial drift / split-brain during SQLite -> PG ETL** | Medium | Critical | Offline freeze window + row-count/ledger balance reconciliation assertions + rollback `.backup` |
| **Client breakage during auth/SSE/payload alignment** | High | High | Fix contract bugs on Flutter side + feature-flagged transition grace (`LEGACY_SSE_QUERY_TOKEN` & refresh grace) |
| **Missing local SDKs delaying native Flutter verification** | High | High | Execute Phase 2 Python/CI/Docker work immediately while CI GitHub runners / local Flutter+Docker toolchain are provisioned |
| **External Nominatim/OSRM rate bans under scale** | High | Medium | Redis TTL caching + rate throttling + async `httpx` fallback + optional `GOOGLE_MAPS_API_KEY` |
