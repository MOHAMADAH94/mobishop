# تحديث Mobishop على السيرفر

> راجع أيضاً [FEATURES-AND-UPDATES.md](FEATURES-AND-UPDATES.md) لقائمة الميزات الكاملة.

## هذا التحديث

ارفع `backend-full.zip` و `frontend-full.zip`. `stores.0022_store_telegram_enabled` قد يكون مطبّقاً مسبقاً. ترحيل تيليغرام `telegram.0001_initial` أصبح متوافقاً مع MariaDB لأن جدول المتاجر على الاستضافة MyISAM. بعد رفع الباكند أضف متغيرات تيليغرام إلى `.env` دون حذف باقي الملف، ثم نفّذ `migrate` ثم `telegram_set_webhook` ثم أعد تشغيل تطبيق Python. ثم `Ctrl+Shift+R`.

تكامل تيليغرام صار صفحة مستقلة داخل الإدارة، ومفعّلاً افتراضياً لكل متجر. يمكن إيقافه من لوحة الإدارة.

## التحقق السريع

1. افتح https://mobishop.online → `Ctrl+U` — اسم `index-*.js` يطابق `BUILD_INFO.txt`
2. افتح https://mobishop.online/marketplace — يجب أن تظهر الصفحة
3. API: https://api.mobishop.online/api/health/ → `{"status":"ok"}`

---

## 1) Backend — `api.mobishop.online`

المجلد: `~/api.mobishop.online`

1. ارفع `backend-full.zip`
2. **Extract** في نفس المجلد — `manage.py` مباشرة هنا (ليس داخل مجلد فرعي)
3. **لا تحذف** `.env`
4. Terminal:

```bash
source ~/virtualenv/api.mobishop.online/3.11/bin/activate
cd ~/api.mobishop.online
bash ~/update-after-upload.sh
```

أو يدوياً:

```bash
pip install -r requirements-hosting.txt -q
python manage.py migrate --noinput
python manage.py fix_roles
python manage.py generate_recommendations
python manage.py telegram_set_webhook
touch tmp/restart.txt

أضف إلى `.env` الحالي هذه الأسطر إن لم تكن موجودة، دون استبدال الملف:

```
TELEGRAM_BOT_TOKEN=رمز البوت من BotFather
TELEGRAM_BOT_USERNAME=MobiShopNotificationsbot
TELEGRAM_WEBHOOK_SECRET=سلسلة عشوائية طويلة
TELEGRAM_WEBHOOK_URL=https://api.mobishop.online/api/telegram/webhook/
```
```

5. cPanel → **Setup Python App** → **Restart**

### Super Admin بعد التحديث

- `/admin/` → **Stores** → فعّل **Catalog enabled** للمتاجر المطلوبة
- `/admin/` → **Catalog profiles** → **Featured** للمتاجر المميزة في السوق
- تأكد أن مجلد **media/** قابل للكتابة (صور المنتجات والمعرض)

---

## 2) Frontend — `public_html`

1. ارفع `frontend-full.zip` إلى `~/public_html`
2. **Extract** — `index.html` في جذر `public_html`
3. تأكد من `.htaccess` (يُضمَّن في ZIP)
4. المتصفح: `Ctrl+Shift+R`

### Routes جديدة يجب أن تعمل

- `/marketplace`
- `/marketplace/stores`
- `/marketplace/products`
- `/marketplace/offers`
- `/product/{slug}`
- `/shop/{store-slug}`
- `/cashbox` — صندوق العملات (رصيد نقدي لكل عملة)

---

## 3) أخطاء شائعة

| الخطأ | الحل |
|-------|------|
| رفع ZIP بدون استخراج | Extract ثم Restart |
| استخراج داخل مجلد فرعي | `index.html` يجب في جذر public_html |
| بدون `migrate` | صيانة/صندوق/Marketplace/منتجات غير نشطة → مشاكل |
| منتجات قديمة لا تظهر | بعد الرفع شغّل `migrate` (يطبّق `products.0009`) أو `activate_inactive_products` |
| بدون Restart Python | API قديم |
| استبدال `.env` | **لا تحذف ولا تستبدل** — الإعدادات الحالية تبقى |
| حذف `media/` | الصور تختفي — اترك المجلد كما هو |
| `catalog_enabled = false` | المعرض والسوق لا يظهر المتجر |
| منتجات غير منشورة | فعّل «نشر في المعرض» من المنتجات |
| كاش المتصفح | `Ctrl+Shift+R` |

---

## 4) خطأ 500

```bash
cd ~/api.mobishop.online
bash fix-api-500.sh
```

ثم **Setup Python App → Restart**.

---

## 5) نسخ قاعدة البيانات إلى Google Drive

تصدير Excel للمتاجر يبقى كما هو. نسخ القاعدة يتم من السيرفر فقط. راجع [BACKUP.md](BACKUP.md) لربط rclone وCron اليومي.

---

## 6) ملفات deploy/out

| الملف | الغرض |
|-------|--------|
| `backend-full.zip` | Backend كامل |
| `frontend-full.zip` | Frontend مبني |
| `BUILD_INFO.txt` | رقم الب build + bundle |
| `FEATURES-AND-UPDATES.md` | تقرير الميزات |
| `update-after-upload.sh` | سكربت ما بعد الرفع |
