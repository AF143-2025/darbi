# DARBI | دَرْبي

منصة نقل عالمية (تكسي + توصيل طرود + طعام/سوق) — الخريطة ومنطقة الخدمة عالميتان افتراضياً بزبون وكابتن وإدارة،
مصممة لتجربة قريبة من Baly/Careem: طلب رحلة، تسعير خادمي، توزيع على
الكباتن القريبين، تتبع فوري، محفظة، تقييم، شكاوى، ولوحة عمليات.

## المسار الرسمي للإطلاق

| المكوّن | الحالة |
|---|---|
| `darbi_server/` | **الخادم الرسمي الحالي**: Python (مكتبة قياسية فقط) + SQLite WAL + REST/SSE |
| `web_preview/` | واجهات ويب الزبون (`index.html`) والكابتن (`captain.html`) والإدارة (`admin.html`) |
| `darbi_customer_app/` | تطبيق Flutter للزبون |
| `darbi_backend/` | مرجع Laravel/PHP مستقبلي فقط — **ليس** جزءاً من تشغيل الإطلاق الحالي |
| `docs/` | توثيق API والبنية وقائمة الإطلاق |
| `tests/` | اختبارات API وتزامن وواجهات وتصليب إطلاق |

لا يوجد تطبيق Flutter للكابتن بعد؛ الكابتن يعمل من واجهة الويب/PWA.

## التشغيل المحلي (تطوير)

```bash
python3 -m darbi_server --host 127.0.0.1 --port 8085
# الزبون:  http://127.0.0.1:8085/
# الكابتن: http://127.0.0.1:8085/captain.html
# الإدارة: http://127.0.0.1:8085/admin.html
```

وضع التطوير يفعّل sandbox OTP (يظهر `demo_otp` في الاستجابة) وبيانات
تجريبية، حتى تعمل التجربة كاملة دون مزود SMS.

## الاختبارات

```bash
python3 -m venv /tmp/darbi-venv && /tmp/darbi-venv/bin/pip install pytest
/tmp/darbi-venv/bin/pytest tests/test_web_frontend_static.py \
  tests/test_api_contracts.py tests/test_concurrency_and_maps.py \
  tests/test_launch_hardening.py tests/test_global_map.py \
  tests/test_global_config.py -q
```

الاختبارات تبدأ خادماً معزولاً وقاعدة مؤقتة تلقائياً إن لم يكن خادم يعمل،
وتعطّل مزودي الخرائط الخارجيين لنتائج حتمية. اختبارات E2E في
`tests/test_darbi_e2e.py` تحتاج Chrome.

تطبيق Flutter (إن توفر SDK):

```bash
cd darbi_customer_app && flutter pub get && flutter analyze && flutter test
```

بناء APK للإصدار (يحتاج keystore يملكه المشغّل — لا يُحفظ في المستودع):
أنشئ `darbi_customer_app/android/key.properties` محلياً يشير إلى
keystore الإصدار وكلمات مروره، ثم:

```bash
cd darbi_customer_app && flutter build apk --release
# أو حزمة المتجر: flutter build appbundle --release
```

بدون `key.properties` لا يُوقَّع البناء بمفتاح إصدار صالح للمتجر؛
راجع [docs/LAUNCH_CHECKLIST.md](docs/LAUNCH_CHECKLIST.md).

## الخريطة العالمية ومنطقة الخدمة

- الإحداثيات تُتحقق عالمياً: `lat` بين ‎-90..90 و`lng` بين ‎-180..180
  (تُرفض القيم غير الرقمية وNaN/infinity)، دون أي قيد بلد افتراضياً.
- `DARBI_SERVICE_AREA=global` (الافتراضي): طلبات التكسي/الطعام/الطرود
  مقبولة في أي مكان بالعالم. لتقييد الإطلاق بمنطقة واحدة:
  `DARBI_SERVICE_AREA=bbox:min_lat,min_lng,max_lat,max_lng`
  (مثال العراق: `bbox:29.0,38.8,37.5,48.6`)؛ عندها تُرفض الطلبات خارج
  الصندوق بـ`422 OUTSIDE_SERVICE_AREA`. قيمة خاطئة تمنع إقلاع الخادم.
- بحث الأماكن والترميز العكسي والمسارات عالمية (Google Places/Routes عند
  توفر `GOOGLE_MAPS_API_KEY`، وإلا Nominatim/Photon/OSRM) مع انحياز اختياري
  لموقع المتصل فقط. `DARBI_MAP_COUNTRY_CODES` (فارغ افتراضياً = عالمي)
  يقيّد البحث بدول محددة إن أراد المشغّل، و`DARBI_MAP_LANGUAGE` لغة النتائج.
