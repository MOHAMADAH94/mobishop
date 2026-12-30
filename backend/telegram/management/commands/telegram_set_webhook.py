from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from telegram.client import TelegramAPIError, bot_configured, set_webhook


class Command(BaseCommand):
    help = 'Register the Telegram webhook for the shared MobiShop bot.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--url',
            default='',
            help='Public HTTPS webhook URL. Defaults to TELEGRAM_WEBHOOK_URL.',
        )

    def handle(self, *args, **options):
        if not bot_configured():
            raise CommandError('TELEGRAM_BOT_TOKEN and TELEGRAM_BOT_USERNAME are required.')
        secret = getattr(settings, 'TELEGRAM_WEBHOOK_SECRET', '') or ''
        if not secret:
            raise CommandError('TELEGRAM_WEBHOOK_SECRET is required.')
        url = options['url'] or getattr(settings, 'TELEGRAM_WEBHOOK_URL', '')
        if not url.startswith('https://'):
            raise CommandError('Webhook URL must be HTTPS.')
        try:
            set_webhook(url, secret)
        except TelegramAPIError as exc:
            raise CommandError('تعذر تسجيل الويب هوك.') from exc
        self.stdout.write(self.style.SUCCESS('تم تسجيل ويب هوك تيليغرام.'))
