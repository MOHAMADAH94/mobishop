import json
import os
import shutil
import sqlite3
import subprocess
import tarfile
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

from django.db import connection

from django.conf import settings
from django.utils import timezone


BACKUP_PREFIX = 'mobishop-backup-'
BACKUP_SUFFIX = '.tar.gz.enc'


class BackupError(Exception):
    pass


def backup_dir():
    configured = (getattr(settings, 'BACKUP_DIR', '') or '').strip()
    path = Path(configured) if configured else Path.home() / 'mobishop-backups'
    path.mkdir(parents=True, exist_ok=True)
    return path


def keep_days():
    return max(int(getattr(settings, 'BACKUP_KEEP_DAYS', 30) or 30), 1)


def encrypt_password():
    return (getattr(settings, 'BACKUP_ENCRYPT_PASSWORD', '') or '').strip()


def rclone_remote():
    return (getattr(settings, 'BACKUP_RCLONE_REMOTE', '') or '').strip()


def include_media():
    return bool(getattr(settings, 'BACKUP_INCLUDE_MEDIA', True))


def _which(names):
    for name in names:
        if not name:
            continue
        path = Path(name)
        if path.is_file():
            return str(path)
        found = shutil.which(name)
        if found:
            return found
    return ''


def find_dump_bin():
    return _which(('mariadb-dump', 'mysqldump'))


def find_openssl():
    return _which((
        'openssl',
        r'C:\Program Files\Git\usr\bin\openssl.exe',
        r'C:\Program Files\Git\mingw64\bin\openssl.exe',
        '/usr/bin/openssl',
        '/bin/openssl',
    ))


def find_rclone():
    configured = (getattr(settings, 'BACKUP_RCLONE_BIN', '') or '').strip()
    names = []
    if configured:
        names.append(configured)
    names.extend(['rclone', str(Path.home() / 'bin' / 'rclone')])
    return _which(names)


def _run(command, env=None, cwd=None):
    result = subprocess.run(
        command,
        cwd=cwd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or '').strip()
        raise BackupError(detail or f'فشل الأمر: {command[0]}')
    return result


def _mysql_defaults_file(directory):
    db = settings.DATABASES['default']
    password = str(db.get('PASSWORD') or '')
    escaped = password.replace('\\', '\\\\').replace('"', '\\"')
    content = (
        '[client]\n'
        f'user={db.get("USER") or ""}\n'
        f'password="{escaped}"\n'
        f'host={db.get("HOST") or "127.0.0.1"}\n'
        f'port={db.get("PORT") or "3306"}\n'
    )
    path = Path(directory) / 'mysql.cnf'
    path.write_text(content, encoding='utf-8')
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return path


def dump_database(destination):
    engine = settings.DATABASES['default']['ENGINE']
    destination = Path(destination)
    if 'sqlite' in engine:
        connection.ensure_connection()
        source = connection.connection
        if source is None:
            raise BackupError('تعذر فتح قاعدة SQLite للنسخ.')
        dest = sqlite3.connect(str(destination))
        try:
            source.backup(dest)
        finally:
            dest.close()
        if not destination.exists() or destination.stat().st_size == 0:
            raise BackupError('ملف نسخة قاعدة البيانات فارغ.')
        return destination

    if 'mysql' not in engine:
        raise BackupError('محرك قاعدة البيانات الحالي غير مدعوم للنسخ الاحتياطي.')

    dump_bin = find_dump_bin()
    if not dump_bin:
        raise BackupError('لم يتم العثور على mysqldump أو mariadb-dump على السيرفر.')

    db_name = settings.DATABASES['default']['NAME']
    defaults = _mysql_defaults_file(destination.parent)
    command = [
        dump_bin,
        f'--defaults-extra-file={defaults}',
        '--lock-tables',
        '--quick',
        '--hex-blob',
        '--default-character-set=utf8mb4',
        '--routines',
        '--triggers',
        '--result-file=' + str(destination),
        db_name,
    ]
    try:
        try:
            _run(command)
        except BackupError:
            destination.unlink(missing_ok=True)
            _run([flag for flag in command if flag not in ('--routines', '--triggers')])
    finally:
        defaults.unlink(missing_ok=True)
    if not destination.exists() or destination.stat().st_size == 0:
        raise BackupError('ملف نسخة قاعدة البيانات فارغ.')
    return destination


