# توثيق واجهات برمجة التطبيقات (API Documentation) | مشروع DARBI
## الإصدار: V2.0 (Unified Python + SQLite REST & SSE Server)

تعتمد منصة **DARBI** خادماً مركزياً موحداً (`darbi_server/`) يخدم نفس المصدر (`Same-Origin`) على المنفذ `8085` لكل من:
1. **تطبيق الزبون الويب والموبايل** (`web_preview/index.html` و `darbi_customer_app`)
2. **تطبيق الكابتن** (`web_preview/captain.html`)
3. **لوحة تحكم الإدارة** (`web_preview/admin.html`)

---

## 1. المعايير العامة والترويسات (Headers & Standards)

- **Base URL:** `http://localhost:8085/api/v1` (أو رابط النفق `https://<tunnel>.serveousercontent.com/api/v1`)
- **Headers القياسية:**
  ```http
  Accept: application/json
  Content-Type: application/json
  Authorization: Bearer <TOKEN>
  X-App-Locale: ar
  Idempotency-Key: <UUID>
  ```
- **صيغة الاستجابة الموحدة:**
  ```json
  {
    "success": true,
    "message": "رسالة توضيحية",
    "data": {}
  }
  ```
- **العملة:** الدينار العراقي (`IQD`) — مع تقريب تلقائي لأقرب `250 IQD`.
- **أرقام الهواتف:** التنسيق العراقي E.164 (`+9647XXXXXXXX`).
- **الإحداثيات عالمية:** `lat` ‏-90..90 و`lng` ‏-180..180 في كل الواجهات؛
  تُرفض القيم غير الرقمية/NaN/infinity بـ`422 INVALID_COORDINATES`.
  منطقة الخدمة عالمية افتراضياً (`DARBI_SERVICE_AREA=global`)؛ إن قيّدها
  المشغّل بـ`bbox:min_lat,min_lng,max_lat,max_lng` تُرفض طلبات الخدمة
  (تكسي/طلبات/طرود وتقديراتها) خارجها بـ`422 OUTSIDE_SERVICE_AREA`.

---

## 2. الواجهات العامة والخرائط والبث المباشر (Public, Maps & SSE)

- `GET /api/v1/health` -> فحص صحة الخادم وقاعدة البيانات.
- `GET /api/v1/config/public` -> الإعدادات العامة، فئات المركبات، مناطق الذروة، حالات الرحلة، و`service_area` (`{mode: global|bbox, bbox}`).
  يشمل أيضاً عقد الهاتف/العملة/اللغة العالمي: `default_country_code`
  (الافتراضي `+964`)، `currency` (`IQD`)، `currency_symbol` (`د.ع`)،
  `locale` (`ar_IQ`) — من متغيرات `DARBI_DEFAULT_COUNTRY_CODE` /
  `DARBI_CURRENCY` / `DARBI_CURRENCY_SYMBOL` / `DARBI_LOCALE` عند ضبطها
  (تتقدم على إعدادات الإدارة)، وإلا من إعدادات الإدارة. أرقام الهاتف
  في كل نقاط OTP/الطلبات تُقبل بصيغة E.164 عالمية (`+` ثم 7–15 رقماً)
  أو بصيغة محلية تُكمَل برمز الدولة الافتراضي، وتُخزَّن بصيغة E.164.
- `GET /api/v1/maps/search?q=<query>&lat=<lat>&lng=<lng>` -> بحث أماكن **عالمي** مخبأ
  (Google Places إذا توفر `GOOGLE_MAPS_API_KEY`، وإلا Nominatim / Photon)؛
  `lat`/`lng` اختياريان معاً كانحياز للموقع لا قيداً، ولا قيد بلد إلا إن ضبط
  المشغّل `DARBI_MAP_COUNTRY_CODES`. لغة النتائج من `DARBI_MAP_LANGUAGE`.
