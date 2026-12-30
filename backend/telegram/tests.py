from datetime import timedelta
from unittest.mock import patch

from django.test import override_settings
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from stores.models import Role, Store, StoreMembership
from telegram.linking import consume_link_token, hash_token, issue_link_token
from telegram.models import (
    TelegramConnection,
    TelegramLinkToken,
    TelegramNotificationLog,
    TelegramNotificationPreference,
)
from telegram.notifications import deliver_store_event, notify_sale
from users.models import User


@override_settings(
    TELEGRAM_BOT_TOKEN='test-bot-token',
    TELEGRAM_BOT_USERNAME='MobiShopTestBot',
    TELEGRAM_WEBHOOK_SECRET='webhook-secret',
)
class TelegramIntegrationTests(APITestCase):
    def setUp(self):
        self.owner_role, _ = Role.objects.get_or_create(code=Role.Code.OWNER, defaults={'name': 'مالك'})
        self.cashier_role, _ = Role.objects.get_or_create(code=Role.Code.CASHIER, defaults={'name': 'كاشير'})
        self.owner = User.objects.create_user(username='tg_owner', password='OwnerPass123')
        self.other = User.objects.create_user(username='tg_other', password='OwnerPass123')
        self.cashier = User.objects.create_user(username='tg_cashier', password='CashierPass123')
        self.store = Store.objects.create(name='متجر تيليغرام', owner=self.owner, currency='USD')
        self.other_store = Store.objects.create(name='متجر آخر', owner=self.other, currency='USD')
        StoreMembership.objects.get_or_create(
            store=self.store, user=self.owner, defaults={'role': self.owner_role},
        )
        StoreMembership.objects.get_or_create(
            store=self.other_store, user=self.other, defaults={'role': self.owner_role},
        )
        StoreMembership.objects.create(store=self.store, user=self.cashier, role=self.cashier_role)
        self.client = APIClient()
        self.client.force_authenticate(user=self.owner)
        self.client.credentials(HTTP_X_STORE_ID=str(self.store.id))

    def _link(self, user, store, chat_id):
        raw, _expires = issue_link_token(user, store)
        connection, error = consume_link_token(raw, chat_id, 'shopuser')
        self.assertIsNone(error)
        return connection, raw

    def test_successful_link_and_status(self):
        res = self.client.post('/api/telegram/link/')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertIn('deep_link', res.data)
        self.assertNotIn('test-bot-token', str(res.data))
        raw = res.data['deep_link'].split('start=', 1)[1]
        self.assertFalse(TelegramLinkToken.objects.filter(token_hash=raw).exists())
        self.assertTrue(TelegramLinkToken.objects.filter(token_hash=hash_token(raw)).exists())

        with patch('telegram.bot.send_message', return_value={'message_id': 11}) as mocked:
            webhook = APIClient().post(
                '/api/telegram/webhook/',
                {'message': {'chat': {'id': 555}, 'from': {'username': 'shopuser'}, 'text': f'/start {raw}'}},
                format='json',
                HTTP_X_TELEGRAM_BOT_API_SECRET_TOKEN='webhook-secret',
            )
        self.assertEqual(webhook.status_code, status.HTTP_200_OK)
        mocked.assert_called()
        connection = TelegramConnection.objects.get(user=self.owner, store=self.store)
        self.assertEqual(connection.status, TelegramConnection.Status.ACTIVE)
        self.assertEqual(connection.chat_id, '555')

        status_res = self.client.get('/api/telegram/status/')
        self.assertEqual(status_res.data['state'], 'connected')
        self.assertEqual(status_res.data['store_name'], self.store.name)
        self.assertNotIn('chat_id', status_res.data)

    def test_invalid_expired_and_reused_tokens(self):
        connection, error = consume_link_token('missing-token', '1')
        self.assertIsNone(connection)
        self.assertIn('غير صالح', error)

        raw, _expires = issue_link_token(self.owner, self.store)
        TelegramLinkToken.objects.filter(token_hash=hash_token(raw)).update(
            expires_at=timezone.now() - timedelta(minutes=1),
        )
        connection, error = consume_link_token(raw, '2')
        self.assertIsNone(connection)
        self.assertIn('انتهت', error)

        raw, _expires = issue_link_token(self.owner, self.store)
        first, error = consume_link_token(raw, '3')
        self.assertIsNone(error)
        second, error = consume_link_token(raw, '3')
        self.assertIsNone(second)
        self.assertIn('مسبقاً', error)
        self.assertEqual(first.chat_id, '3')

    def test_token_cannot_link_inactive_membership(self):
        raw, _expires = issue_link_token(self.cashier, self.store)
        StoreMembership.objects.filter(store=self.store, user=self.cashier).update(is_active=False)
        connection, error = consume_link_token(raw, '9')
        self.assertIsNone(connection)
        self.assertIn('لا يمكن', error)

    def test_disconnect_stops_notifications(self):
        self._link(self.owner, self.store, '77')
        TelegramNotificationPreference.objects.create(
            user=self.owner, store=self.store, kind='sale', enabled=True,
        )
        res = self.client.post('/api/telegram/disconnect/')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['state'], 'disconnected')
        with patch('telegram.notifications.send_message') as mocked:
            deliver_store_event(self.store.id, 'sale', 'sale:1', 'فاتورة')
        mocked.assert_not_called()

    def test_preferences_and_disabled_notifications(self):
        self._link(self.owner, self.store, '88')
        res = self.client.put('/api/telegram/preferences/', {
            'preferences': [{'kind': 'sale', 'enabled': False}],
        }, format='json')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        with patch('telegram.notifications.send_message') as mocked:
            deliver_store_event(self.store.id, 'sale', 'sale:22', 'فاتورة')
        mocked.assert_not_called()

        self.client.put('/api/telegram/preferences/', {
            'preferences': [{'kind': 'sale', 'enabled': True}],
        }, format='json')
        with patch('telegram.notifications.send_message', return_value={'message_id': 5}) as mocked:
            deliver_store_event(self.store.id, 'sale', 'sale:23', 'فاتورة بيع')
        mocked.assert_called_once()
        log = TelegramNotificationLog.objects.get(event_key='sale:23')
        self.assertEqual(log.status, TelegramNotificationLog.Status.SENT)

    def test_api_failure_is_recorded_and_duplicate_is_skipped(self):
        connection, _raw = self._link(self.owner, self.store, '99')
        TelegramNotificationPreference.objects.create(
            user=self.owner, store=self.store, kind='sale', enabled=True,
        )
        from telegram.client import TelegramAPIError
        with patch('telegram.notifications.send_message', side_effect=TelegramAPIError('timeout', permanent=False)):
            deliver_store_event(self.store.id, 'sale', 'sale:30', 'فاتورة')
        log = TelegramNotificationLog.objects.get(connection=connection, event_key='sale:30')
        self.assertEqual(log.status, TelegramNotificationLog.Status.FAILED)

        with patch('telegram.notifications.send_message', return_value={'message_id': 8}) as mocked:
            deliver_store_event(self.store.id, 'sale', 'sale:30', 'فاتورة')
            deliver_store_event(self.store.id, 'sale', 'sale:30', 'فاتورة')
        self.assertEqual(mocked.call_count, 1)
        log.refresh_from_db()
        self.assertEqual(log.status, TelegramNotificationLog.Status.SENT)

    def test_store_isolation(self):
        self._link(self.owner, self.store, '101')
        self._link(self.other, self.other_store, '202')
        TelegramNotificationPreference.objects.create(
            user=self.owner, store=self.store, kind='sale', enabled=True,
        )
        TelegramNotificationPreference.objects.create(
            user=self.other, store=self.other_store, kind='sale', enabled=True,
        )
        with patch('telegram.notifications.send_message', return_value={'message_id': 1}) as mocked:
            deliver_store_event(self.store.id, 'sale', 'sale:iso', 'متجر أول')
        mocked.assert_called_once_with('101', 'متجر أول')
        self.assertFalse(
            TelegramNotificationLog.objects.filter(store=self.other_store, event_key='sale:iso').exists()
        )

        other_client = APIClient()
        other_client.force_authenticate(user=self.other)
        other_client.credentials(HTTP_X_STORE_ID=str(self.store.id))
        denied = other_client.get('/api/telegram/status/')
        self.assertEqual(denied.status_code, status.HTTP_403_FORBIDDEN)

    def test_cashier_cannot_enable_purchase_notifications(self):
        self._link(self.cashier, self.store, '303')
        cashier_client = APIClient()
        cashier_client.force_authenticate(user=self.cashier)
        cashier_client.credentials(HTTP_X_STORE_ID=str(self.store.id))
        res = cashier_client.put('/api/telegram/preferences/', {
            'preferences': [{'kind': 'purchase', 'enabled': True}],
        }, format='json')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_webhook_rejects_bad_secret(self):
        res = APIClient().post(
            '/api/telegram/webhook/',
            {'message': {'chat': {'id': 1}, 'text': '/help'}},
            format='json',
            HTTP_X_TELEGRAM_BOT_API_SECRET_TOKEN='wrong',
        )
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

    def test_unlinked_status_hides_store_name_in_bot(self):
        with patch('telegram.bot.send_message', return_value={'message_id': 2}) as mocked:
            APIClient().post(
                '/api/telegram/webhook/',
                {'message': {'chat': {'id': 404}, 'text': '/status'}},
                format='json',
                HTTP_X_TELEGRAM_BOT_API_SECRET_TOKEN='webhook-secret',
            )
        text = mocked.call_args[0][1]
        self.assertNotIn(self.store.name, text)
        self.assertIn('غير مرتبط', text)

    def test_unauthenticated_status_is_rejected(self):
        res = APIClient().get('/api/telegram/status/')
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_notify_sale_waits_for_commit(self):
        self._link(self.owner, self.store, '505')
        TelegramNotificationPreference.objects.create(
            user=self.owner, store=self.store, kind='sale', enabled=True,
        )

        class FakeSale:
            id = 901
            invoice_number = 'INV-901'
            total = 10
            amount_paid = 10
            currency = 'USD'
            store = self.store

        with patch('telegram.notifications.send_message', return_value={'message_id': 3}) as mocked:
            with self.captureOnCommitCallbacks(execute=True):
                notify_sale(FakeSale())
        mocked.assert_called()
        sent_text = mocked.call_args[0][1]
        self.assertIn('INV-901', sent_text)
        self.assertIn('المدفوع', sent_text)
        self.assertIn('المتبقي', sent_text)
        self.assertTrue(TelegramNotificationLog.objects.filter(event_key='sale:901').exists())

    def test_disabled_store_blocks_link_and_notifications(self):
        self._link(self.owner, self.store, '707')
        TelegramNotificationPreference.objects.create(
            user=self.owner, store=self.store, kind='sale', enabled=True,
        )
        self.store.telegram_enabled = False
        self.store.save(update_fields=['telegram_enabled'])
        res = self.client.post('/api/telegram/link/')
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)
        with patch('telegram.notifications.send_message') as mocked:
            deliver_store_event(self.store.id, 'sale', 'sale:disabled', 'فاتورة')
        mocked.assert_not_called()

    def test_owner_sees_new_notification_kinds(self):
        self._link(self.owner, self.store, '606')
        res = self.client.get('/api/telegram/status/')
        kinds = {row['kind'] for row in res.data['preferences']}
        self.assertIn('sale_cancel', kinds)
        self.assertIn('expense', kinds)
        self.assertIn('repair_update', kinds)
