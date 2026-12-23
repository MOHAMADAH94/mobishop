from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from core.role_permissions import PERMISSION_LABELS, get_effective_permissions
from stores.models import Role, Store, StoreMembership, StoreRolePermission
from users.models import User


class ModulePermissionTests(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username='perm_owner', password='OwnerPass123')
        self.store = Store.objects.create(
            name='متجر الصلاحيات',
            owner=self.owner,
            currency='USD',
            label_printing_enabled=True,
            blacklist_enabled=True,
            compat_enabled=True,
            catalog_enabled=True,
            store_app_enabled=True,
        )
        self.cashier_role, _ = Role.objects.get_or_create(
            code=Role.Code.CASHIER,
            defaults={'name': 'كاشير', 'permissions': []},
        )
        self.cashier = User.objects.create_user(username='perm_cashier', password='RiverStone88!')
        StoreMembership.objects.create(
            store=self.store, user=self.cashier, role=self.cashier_role, is_active=True,
        )
        self.owner_client = APIClient()
        self.owner_client.force_authenticate(user=self.owner)
        self.owner_client.credentials(HTTP_X_STORE_ID=str(self.store.id))
        self.cashier_client = APIClient()
        self.cashier_client.force_authenticate(user=self.cashier)
        self.cashier_client.credentials(HTTP_X_STORE_ID=str(self.store.id))

    def _set_cashier(self, permissions):
        StoreRolePermission.objects.update_or_create(
            store=self.store,
            role=self.cashier_role,
            defaults={'permissions': permissions},
        )

    def test_new_modules_are_listed_for_the_owner(self):
        res = self.owner_client.get('/api/stores/role-permissions/')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        codes = {item['code'] for item in res.data['available_permissions']}
        for code in ('labels', 'cashbox', 'blacklist', 'compat', 'catalog', 'store_app'):
            self.assertIn(code, codes)
            self.assertIn(code, PERMISSION_LABELS)

    def test_borrowed_permissions_do_not_open_new_modules(self):
        self._set_cashier(['pos', 'sales', 'products', 'products_read', 'dashboard', 'settings', 'repairs'])
        for url in (
            '/api/labels/templates/',
            '/api/blacklist/',
            '/api/stores/cashbox/',
            '/api/stores/catalog/',
            '/api/store-app/status/',
        ):
            res = self.cashier_client.get(url)
            self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN, url)

    def test_each_module_permission_opens_only_its_module(self):
        modules = {
            'labels': '/api/labels/templates/',
            'blacklist': '/api/blacklist/',
            'cashbox': '/api/stores/cashbox/',
            'catalog': '/api/stores/catalog/',
            'store_app': '/api/store-app/status/',
        }
        for granted, allowed_url in modules.items():
            self._set_cashier([granted])
            for code, url in modules.items():
                res = self.cashier_client.get(url)
                expected = status.HTTP_200_OK if code == granted else status.HTTP_403_FORBIDDEN
                self.assertEqual(res.status_code, expected, f'{granted} -> {url}')
            self.assertEqual(get_effective_permissions(self.store, self.cashier_role), [granted])

    def test_labels_permission_can_read_products_without_managing_them(self):
        self._set_cashier(['labels'])
        listed = self.cashier_client.get('/api/products/')
        self.assertEqual(listed.status_code, status.HTTP_200_OK)
        created = self.cashier_client.post('/api/products/', {'name': 'هاتف', 'sell_price': '10'}, format='json')
        self.assertEqual(created.status_code, status.HTTP_403_FORBIDDEN)

    def test_owner_still_has_every_module(self):
        for url in (
            '/api/labels/templates/',
            '/api/blacklist/',
            '/api/stores/cashbox/',
            '/api/stores/catalog/',
            '/api/store-app/status/',
        ):
            res = self.owner_client.get(url)
            self.assertEqual(res.status_code, status.HTTP_200_OK, url)