- `GET /api/v1/maps/reverse?lat=<lat>&lng=<lng>` -> تحويل الإحداثيات إلى عنوان عربي/إنجليزي.
- `POST /api/v1/maps/route` `{pickup_lat, pickup_lng, dropoff_lat, dropoff_lng}` -> `{distance_km, duration_min, geometry, route_source}` (`google_routes`, `osrm`, أو `fallback_estimate`).
- `GET /api/v1/events/stream?ticket=<TICKET>` بعد `POST /api/v1/events/ticket` (يدعم `Last-Event-ID`):
  - صيغة الحدث: `id: <seq>\nevent: <event_name>\ndata: {"id": <seq>, "event": "<event_name>", "data": {...}, "timestamp": "..."}`
  - الأحداث: `connected`, `trip.created`, `trip.updated`, `trip.cancelled`, `trip.no_driver`, `captain.location`, `captain.status`, `chat.message`, `surge.updated`, `pricing.updated`, `wallet.updated`, `kyc.updated`, `payout.updated`, `complaint.created`, `complaint.updated`, `notification.created`.

---

## 3. دورة حياة الرحلة الموحدة (8-State Trip Lifecycle)

`pending` ➔ `accepted` ➔ `arriving` ➔ `arrived` ➔ `waiting` ➔ `in_progress` ➔ `completed` ➔ `payment_confirmed`  
(أو `cancelled` من الحالات `pending..waiting`، أو `no_driver_found` عند انتهاء مهلة البحث `trip_search_timeout_seconds`).

- **صلاحية التغيير:** الكابتن المعين فقط ينتقل بين حالات التنفيذ، وبقفل ذري (`BEGIN IMMEDIATE`) على القبول (`409 Conflict` عند التضارب). الزبون لا يملك تعديل الحالة سوى الإلغاء ضمن سياسة الإلغاء.
- **التسعير والعمولة:** الخادم يحسب `estimated_fare` عند الطلب و`final_fare` + `waiting_fee` + `commission_rate` (من فئة المركبة أو `system_settings.captain_commission_rate`) + `commission_amount` + `captain_net_amount` عند `completed`، ويجري التسوية المالية عند `payment_confirmed`.

---

## 4. واجهات الزبون (`role = customer`)

- `POST /customer/auth/request-otp` `{phone}` -> `{phone, expires_in_seconds, demo_otp?}` (`demo_otp` يظهر فقط عندما `sandbox_otp_enabled=1`).
- `POST /customer/auth/verify-otp` `{phone, otp, name?, fcm_token?}` -> `{token, user}`.
- `POST /auth/logout` -> إبطال التوكن الحالي.
- `GET /customer/profile`, `POST /customer/profile/update` `{name?, email?, locale?}`.
- `GET /customer/home` -> `{user, active_trip, active_order, recent_destinations, unread_notifications, services}`.
- `GET/POST /customer/addresses`, `DELETE /customer/addresses/{id}`.
- `POST /customer/taxi/estimate-fares` `{pickup_lat, pickup_lng, dropoff_lat, dropoff_lng, coupon_code?}`.
- `POST /customer/taxi/request-trip` `{vehicle_category_id, pickup_lat, pickup_lng, pickup_address, dropoff_lat, dropoff_lng, dropoff_address, payment_method, coupon_code?, idempotency_key?}`.
- `GET /customer/taxi/active-trip`, `GET /customer/taxi/history?page=1`.
- `POST /customer/taxi/trips/{id}/cancel` `{reason?}`.
- `POST /customer/taxi/trips/{id}/rate` `{rating, comment?, tip_amount?}`.
- `GET /customer/wallet`, `POST /customer/wallet/topup` `{amount, gateway, voucher_code?}`, `POST /customer/wallet/apply-coupon` `{code, fare, service?}`.
- `GET/POST /customer/complaints` `{trip_id?, subject, description}`.
- `GET /customer/shops`, `GET /customer/shops/{id}`, `POST /customer/orders/place`, `GET /customer/orders/active`, `GET /customer/orders/{id}/track`.
- `POST /customer/delivery/estimate`, `POST /customer/delivery/request`, `GET /customer/delivery/packages/{id}/track`.
- `GET/POST /trips/{id}/messages` `{message}` (محادثة خاصة بطرفي الرحلة والإدارة).
- `GET /notifications`, `POST /notifications/read` `{id?}`.

---

## 5. واجهات الكابتن (`role = captain`)

