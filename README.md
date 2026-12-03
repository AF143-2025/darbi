# مشروع دَرْبي | DARBI Mobility & Super App Platform
## الشعار: «كل احتياجاتك بطريق واحد»

منظومة نقل ذكية متكاملة تستهدف السوق العراقي (بغداد، البصرة، أربيل)، مبنية على خادم مركزي موحد (`darbi_server`) وقاعدة بيانات SQLite (WAL) مع بث مباشر (Server-Sent Events) يربط **تطبيق الزبون** و**تطبيق الكابتن** و**لوحة الإدارة** عبر الأجهزة المتعددة.

---

## 1. هيكل المشروع

```text
D:\DARBI\
├── darbi_server\            # الخادم المركزي التشغيلي (Python 3 + SQLite WAL + REST + SSE)
│   ├── __main__.py          # نقطة التشغيل على المنفذ 8085 (أو أي منفذ اختباري)
│   ├── server.py            # خادم HTTP متعدد الخيوط يخدم web_preview و /api/v1/*
│   ├── db.py                # مخطط 27 جدولاً + قفل المعاملات BEGIN IMMEDIATE + بذور نظيفة
│   ├── router.py            # موجه نقاط النهاية الكامل (Customer / Captain / Admin / Maps)
│   ├── pricing.py           # محرك التسعير الديناميكي، الذروة، الانتظار، العمولة، والمحفظة الذرية
│   ├── dispatch.py          # مطابقة الكباتن المتصلين ومراقب انتهاء مهلة البحث
│   ├── maps.py              # بروكسي الخرائط المخبأ (OSRM + Nominatim/Photon أو Google Maps API)
│   ├── events.py            # موزع أحداث SSE اللحظي مع دعم Last-Event-ID
│   └── handlers\            # وحدات معالجة المصادقة، الزبون، الكابتن، الإدارة، والمشترك
├── web_preview\             # الواجهات الويب التفاعلية المتزامنة عبر الخادم المركزي
│   ├── index.html           # تطبيق الزبون (Web App)
│   ├── captain.html         # تطبيق الكابتن (Driver Web/PWA)
│   └── admin.html           # لوحة تحكم الإدارة والعمليات
├── darbi_customer_app\      # تطبيق الزبون (Flutter & Dart)
├── darbi_backend\           # مرجع Laravel المصحح للنشر السحابي المستقبلي
├── docs\                    # التوثيق الكامل للـ API وقاعدة البيانات والبنية الهندسية
├── tests\                   # اختبارات pytest للخادم والأمان والتزامن والتكامل
└── keep_tunnel_alive.ps1    # سكريبت إبقاء نفق Serveo HTTPS متصلاً على المنفذ 8085
```

---

## 2. تشغيل الخادم المركزي والاختبارات

### تشغيل الخادم المركزي (منفذ 8085 أو منفذ اختبار 8086):
```powershell
python -m darbi_server --port 8085
```

- **تطبيق الزبون:** `http://localhost:8085/index.html`
- **تطبيق الكابتن:** `http://localhost:8085/captain.html`
- **لوحة الإدارة:** `http://localhost:8085/admin.html` (`admin@darbi.iq` / `darbi2026` — مشفر في قاعدة البيانات)
- **فحص الصحة:** `http://localhost:8085/api/v1/health`

### تفعيل Google Maps Platform اختيارياً:
يعمل النظام افتراضياً بخرائط Leaflet + Nominatim/Photon + OSRM مجاناً. لتفعيل Google Places / Geocoding / Routes API v2، اضبط متغير البيئة قبل التشغيل:
```powershell
$env:GOOGLE_MAPS_API_KEY="YOUR_GOOGLE_MAPS_API_KEY"
python -m darbi_server --port 8085
```

### تشغيل الاختبارات:
```powershell
pytest -v tests
```
