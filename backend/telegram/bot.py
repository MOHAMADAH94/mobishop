from django.utils import timezone

from telegram.client import TelegramAPIError, send_message
from telegram.linking import consume_link_token
from telegram.models import TelegramConnection

WELCOME = (
    'مرحباً بك في بوت موبي شوب.\n'
    'لربط حسابك: افتح موبي شوب، ثم الإعدادات، ثم تيليغرام، واضغط ربط تيليغرام.\n'
    'أرسل /help لعرض الأوامر.'
)

HELP = (
    'الأوامر المتاحة:\n'
    '/start — الترحيب وربط الحساب\n'
    '/help — شرح الأوامر\n'
    '/status — حالة الربط واسم المتجر بعد الربط فقط\n'
    '/settings — مكان تعديل تفضيلات الإشعارات\n'
    '/disconnect — طريقة قطع الربط بأمان\n'
    'بعد الربط يمكنك تفعيل إشعارات البيع والشراء والصيانة والمخزون والدفعات والمرتجعات والمصاريف والملخص اليومي.'
)

NOT_LINKED = 'حساب تيليغرام هذا غير مرتبط بأي متجر. اربط الحساب من إعدادات موبي شوب.'


def _active_connections(chat_id):
    return list(
        TelegramConnection.objects.select_related('store', 'user').filter(
            chat_id=str(chat_id),
            status=TelegramConnection.Status.ACTIVE,
            store__is_active=True,
        )
    )


def handle_update(update):
    message = (update or {}).get('message') or {}
    chat = message.get('chat') or {}
    chat_id = chat.get('id')
    if not chat_id:
        return
    text = (message.get('text') or '').strip()
    username = ((message.get('from') or {}).get('username') or '')[:64]
    if not text:
        return

    command, _, argument = text.partition(' ')
    command = command.split('@', 1)[0].lower()
    argument = argument.strip()

    if command == '/start':
        reply = _start(chat_id, username, argument)
    elif command == '/help':
        reply = HELP
    elif command == '/status':
        reply = _status(chat_id)
    elif command == '/settings':
        reply = _settings(chat_id)
    elif command == '/disconnect':
        reply = _disconnect_help(chat_id)
    else:
        reply = 'لم أفهم هذا الأمر. أرسل /help لعرض الأوامر المتاحة.'

    _touch(chat_id)
    try:
        send_message(chat_id, reply)
    except TelegramAPIError:
        return


def _start(chat_id, username, argument):
    if not argument:
        connections = _active_connections(chat_id)
        if connections:
            names = '، '.join(item.store.name for item in connections)
            return f'حسابك مرتبط حالياً بـ: {names}.\nأرسل /help لعرض الأوامر.'
        return WELCOME

    connection, error = consume_link_token(argument, chat_id, username)
    if error:
        return error
    return (
        f'تم ربط حساب تيليغرام بمتجر {connection.store.name}.\n'
        'الإشعارات متوقفة حتى تفعّلها من إعدادات موبي شوب.'
    )


def _status(chat_id):
    connections = _active_connections(chat_id)
    if not connections:
        return NOT_LINKED
    lines = ['حالة الربط:']
    for item in connections:
        lines.append(f'- {item.store.name}: مرتبط')
    return '\n'.join(lines)


def _settings(chat_id):
    if not _active_connections(chat_id):
        return NOT_LINKED
    return (
        'لتغيير أنواع الإشعارات افتح موبي شوب، ثم الإعدادات، ثم قسم تيليغرام.\n'
        'كل نوع إشعار يُفعَّل أو يُوقف بشكل مستقل.'
    )


def _disconnect_help(chat_id):
    if not _active_connections(chat_id):
        return NOT_LINKED
    return (
        'لقطع الربط بأمان: افتح موبي شوب، ثم الإعدادات، ثم تيليغرام، واضغط قطع الربط.\n'
        'بعد القطع تتوقف الإشعارات فوراً.'
    )


def _touch(chat_id):
    TelegramConnection.objects.filter(
        chat_id=str(chat_id),
        status=TelegramConnection.Status.ACTIVE,
    ).update(last_interaction_at=timezone.now())
