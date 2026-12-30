"""Official Telegram Bot API client. The bot token never leaves the server."""

import json
import logging
import urllib.error
import urllib.request

from django.conf import settings

logger = logging.getLogger(__name__)

API_TIMEOUT = 5


class TelegramAPIError(Exception):
    def __init__(self, message, *, status_code=None, permanent=False, retry_after=None):
        super().__init__(message)
        self.status_code = status_code
        self.permanent = permanent
        self.retry_after = retry_after


def bot_configured():
    return bool(getattr(settings, 'TELEGRAM_BOT_TOKEN', '') and getattr(settings, 'TELEGRAM_BOT_USERNAME', ''))


def _token():
    token = getattr(settings, 'TELEGRAM_BOT_TOKEN', '') or ''
    if not token:
        raise TelegramAPIError('تيليغرام غير مهيأ على الخادم.', permanent=True)
    return token


def _request(method, payload=None, timeout=API_TIMEOUT):
    url = f'https://api.telegram.org/bot{_token()}/{method}'
    data = None if payload is None else json.dumps(payload).encode('utf-8')
    request = urllib.request.Request(
        url,
        data=data,
        headers={'Content-Type': 'application/json'},
        method='POST' if payload is not None else 'GET',
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = json.loads(response.read().decode('utf-8'))
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode('utf-8', errors='replace')
        try:
            body = json.loads(raw)
        except json.JSONDecodeError:
            body = {}
        description = str(body.get('description') or 'تعذر الاتصال بتيليغرام.')
        retry_after = None
        parameters = body.get('parameters') or {}
        if isinstance(parameters, dict):
            retry_after = parameters.get('retry_after')
        permanent = exc.code in (400, 401, 403, 404)
        if exc.code == 429:
            permanent = False
        logger.warning('Telegram API %s failed with status %s', method, exc.code)
        raise TelegramAPIError(
            description[:300],
            status_code=exc.code,
            permanent=permanent,
            retry_after=retry_after,
        ) from exc
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        logger.warning('Telegram API %s network error', method)
        raise TelegramAPIError('تعذر الوصول إلى تيليغرام.', permanent=False) from exc

    if not body.get('ok'):
        description = str(body.get('description') or 'رفض تيليغرام الطلب.')
        error_code = body.get('error_code')
        permanent = error_code in (400, 401, 403, 404)
        raise TelegramAPIError(description[:300], status_code=error_code, permanent=permanent)
    return body.get('result')


def send_message(chat_id, text):
    return _request('sendMessage', {
        'chat_id': str(chat_id),
        'text': text,
        'disable_web_page_preview': True,
    })


def set_webhook(url, secret):
    return _request('setWebhook', {
        'url': url,
        'secret_token': secret,
        'allowed_updates': ['message'],
        'drop_pending_updates': False,
    })


def get_webhook_info():
    return _request('getWebhookInfo')


def delete_webhook():
    return _request('deleteWebhook', {'drop_pending_updates': False})


def get_updates(offset=None, timeout=0):
    payload = {'timeout': timeout, 'allowed_updates': ['message']}
    if offset is not None:
        payload['offset'] = offset
    return _request('getUpdates', payload, timeout=max(API_TIMEOUT, timeout + 2))