- `POST /captain/auth/request-otp` `{phone}`.
- `POST /captain/auth/verify-otp` `{phone, otp}` -> `{token, needs_registration, user, captain}` أو `404 CAPTAIN_NOT_REGISTERED`.
- `POST /captain/auth/register` `{name, phone, otp?, vehicle_category_id|category_code, brand|make, model, year, color, plate_number, plate_letter?, plate_governorate?, national_id_number?, license_number?, documents?}` -> `{token, user, captain}` (`201`).
- `GET/POST /captain/profile`, `POST /captain/documents` `{documents|doc_type,file_url}`.
- `GET /captain/dashboard` -> `{captain, kpis, active_trip, pending_trips, zones, commission_rate}`.
- `POST /captain/status` `{is_online, auto_accept?, lat?, lng?}` (يتطلب `verification_status=approved` وإحداثيات GPS).
- `POST /captain/destination-mode` `{enabled, lat?, lng?, label?}`.
- `POST /captain/location/update` `{lat, lng, heading?}`.
- `GET /captain/trips/pending`, `POST /captain/trips/{id}/accept`, `POST /captain/trips/{id}/reject`.
- `POST /captain/trips/{id}/update-status` `{status, lat?, lng?, cancellation_reason?, passenger_rating?, fallback_cash?}`.
- `GET /captain/trips/history`.
- `GET /captain/wallet` -> `{balance, currency, points, commission_rate, min_payout_iqd, weekly_breakdown, transactions, payouts}`.
- `POST /captain/payouts` `{gateway: 'zain_cash'|'qi_card'|'bank_transfer', account_number, amount}`.
- `GET/POST /captain/complaints`.

---

## 6. واجهات الإدارة (`role = admin` / `dispatcher`)

- `POST /admin/auth/login` `{email, password}` -> `{token, user}`.
- `POST /admin/auth/demo-login` `{}` -> `{token, user}` (مفعّل فقط عندما `sandbox_otp_enabled=1`، ويرجع `403` عند تعطيله في الإعدادات).
- `GET /admin/overview` -> إحصائيات المنظومة الحية + الكباتن المتصلين + الرحلات النشطة.
- `GET /admin/trips?status=&q=`, `POST /admin/trips/{id}/assign` `{captain_id}`, `POST /admin/trips/{id}/cancel` `{reason}`.
- `GET /admin/captains`, `POST /admin/captains/{id}/status` `{status: 'active'|'suspended'|'inactive'}`.
- `GET /admin/kyc`, `POST /admin/kyc/{captain_id}/decision` `{decision: 'approved'|'rejected', reason?}`.
- `GET /admin/customers`, `POST /admin/customers/{id}/wallet` `{amount, type: 'credit'|'debit', reason}`.
- `GET /admin/complaints`, `POST /admin/complaints/{id}/resolve` `{status?, resolution_notes}`.
- `GET/POST /admin/categories`, `PUT/DELETE /admin/categories/{id}`, `PUT /admin/pricing/categories/{id}`.
- `GET /admin/zones`, `PUT /admin/zones/{id}` `{surge_multiplier, is_active?}`, `POST /admin/zones/reset-surge`.
- `GET/PUT /admin/settings`.
- `GET/POST /admin/coupons`, `PUT/DELETE /admin/coupons/{id}`.
- `GET /admin/payouts`, `POST /admin/payouts/{id}/decision` `{decision: 'approved'|'rejected', admin_notes?}`.
- `GET /admin/reports/finance?from=&to=` -> `{summary, daily_breakdown, trips}`.
- `GET /admin/audit-logs`.


## 7. إضافات الإطلاق

- `POST /customer/orders/{id}/cancel` و`POST /customer/delivery/packages/{id}/cancel`: إلغاء مع استرداد محفظة عند الدفع المسبق.
- `GET /admin/orders`، `POST /admin/orders/{id}/status`، `GET /admin/packages`، `POST /admin/packages/{id}/status`: تشغيل الطلبات والطرود (إسناد كابتن للطرد عند `assigned`).
- طلبات المال (شحن/طلب/سحب) تقبل `idempotency_key`؛ إعادة الإرسال بنفس المفتاح تعيد نفس النتيجة دون خصم مكرر.
- أجرة المحفظة تُحجز عند طلب الرحلة وتُسوّى بالفرق عند تأكيد الدفع، وتُسترد عند الإلغاء أو عدم العثور على كابتن.
- في الإنتاج: sandbox/demo معطلة، OTP عبر webhook المزود فقط، والدفع الإلكتروني مرفوض حتى ربط بوابة حقيقية.
