from django.core.management.base import BaseCommand, CommandError

from core.backup import BackupError, run_backup


class Command(BaseCommand):
    help = 'Create an encrypted database backup and upload it to the configured Google Drive remote.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--skip-upload',
            action='store_true',
            help='Create the encrypted local backup without uploading to Google Drive.',
        )

    def handle(self, *args, **options):
        try:
            result = run_backup(skip_upload=options['skip_upload'])
        except BackupError as exc:
            raise CommandError(str(exc)) from exc

        self.stdout.write(self.style.SUCCESS('تم إنشاء النسخة الاحتياطية المشفرة.'))
        self.stdout.write(f'file={result["file"]}')
        self.stdout.write(f'size={result["size"]}')
        if options['skip_upload']:
            self.stdout.write('upload=skipped')
        elif result['uploaded']:
            self.stdout.write(f'upload=ok remote={result["remote"]}')
        else:
            self.stdout.write('upload=skipped remote is not configured')
        self.stdout.write(f'removed_local={result["removed_local"]}')
