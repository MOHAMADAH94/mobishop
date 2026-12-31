# نسخ احتياطي لقاعدة البيانات إلى Google Drive

هذا النسخ خاص بصاحب المنصة فقط. أصحاب المتاجر يستمرون بتنزيل Excel من الإعدادات.

النسخة تشمل قاعدة MariaDB كاملة، ومجلد الصور `media` افتراضياً. الملف يُشفَّر قبل الرفع.

## 1) متغيرات `.env` على السيرفر

أضفها إلى الملف الحالي دون استبدال باقي الإعدادات:

```
BACKUP_DIR=/home/mobihull/mobishop-backups
BACKUP_KEEP_DAYS=30
BACKUP_ENCRYPT_PASSWORD=ضع_هنا_كلمة_سر_طويلة_للتشفير
BACKUP_RCLONE_REMOTE=gdrive:Mobishop-Backups
BACKUP_INCLUDE_MEDIA=true
```

احفظ كلمة سر التشفير في مكان آمن. بدونها لا يمكن فتح النسخة عند الحاجة.

لا تضع مجلد النسخ داخل `public_html`.

## 2) تثبيت rclone وربطه بـ Drive

من Terminal في cPanel:

```bash
mkdir -p ~/bin ~/mobishop-backups
cd ~
curl -O https://downloads.rclone.org/rclone-current-linux-amd64.zip
unzip -o rclone-current-linux-amd64.zip
cp rclone-*-linux-amd64/rclone ~/bin/rclone
chmod +x ~/bin/rclone
~/bin/rclone version
```

ثم اربط الحساب:

```bash
~/bin/rclone config
```

اختر:

1. `n` لإنشاء remote جديد
2. الاسم: `gdrive`
3. النوع: Google Drive
4. اترك client_id و client_secret فارغين إلا إذا أنشأت تطبيقاً خاصاً
5. scope: `drive.file` يكفي لمجلد النسخ
6. أكمل التفويض من الرابط الذي يظهر، ثم الصق الرمز

أنشئ المجلد:

```bash
~/bin/rclone mkdir gdrive:Mobishop-Backups
~/bin/rclone lsd gdrive:
```

إذا احتاج rclone مساراً صريحاً:

```
BACKUP_RCLONE_BIN=/home/mobihull/bin/rclone
```

## 3) تجربة أولى

بعد رفع الباكند:

```bash
source ~/virtualenv/api.mobishop.online/3.11/bin/activate
cd ~/api.mobishop.online
python manage.py backup_database --skip-upload
python manage.py backup_database
```

الأمر الأول ينشئ ملفاً مشفراً محلياً فقط. الثاني يرفعه إلى Drive.

الملف يكون بالشكل:

```
~/mobishop-backups/mobishop-backup-YYYY-MM-DD_HHMMSS.tar.gz.enc
```

## 4) Cron يومي

من cPanel → Cron Jobs، مرة يومياً الساعة 3:00:

```bash
source /home/mobihull/virtualenv/api.mobishop.online/3.11/bin/activate && cd /home/mobihull/api.mobishop.online && python manage.py backup_database >> /home/mobihull/mobishop-backups/backup.log 2>&1
```

يُحتفظ بآخر 30 يوماً محلياً وعلى Drive.

## 5) فتح نسخة عند الحاجة

انسخ الملف من Drive ثم:

```bash
openssl enc -d -aes-256-cbc -pbkdf2 -in mobishop-backup-YYYY-MM-DD_HHMMSS.tar.gz.enc -out backup.tar.gz
tar -xzf backup.tar.gz
```

يظهر `database.sql` و `manifest.json` ومجلد `media` إن كان مضمّناً.

لا تسترجع القاعدة على الإنتاج إلا بعد نسخة جديدة وقبل التأكد من الملف.
