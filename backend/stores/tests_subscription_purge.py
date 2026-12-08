from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from blacklist.models import BlacklistedDevice
from stores.models import Role, Store, StoreMembership, Subscription

User = get_user_model()


def _make_store(username, store_name):
    user = User.objects.create_user(username=username, password='Test1234!')
    store = Store.objects.create(name=store_name, owner=user, blacklist_enabled=True)
    owner_role, _ = Role.objects.get_or_create(code=Role.Code.OWNER, defaults={'name': 'مالك'})
    StoreMembership.objects.get_or_create(
        store=store, user=user, defaults={'role': owner_role, 'is_active': True},
    )
    return user, store


class SubscriptionPurgeAdminTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser('root', 'root@example.com', 'Root1234!')
        self.client.force_login(self.admin)
        self.owner, self.store = _make_store('victim', 'Victim Shop')
        self.sub = Subscription.objects.get(store=self.store)
        BlacklistedDevice.objects.create(
            imei='356938035643809',
            phone_model='iPhone 13',
            store=self.store,
            reported_by=self.owner,
            store_name=self.store.name,
            reporter_username=self.owner.username,
        )

    def test_confirmation_page_renders(self):
        url = reverse('admin:stores_subscription_purge', args=[self.sub.pk])
        res = self.client.get(url)
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'Victim Shop')

    def test_delete_button_redirects_to_full_purge(self):
        url = reverse('admin:stores_subscription_delete', args=[self.sub.pk])
        res = self.client.get(url)
        self.assertEqual(res.status_code, 302)
        self.assertIn('/purge/', res['Location'])

    def test_purge_requires_confirm_text(self):
        url = reverse('admin:stores_subscription_purge', args=[self.sub.pk])
        self.client.post(url, {'apply': '1', 'confirm_text': 'nope'})
        self.assertTrue(Store.objects.filter(pk=self.store.pk).exists())
        self.assertTrue(User.objects.filter(pk=self.owner.pk).exists())

    def test_purge_removes_store_owner_and_keeps_blacklist_report(self):
        url = reverse('admin:stores_subscription_purge', args=[self.sub.pk])
        res = self.client.post(url, {'apply': '1', 'confirm_text': 'DELETE'})
        self.assertEqual(res.status_code, 302)

        self.assertFalse(Subscription.objects.filter(pk=self.sub.pk).exists())
        self.assertFalse(Store.objects.filter(pk=self.store.pk).exists())
        self.assertFalse(User.objects.filter(pk=self.owner.pk).exists())

        device = BlacklistedDevice.objects.get(imei='356938035643809')
        self.assertIsNone(device.store_id)
        self.assertEqual(device.store_name, 'Victim Shop')
        self.assertEqual(device.reporter_username, 'victim')

    def test_bulk_action_purges_selected(self):
        url = reverse('admin:stores_subscription_changelist')
        res = self.client.post(url, {
            'action': 'purge_subscription_and_user',
            '_selected_action': [self.sub.pk],
            'apply': '1',
            'confirm_text': 'DELETE',
        })
        self.assertEqual(res.status_code, 302)
        self.assertFalse(Store.objects.filter(pk=self.store.pk).exists())
        self.assertFalse(User.objects.filter(pk=self.owner.pk).exists())

    def test_staff_owner_is_kept_but_store_is_deleted(self):
        staff_owner, staff_store = _make_store('staff_owner', 'Staff Shop')
        staff_owner.is_staff = True
        staff_owner.save(update_fields=['is_staff'])
        sub = Subscription.objects.get(store=staff_store)
        url = reverse('admin:stores_subscription_purge', args=[sub.pk])
        self.client.post(url, {'apply': '1', 'confirm_text': 'DELETE'})
        self.assertFalse(Store.objects.filter(pk=staff_store.pk).exists())
        self.assertTrue(User.objects.filter(pk=staff_owner.pk).exists())
