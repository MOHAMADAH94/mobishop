# تيليغرام — بوت موبي شوب المركزي

بوت واحد لكل المتاجر. رمز البوت يبقى على الخادم فقط.

## متغيرات البيئة

أضفها إلى `.env` على الخادم دون استبدال باقي الملف:

```
TELEGRAM_BOT_TOKEN=
TELEGRAM_BOT_USERNAME=
TELEGRAM_WEBHOOK_SECRET=
TELEGRAM_WEBHOOK_URL=https://api.mobishop.online/api/telegram/webhook/
```

`TELEGRAM_WEBHOOK_SECRET` سلسلة عشوائية طويلة. تيليغرام يرسلها في الترويسة `X-Telegram-Bot-Api-Secret-Token`.

## BotFather

1. أنشئ بوتاً واحداً عبر BotFather.
2. انسخ الرمز إلى `TELEGRAM_BOT_TOKEN`.
3. ضع اسم المستخدم بدون `@` في `TELEGRAM_BOT_USERNAME`.
4. الأوامر اختيارية: start, help, status, settings, disconnect.

## بعد رفع الباكند

```bash
source ~/virtualenv/api.mobishop.online/3.11/bin/activate
cd ~/api.mobishop.online
python manage.py migrate --noinput
python manage.py telegram_set_webhook
touch tmp/restart.txt
```

ثم أعد تشغيل تطبيق Python من cPanel.

## المهام اليومية

الاستضافة الحالية لا تشغّل Celery. الملخص اليومي وتذكير الاشتراك وإعادة المحاولة تعمل عبر أمر يمكن جدولته من Cron في cPanel مرة يومياً:

```bash
source ~/virtualenv/api.mobishop.online/3.11/bin/activate
cd ~/api.mobishop.online
python manage.py telegram_cron
```

إشعارات البيع والشراء والصيانة والمخزون والدفعات والمرتجعات والإلغاء والمصاريف تُرسل بعد نجاح حفظ العملية، ولا توقف الفاتورة إذا تعذر تيليغرام.

على السيرفر لا تشغّل `telegram_poll`. هذا الأمر للاختبار المحلي فقط.
