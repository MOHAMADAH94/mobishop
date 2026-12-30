import time

from django.core.management.base import BaseCommand, CommandError

from telegram.bot import handle_update
from telegram.client import TelegramAPIError, bot_configured, get_updates


class Command(BaseCommand):
    help = 'Poll Telegram updates. Use only when a public webhook is unavailable, such as local development.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--watch',
            action='store_true',
            help='Keep polling until stopped. For local development only.',
        )

    def handle(self, *args, **options):
        if not bot_configured():
            raise CommandError('TELEGRAM_BOT_TOKEN and TELEGRAM_BOT_USERNAME are required.')
        offset = None
        while True:
            try:
                handled, offset = self._poll_once(offset)
            except CommandError:
                if not options['watch']:
                    raise
                self.stderr.write('تعذر جلب تحديثات تيليغرام. ستتم إعادة المحاولة.')
                time.sleep(3)
                continue
            if not options['watch']:
                self.stdout.write(f'handled={handled}')
                return
            if handled:
                self.stdout.write(f'handled={handled}')
            time.sleep(1)

    def _poll_once(self, offset):
        handled = 0
        try:
            updates = get_updates(offset=offset, timeout=0) or []
        except TelegramAPIError as exc:
            raise CommandError('تعذر جلب تحديثات تيليغرام.') from exc
        for update in updates:
            handle_update(update)
            handled += 1
            update_id = update.get('update_id')
            if update_id is not None:
                offset = update_id + 1
        return handled, offset
