from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from blacklist.models import BlacklistedDevice
from stores.models import Role, Store, StoreMembership

User = get_user_model()


def _make_store(username, store_name, *, blacklist_enabled=True):
    user = User.objects.create_user(username=username, password='Test1234!')
    store = Store.objects.create(
        name=store_name,
        owner=user,
        blacklist_enabled=blacklist_enabled,
    )
    owner_role, _ = Role.objects.get_or_create(code=Role.Code.OWNER, defaults={'name': 'مالك'})
    StoreMembership.objects.get_or_create(
        store=store, user=user, defaults={'role': owner_role, 'is_active': True},
    )
    return user, store


class BlacklistAPITests(APITestCase):
    def setUp(self):
        self.user_a, self.store_a = _make_store('owner_a', 'Store A', blacklist_enabled=True)
        self.user_b, self.store_b = _make_store('owner_b', 'Store B', blacklist_enabled=True)
        self.user_off, self.store_off = _make_store('owner_off', 'Store Off', blacklist_enabled=False)
        self.client = APIClient()

    def _auth(self, user, store):
        self.client.force_authenticate(user=user)
        self.client.credentials(HTTP_X_STORE_ID=str(store.id))

    def test_feature_disabled_blocks(self):
        self._auth(self.user_off, self.store_off)
        res = self.client.get('/api/blacklist/')
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

    def test_create_and_shared_search(self):
        self._auth(self.user_a, self.store_a)
        res = self.client.post(
            '/api/blacklist/',
            {'imei': '356938035643809', 'phone_model': 'iPhone 13'},
            format='json',
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(BlacklistedDevice.objects.count(), 1)

        self._auth(self.user_b, self.store_b)
        search = self.client.get('/api/blacklist/search/', {'imei': '356938035643809'})
        self.assertEqual(search.status_code, status.HTTP_200_OK)
        self.assertTrue(search.data['found'])
        self.assertEqual(search.data['device']['phone_model'], 'iPhone 13')

    def test_duplicate_imei_rejected(self):
        BlacklistedDevice.objects.create(
            imei='356938035643809',
            phone_model='Galaxy A54',
            store=self.store_a,
            reported_by=self.user_a,
        )
        self._auth(self.user_b, self.store_b)
        res = self.client.post(
            '/api/blacklist/',
            {'imei': '356938035643809', 'phone_model': 'iPhone 12'},
            format='json',
        )
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_only_reporting_store_can_delete(self):
        device = BlacklistedDevice.objects.create(
            imei='356938035643809',
            phone_model='iPhone 13',
            store=self.store_a,
            reported_by=self.user_a,
        )
        self._auth(self.user_b, self.store_b)
        res = self.client.delete(f'/api/blacklist/{device.id}/')
        self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)

        self._auth(self.user_a, self.store_a)
        res = self.client.delete(f'/api/blacklist/{device.id}/')
        self.assertEqual(res.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(BlacklistedDevice.objects.count(), 0)

    def test_report_keeps_snapshot_names_after_user_and_store_deleted(self):
        self._auth(self.user_a, self.store_a)
        res = self.client.post(
            '/api/blacklist/',
            {'imei': '356938035643809', 'phone_model': 'iPhone 13'},
            format='json',
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.client.force_authenticate(user=None)

        self.store_a.delete()
        self.user_a.delete()

        device = BlacklistedDevice.objects.get(imei='356938035643809')
        self.assertIsNone(device.store_id)
        self.assertIsNone(device.reported_by_id)
        self.assertEqual(device.store_name, 'Store A')
        self.assertEqual(device.reporter_username, 'owner_a')

        self._auth(self.user_b, self.store_b)
        search = self.client.get('/api/blacklist/search/', {'imei': '356938035643809'})
        self.assertTrue(search.data['found'])
        self.assertEqual(search.data['device']['store_name'], 'Store A')

    def test_deleting_store_does_not_block_and_keeps_shared_record(self):
        device = BlacklistedDevice.objects.create(
            imei='356938035643809',
            phone_model='iPhone 13',
            store=self.store_a,
            reported_by=self.user_a,
        )
        self.store_a.delete()
        device.refresh_from_db()
        self.assertIsNone(device.store_id)
        self.assertEqual(device.imei, '356938035643809')

        self._auth(self.user_b, self.store_b)
        search = self.client.get('/api/blacklist/search/', {'imei': '356938035643809'})
        self.assertEqual(search.status_code, status.HTTP_200_OK)
        self.assertTrue(search.data['found'])
