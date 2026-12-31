import os
import shutil
from pathlib import Path
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from core.backup import BACKUP_PREFIX, BACKUP_SUFFIX, BackupError, cleanup_local, find_openssl, run_backup


class BackupDatabaseTests(TestCase):
    def setUp(self):
        from tempfile import mkdtemp
        self.backup_dir = Path(mkdtemp(prefix='mobishop-backup-test-'))
        self.password = 'backup-test-password'

    def tearDown(self):
        shutil.rmtree(self.backup_dir, ignore_errors=True)

    def test_requires_encrypt_password(self):
        with override_settings(BACKUP_DIR=str(self.backup_dir), BACKUP_ENCRYPT_PASSWORD=''):
            with self.assertRaises(BackupError):
                run_backup(skip_upload=True)
            with self.assertRaises(CommandError):
                call_command('backup_database', skip_upload=True)

    def test_creates_encrypted_sqlite_backup(self):
        if not find_openssl():
            self.skipTest('openssl is required for encrypted backups')
        with override_settings(
            BACKUP_DIR=str(self.backup_dir),
            BACKUP_ENCRYPT_PASSWORD=self.password,
            BACKUP_INCLUDE_MEDIA=False,
            BACKUP_RCLONE_REMOTE='',
        ):
            result = run_backup(skip_upload=True)
        backup_file = Path(result['file'])
        self.assertTrue(backup_file.exists())
        self.assertTrue(backup_file.name.startswith(BACKUP_PREFIX))
        self.assertTrue(backup_file.name.endswith(BACKUP_SUFFIX))
        self.assertGreater(backup_file.stat().st_size, 0)
        self.assertFalse(result['uploaded'])
        leftovers = list(self.backup_dir.glob('database.*')) + list(self.backup_dir.glob('*.tar.gz'))
        self.assertEqual(leftovers, [])

    def test_upload_uses_rclone_when_remote_configured(self):
        if not find_openssl():
            self.skipTest('openssl is required for encrypted backups')
        with override_settings(
            BACKUP_DIR=str(self.backup_dir),
            BACKUP_ENCRYPT_PASSWORD=self.password,
            BACKUP_INCLUDE_MEDIA=False,
            BACKUP_RCLONE_REMOTE='gdrive:Mobishop-Backups',
        ):
            with patch('core.backup.upload_with_rclone') as mocked:
                result = run_backup(skip_upload=False)
        mocked.assert_called_once()
        self.assertTrue(result['uploaded'])

    def test_cleanup_removes_old_local_backups(self):
        old = self.backup_dir / f'{BACKUP_PREFIX}old{BACKUP_SUFFIX}'
        recent = self.backup_dir / f'{BACKUP_PREFIX}recent{BACKUP_SUFFIX}'
        old.write_bytes(b'old')
        recent.write_bytes(b'recent')
        old_mtime = old.stat().st_mtime - (40 * 24 * 3600)
        os.utime(old, (old_mtime, old_mtime))
        with override_settings(BACKUP_KEEP_DAYS=30):
            removed = cleanup_local(self.backup_dir)
        self.assertEqual(removed, 1)
        self.assertFalse(old.exists())
        self.assertTrue(recent.exists())