def _write_manifest(path, stamp, db_engine, included_media):
    payload = {
        'created_at': stamp,
        'timezone': str(timezone.get_current_timezone()),
        'db_engine': db_engine,
        'include_media': included_media,
        'app': 'mobishop',
    }
    Path(path).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')


def build_archive(work_dir, stamp):
    work_dir = Path(work_dir)
    db_engine = settings.DATABASES['default']['ENGINE']
    dump_name = 'database.sqlite3' if 'sqlite' in db_engine else 'database.sql'
    dump_database(work_dir / dump_name)

    media_included = False
    media_root = Path(settings.MEDIA_ROOT)
    if include_media() and media_root.exists():
        media_archive = work_dir / 'media.tar.gz'
        with tarfile.open(media_archive, 'w:gz') as tar:
            tar.add(media_root, arcname='media')
        media_included = True

    _write_manifest(work_dir / 'manifest.json', stamp, db_engine, media_included)

    archive_path = work_dir / f'{BACKUP_PREFIX}{stamp}.tar.gz'
    with tarfile.open(archive_path, 'w:gz') as tar:
        for item in sorted(work_dir.iterdir()):
            if item.name == archive_path.name:
                continue
            tar.add(item, arcname=item.name)
    return archive_path


def encrypt_archive(archive_path, password):
    openssl = find_openssl()
    if not openssl:
        raise BackupError('لم يتم العثور على openssl لتشفير النسخة الاحتياطية.')
    encrypted = Path(str(archive_path) + '.enc')
    env = os.environ.copy()
    env['BACKUP_ENCRYPT_PASSWORD'] = password
    _run(
        [
            openssl, 'enc', '-aes-256-cbc', '-pbkdf2', '-salt',
            '-in', str(archive_path),
            '-out', str(encrypted),
            '-pass', 'env:BACKUP_ENCRYPT_PASSWORD',
        ],
        env=env,
    )
    archive_path.unlink(missing_ok=True)
    return encrypted


def upload_with_rclone(local_file, remote):
    rclone = find_rclone()
    if not rclone:
        raise BackupError('لم يتم العثور على rclone. ثبّته ثم اربطه بـ Google Drive.')
    remote = remote.rstrip('/')
    _run([rclone, 'copy', str(local_file), remote])
    _run([
        rclone, 'delete', remote,
        '--min-age', f'{keep_days()}d',
        '--include', f'{BACKUP_PREFIX}*{BACKUP_SUFFIX}',
    ])


def cleanup_local(directory):
    cutoff = timezone.now() - timedelta(days=keep_days())
    removed = 0
    for path in Path(directory).glob(f'{BACKUP_PREFIX}*{BACKUP_SUFFIX}'):
        modified = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.get_current_timezone())
        if modified < cutoff:
            path.unlink(missing_ok=True)
            removed += 1
    return removed


def _lock_path(directory):
    return Path(directory) / 'backup.lock'


def run_backup(skip_upload=False):
    password = encrypt_password()
    if not password:
        raise BackupError('BACKUP_ENCRYPT_PASSWORD مطلوب لتشفير النسخة الاحتياطية.')

    directory = backup_dir()
    lock = _lock_path(directory)
    if lock.exists():
        age = timezone.now().timestamp() - lock.stat().st_mtime
        if age < 6 * 3600:
            raise BackupError('هناك نسخة احتياطية قيد التشغيل حالياً.')
        lock.unlink(missing_ok=True)

    lock.write_text(str(os.getpid()), encoding='utf-8')
    stamp = timezone.localtime().strftime('%Y-%m-%d_%H%M%S')
    work_dir = Path(tempfile.mkdtemp(prefix='mobishop-backup-', dir=directory))
    try:
        archive = build_archive(work_dir, stamp)
        encrypted = encrypt_archive(archive, password)
        final_path = directory / encrypted.name
        shutil.move(str(encrypted), final_path)

        uploaded = False
        remote = rclone_remote()
        if skip_upload:
            uploaded = False
        elif remote:
            upload_with_rclone(final_path, remote)
            uploaded = True

        removed = cleanup_local(directory)
        return {
            'file': str(final_path),
            'uploaded': uploaded,
            'remote': remote,
            'removed_local': removed,
            'size': final_path.stat().st_size,
        }
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
        lock.unlink(missing_ok=True)
