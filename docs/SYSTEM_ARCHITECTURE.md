# البنية الهندسية لمنظومة DARBI (System Architecture)

```
                     +-----------------------------------------------+
                     |        DARBI Central Runtime Server           |
                     |   Python 3.15 ThreadingHTTPServer + SQLite    |
                     |   REST (/api/v1/*) + SSE (/events/stream)     |
                     |   Static Same-Origin (web_preview/) :8085     |
                     +-----------------------+-----------------------+
                                             |
          +----------------------------------+----------------------------------+
          |                                  |                                  |
          v                                  v                                  v
+-------------------+              +-------------------+              +-------------------+
|   CUSTOMER APP    |              |    CAPTAIN APP    |              |  ADMIN DASHBOARD  |
| web_preview/index |              | web_preview/capt  |              | web_preview/admin |
|  & Flutter App    |              |   (Web / PWA)     |              |    (Operations)   |
+-------------------+              +-------------------+              +-------------------+
```

## 1. الخادم المركزي الموحد (`D:\DARBI\darbi_server\`)
- **تشغيل بلا تبعيات خارجية:** يعتمد على مكتبة Python القياسية (`http.server.ThreadingHTTPServer`, `sqlite3` بوضع `WAL` و`BEGIN IMMEDIATE`)، مما يتيح تزامناً فورياً حقيقياً عبر الأجهزة المتعددة (هاتف الزبون + هاتف الكابتن + حاسوب الإدارة) سواء عبر الشبكة المحلية أو عبر نفق HTTPS (`keep_tunnel_alive.ps1`).
- **الاتصال الفوري (SSE):** نقطة `GET /api/v1/events/stream` تبث الأحداث لحظياً مع دعم `Last-Event-ID` لإعادة التشغيل عند انقطاع الشبكة، وتُغلق تماماً ثغرة الاعتماد على `BroadcastChannel` و`localStorage` أحادي الجهاز.
- **نموذج الأمان والصلاحيات:**
  - مصادقة OTP مع صلاحية زمنية ومحاولات محدودة وتقييد المعدل، وتشفير كلمة مرور الإدارة بـ PBKDF2-SHA256.
  - عزل كامل للأدوار (`customer`, `captain`, `admin`) على كل نقطة API.
  - قفل ذري في قاعدة البيانات (`BEGIN IMMEDIATE` + شرط `status='pending' AND captain_id IS NULL`) يمنع قبول رحلة من أكثر من كابتن (`409 Conflict`).
  - منع التلاعب بالأسعار والأرصدة: الخادم وحده يحسب الأجرة، مضاعف الذروة من جدول `zones`، رسوم الانتظار، والعمولة الديناميكية من `vehicle_categories` أو `system_settings`.

## 2. تكامل الخرائط والتوجيه (`/api/v1/maps/*`)
- يعمل مجاناً فورياً عبر خرائط Leaflet مع طبقات Google/OSM وبروكسي مخبأ لـ **Nominatim / Photon** (بحث وعنوان عكسي) و**OSRM** (مسار الطرق الفعلي والمسافة والزمن) مع احتساب تقديري تلقائي (`fallback_estimate`) عند انقطاع المزود الخارجي.
- عند توفير متغير البيئة `GOOGLE_MAPS_API_KEY`، يتحول البروكسي تلقائياً إلى **Google Places / Geocoding / Routes API v2** دون أي تعديل على الواجهات.

## 3. المرجع الهيكلي (`D:\DARBI\darbi_backend\`)
يحتفظ مجلد `darbi_backend` بهياكل Laravel (Migration، Models، Controllers، Services، Seeder، Middleware، Routes) المحدّثة والمصحّحة كمرجع جاهز للنشر المستقبلي على خادم PHP/Laravel + PostgreSQL.
