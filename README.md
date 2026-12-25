# موبي شوب (Mobishop)

نظام SaaS لإدارة محلات الموبايلات — React + Django + PostgreSQL/SQLite

## الميزات الرئيسية

### إدارة المتجر
- تسجيل مستخدمين وتسجيل دخول JWT
- متاجر متعددة مع عزل بيانات (Multi-tenant) عبر `X-Store-Id`
- أدوار وصلاحيات: مالك، مدير، كاشير، فني
- صلاحيات مستقلة للملصقات، صندوق العملات، القائمة السوداء، توافق القطع، معرض المتجر، وتطبيق المتجر
- إضافة موظف برابط تفعيل لمرة واحدة صالح 48 ساعة، يختار فيه الموظف كلمة مروره بنفسه
- بعد التفعيل يُغلق الحساب السابق في نفس المتصفح ويدخل الموظف بحسابه هو
- بعد تسجيل الدخول يُوجَّه الموظف إلى أول صفحة مسموحة لدوره، والمسارات غير المسموحة محجوبة
- المالك يستطيع تعطيل الموظف مؤقتاً أو حذفه من المتجر، دون حذف سجل المبيعات السابق
- إدارة الموظفين محصورة بالمالك، والموظف المعطّل أو المحذوف يرى رسالة بدل صفحة إنشاء متجر
- اشتراك تجريبي / نشط
- عملات متعددة وأسعار صرف
- واجهة عربية RTL مع وضع ليلي/نهاري
- لوحة إدارة المنصة على `/admin/`

### المخزون والبيع
- منتجات، تصنيفات، باركود، IMEI، صور
- نقطة بيع (POS) وفواتير PDF
- سجل مخزون، موردون، مشتريات
- عملاء وديون، صيانة، مصاريف
- صندوق العملات يجمع الرصيد الكامل، أو فترة من تاريخ إلى تاريخ لإغلاق أسبوعي
- نقطة البيع تبدأ بعرض الأسعار بعملة العرض المختارة، وتقبل تغيير عملة الدفع
- الآجل على العميل يظهر بعملة الفاتورة، والدين المحفوظ يبقى بالعملة الأساسية
- نقطة البيع تقبل السعر والخصم بعملة الدفع، ثم تحوّلهما إلى العملة الأساسية قبل الحفظ
- فواتير SYP/LBP/IQD تُحفظ بوحدات صحيحة
- إيصال صيانة قابل للطباعة حراري أو A4 برقم الإيصال وبيانات الجهاز وحالته
- صفحة الصيانة تعرض جهازين في الصف على الهاتف، مع إحصائيات وقائمة منسدلة للمراحل
- الصيانة والإصلاح قسم مستقل في الشريط الجانبي
- ربح الصيانة يُحتسب عند التسليم فقط: الإيراد = أجرة اليد + القطع، والربح = أجرة اليد

### مركز الأعمال الذكي
- **مركز القرارات** — تنبيهات مخزون (نافذ / منخفض)
- **تحليل الأرباح** — تقارير PDF/Excel بدعم العربية
- **المساعد الذكي** — أسئلة مقترحة وتحليلات سريعة

### معرض المتجر (Store Catalog)
- تفعيل لكل متجر من Super Admin (`catalog_enabled`)
- إعدادات المعرض للمالك: slug، شعار، بانر، تواصل، نشر المنتجات
- صفحات عامة: `/shop/{slug}` — تصنيفات، منتجات، عروض
- تصنيفات المعرض: إظهار/إخفاء، مميز، slug (عربي/إنجليزي)

### السوق العام (Marketplace)
- `/marketplace` — الرئيسية (متاجر مميزة، منتجات، عروض)
- `/marketplace/stores` — دليل المتاجر
- `/marketplace/products` — كل المنتجات + فلاتر
- `/marketplace/offers` — العروض
- `/product/{catalog_slug}` — تفاصيل منتج + تواصل (واتساب/Telegram/اتصال)
- متاجر مميزة (`featured`) من Django Admin
- إحصائيات مشاهدات للمالك في إعدادات المعرض

---

## التشغيل المحلي

**يجب تشغيل Backend و Frontend معاً.**

### Backend (منفذ 8000)

```powershell
cd backend
python manage.py migrate
python manage.py runserver 8000
```

### Frontend (منفذ 5173)

```powershell
cd frontend
npm install
npm run dev
```

افتح: http://localhost:5173

**صفحات عامة للتجربة:**
- http://localhost:5173/marketplace
- http://localhost:5173/shop/{store-slug}

> `frontend/.env` يستخدم `VITE_API_URL=/api` (Vite proxy → Django). بعد تغيير `.env` أعد تشغيل `npm run dev`.

---

## هيكل المشروع

```
mobishop/
├── backend/
│   ├── catalog/        # معرض المتجر
│   ├── marketplace/    # السوق العام + إحصائيات
│   ├── intelligence/   # مركز القرارات + تحليل الأرباح
│   ├── assistant/      # المساعد الذكي
│   ├── stores/         # متاجر، أدوار، عملات
│   ├── products/       # منتجات، تصنيفات، مخزون
│   └── sales/          # فواتير، POS
├── frontend/           # React + Vite + Tailwind
└── deploy/             # ZIP للنشر + UPDATE-SERVER.md
```

---

## API — أمثلة

| المسار | الوصف |
|--------|--------|
| `POST /api/auth/login/` | تسجيل الدخول |
| `GET/POST /api/auth/activate/{token}/` | تفعيل حساب الموظف وتعيين كلمة المرور |
| `POST /api/stores/invite/` | إضافة موظف وإصدار رابط التفعيل (مالك) |
| `POST /api/stores/members/{id}/activation-link/` | إعادة إصدار رابط التفعيل (مالك) |
| `GET /api/stores/` | متاجري |
| `GET /api/repairs/{id}/pdf/?paper=receipt\|a4` | إيصال الصيانة |
| `GET /api/stores/catalog/` | إعدادات المعرض (مالك) |
| `GET /api/stores/marketplace-analytics/` | إحصائيات السوق (مالك) |
| `GET /api/public/marketplace/` | الرئيسية — السوق العام |
| `GET /api/public/shop/{slug}/` | معرض متجر — تصنيفات |
| `GET /api/public/marketplace/products/{slug}/` | تفاصيل منتج |

**مهم:** أرسل هيدر `Authorization` و `X-Store-Id` للطلبات المحمية.

---

## الاختبارات

اختبارات Backend تعمل على قاعدة اختبار منفصلة ولا تمس بيانات المتجر المحلية.

```powershell
cd backend
.\venv\Scripts\python.exe manage.py test
cd ..\frontend
npm test
npm run build
```

---

## Super Admin (Django Admin)

| الإعداد | الغرض |
|---------|--------|
| `Store.catalog_enabled` | تفعيل معرض/Sوق للمتجر |
| `StoreCatalogProfile.featured` | متجر مميز في السوق |
| `StoreCatalogProfile.is_public` | نشر المعرض (يضبطه المالك أيضاً) |

---

## النشر

راجع [deploy/UPDATE-SERVER.md](deploy/UPDATE-SERVER.md) و [deploy/FEATURES-AND-UPDATES.md](deploy/FEATURES-AND-UPDATES.md).

```powershell
.\deploy\prepare-deploy.ps1
```

الملفات الجاهزة في `deploy/out/`:
- `backend-full.zip`
- `frontend-full.zip`
- `BUILD_INFO.txt`
- `FEATURES-AND-UPDATES.md`
- `UPDATE-SERVER.md`

---

## الترخيص

خاص — للاستخدام حسب اتفاقك.