- `GET /api/v1/config/public` يعرض `service_area` الحالي للواجهات.

## الهاتف والعملة واللغة عالمياً

- أرقام الهاتف تُقبل من أي دولة بصيغة E.164 (`+971501234567`،
  `+14155552671`، `+442071234567`؛ ‏7–15 رقماً بعد `+`) وتُخزَّن بهذه
  الصيغة. الصيغة المحلية تُكمَل برمز الدولة الافتراضي:
  `DARBI_DEFAULT_COUNTRY_CODE` (الافتراضي `+964`؛ مثال الإمارات `+971`
  فيحوّل `0501234567` إلى `+971501234567`). تحت الافتراضي العراقي تبقى
  الصيغ العراقية كما هي (`07701234567` و`7701234567`).
- العملة والرمز واللغة من البيئة: `DARBI_CURRENCY` (الافتراضي `IQD`)،
  `DARBI_CURRENCY_SYMBOL` (الافتراضي `د.ع`)، `DARBI_LOCALE` (الافتراضي
  `ar_IQ`). عند ضبطها تتقدم على إعدادات الإدارة المطابقة؛ وبدونها تُستخدم
  إعدادات الإدارة (المزروعة من هذه الافتراضيات). القيم الخاطئة تمنع
  إقلاع الخادم.
- `GET /api/v1/config/public` يعرض العقد للواجهات (ويب/Flutter):
  `default_country_code`، `currency`، `currency_symbol`، `locale`
  (إضافة إلى `support_phone` و`service_area` كما قبل). واجهات الويب
  تنسّق المبالغ بـ`Intl.NumberFormat` والرمز/الكود المهيأ، وتتحقق من
  الهاتف بنفس قواعد الخادم (`web_preview/darbi-config.js`).
- الصفوف المالية الجديدة (محافظ/معاملات/طلبات/طرود/رحلات) تُكتب
  بالعملة المهيأة؛ الأرصدة والصفوف القديمة تحتفظ بعملتها ولا تُحوَّل
  تلقائياً. تغيير العملة لا يعيد تسعير الفئات/الإعدادات — عدّل الأسعار
  لسوق الإطلاق قبل التفعيل.

## الإنتاج

انسخ `.env.example` إلى إعدادات منصتك. في `DARBI_ENV=production`:

- يُفرض إيقاف sandbox وdemo-login والبيانات التجريبية.
- `DARBI_ADMIN_PASSWORD` (12+ حرفاً) و`DARBI_OTP_PEPPER` (16+ حرفاً) إلزاميان،
  وإلا يرفض الخادم الإقلاع. كلمة مرور الإدارة الافتراضية للتطوير لا تعمل.
- OTP لا يُرسل إلا عبر `DARBI_OTP_WEBHOOK_URL` (مرحّل SMS/WhatsApp تملكه)؛
  بدونه يرجع الخادم `503 OTP_PROVIDER_NOT_CONFIGURED` بدل ادعاء الإرسال.
- الدفع الإلكتروني (Zain Cash/Qi Card) وشحن المحفظة مرفوضان حتى يُربط
  `DARBI_PAYMENT_WEBHOOK_URL` ببوابة حقيقية مع تحقق callback. النقد والمحفظة يعملان.
- ضع قاعدة البيانات على قرص دائم (`DARBI_DB_PATH`) ونسخاً احتياطياً خارجياً مجدولاً:
  `python3 scripts/backup_db.py --db "$DARBI_DB_PATH" --out-dir /app/backups`
- ضع الخادم خلف HTTPS (Caddy/Nginx)؛ فعّل `DARBI_TRUST_PROXY=1` فقط خلف بروكسي تتحكم به،
  وقيّد `DARBI_CORS_ORIGINS` عند الحاجة.

Docker:

```bash
DARBI_ADMIN_PASSWORD=... DARBI_OTP_PEPPER=... DARBI_OTP_WEBHOOK_URL=... \
  docker compose -f infrastructure/docker/docker-compose.yml up -d --build
```

راجع [docs/LAUNCH_CHECKLIST.md](docs/LAUNCH_CHECKLIST.md) قبل أي إطلاق تجاري،
و[docs/API_DOCUMENTATION.md](docs/API_DOCUMENTATION.md) لعقد الـAPI.
