from datetime import timedelta

from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from stores.models import Role, Store, StoreMembership, StoreRolePermission
from users.activation import issue_activation
from users.models import AccountActivation, User


class EmployeeActivationTests(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username='shop_owner', password='OwnerPass123')
        self.store = Store.objects.create(name='متجر التفعيل', owner=self.owner, currency='USD')
        self.cashier_role = Role.objects.get(code=Role.Code.CASHIER)
        self.client = APIClient()
        self.client.force_authenticate(user=self.owner)
        self.client.credentials(HTTP_X_STORE_ID=str(self.store.id))

    def test_invite_returns_activation_link_and_employee_sets_password(self):
        res = self.client.post('/api/stores/invite/', {
            'username': 'cashier1',
            'first_name': 'سامي',
            'role_id': self.cashier_role.id,
        }, format='json')
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        token = res.data['activation_token']
        self.assertTrue(res.data['user']['needs_activation'])

        user = User.objects.get(username='cashier1')
        self.assertFalse(user.has_usable_password())

        public = APIClient()
        info = public.get(f'/api/auth/activate/{token}/')
        self.assertEqual(info.status_code, status.HTTP_200_OK)
        self.assertEqual(info.data['username'], 'cashier1')

        bad = public.post(f'/api/auth/activate/{token}/', {
            'password': 'short',
            'password_confirm': 'short',
        }, format='json')
        self.assertEqual(bad.status_code, status.HTTP_400_BAD_REQUEST)

        done = public.post(f'/api/auth/activate/{token}/', {
            'password': 'RiverStone88!',
            'password_confirm': 'RiverStone88!',
        }, format='json')
        self.assertEqual(done.status_code, status.HTTP_200_OK)

        reused = public.get(f'/api/auth/activate/{token}/')
        self.assertEqual(reused.status_code, status.HTTP_400_BAD_REQUEST)

        login = public.post('/api/auth/login/', {
            'username': 'cashier1',
            'password': 'RiverStone88!',
        }, format='json')
        self.assertEqual(login.status_code, status.HTTP_200_OK)
        self.assertIn('access', login.data)

    def test_existing_password_is_not_reset(self):
        employee = User.objects.create_user(username='ready_user', password='KeepThisPass1', email='ready@example.com')
        res = self.client.post('/api/stores/invite/', {
            'username': 'ready_user',
            'email': 'ready@example.com',
            'role_id': self.cashier_role.id,
        }, format='json')
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertNotIn('activation_token', res.data)
        employee.refresh_from_db()
        self.assertTrue(employee.check_password('KeepThisPass1'))

    def test_owner_can_reissue_link_for_old_unusable_account(self):
        pending = User.objects.create(username='old_pending', email='old@example.com')
        pending.set_unusable_password()
        pending.save()
        StoreMembership.objects.create(store=self.store, user=pending, role=self.cashier_role, is_active=True)
        membership = StoreMembership.objects.get(store=self.store, user=pending)

        res = self.client.post(f'/api/stores/members/{membership.id}/activation-link/')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        token = res.data['activation_token']

        public = APIClient()
        done = public.post(f'/api/auth/activate/{token}/', {
            'password': 'RiverStone88!',
            'password_confirm': 'RiverStone88!',
        }, format='json')
        self.assertEqual(done.status_code, status.HTTP_200_OK)
        pending.refresh_from_db()
        self.assertTrue(pending.check_password('RiverStone88!'))

    def test_expired_link_is_rejected(self):
        user = User.objects.create(username='expired_user')
        user.set_unusable_password()
        user.save()
        activation = issue_activation(user)
        AccountActivation.objects.filter(pk=activation.pk).update(expires_at=timezone.now() - timedelta(hours=1))
        public = APIClient()
        res = public.get(f'/api/auth/activate/{activation.token}/')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cashier_without_dashboard_still_has_pos_permission(self):
        StoreRolePermission.objects.update_or_create(
            store=self.store,
            role=self.cashier_role,
            defaults={'permissions': ['pos', 'sales']},
        )
        employee = User.objects.create_user(username='pos_only', password='RiverStone88!')
        StoreMembership.objects.create(store=self.store, user=employee, role=self.cashier_role, is_active=True)

        client = APIClient()
        client.force_authenticate(user=employee)
        res = client.get('/api/stores/')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        stores = res.data if isinstance(res.data, list) else res.data.get('results', res.data)
        role = stores[0]['role']
        self.assertNotIn('dashboard', role['permissions'])
        self.assertIn('pos', role['permissions'])
        self.assertNotIn('*', role['permissions'])

    def test_pending_employee_cannot_login_before_activation(self):
        res = self.client.post('/api/stores/invite/', {
            'username': 'pending_login',
            'role_id': self.cashier_role.id,
        }, format='json')
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        public = APIClient()
        login = public.post('/api/auth/login/', {
            'username': 'pending_login',
            'password': 'RiverStone88!',
        }, format='json')
        self.assertIn(login.status_code, (status.HTTP_400_BAD_REQUEST, status.HTTP_401_UNAUTHORIZED))

    def test_cashier_cannot_invite_or_issue_activation_link(self):
        cashier = User.objects.create_user(username='cashier_no_invite', password='RiverStone88!')
        membership = StoreMembership.objects.create(
            store=self.store, user=cashier, role=self.cashier_role, is_active=True,
        )
        client = APIClient()
        client.force_authenticate(user=cashier)
        client.credentials(HTTP_X_STORE_ID=str(self.store.id))

        invite = client.post('/api/stores/invite/', {
            'username': 'blocked_invite',
            'role_id': self.cashier_role.id,
        }, format='json')
        self.assertEqual(invite.status_code, status.HTTP_403_FORBIDDEN)
        self.assertFalse(User.objects.filter(username='blocked_invite').exists())

        link = client.post(f'/api/stores/members/{membership.id}/activation-link/')
        self.assertEqual(link.status_code, status.HTTP_403_FORBIDDEN)

    def test_reissued_link_invalidates_previous_link(self):
        pending = User.objects.create(username='reissue_user')
        pending.set_unusable_password()
        pending.save()
        membership = StoreMembership.objects.create(
            store=self.store, user=pending, role=self.cashier_role, is_active=True,
        )
        first = self.client.post(f'/api/stores/members/{membership.id}/activation-link/')
        second = self.client.post(f'/api/stores/members/{membership.id}/activation-link/')
        self.assertEqual(first.status_code, status.HTTP_200_OK)
        self.assertEqual(second.status_code, status.HTTP_200_OK)
        public = APIClient()
        old = public.get(f"/api/auth/activate/{first.data['activation_token']}/")
        new = public.get(f"/api/auth/activate/{second.data['activation_token']}/")
        self.assertEqual(old.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(new.status_code, status.HTTP_200_OK)

    def _cashier_member(self, username='member_cashier'):
        employee = User.objects.create_user(username=username, password='RiverStone88!')
        membership = StoreMembership.objects.create(
            store=self.store, user=employee, role=self.cashier_role, is_active=True,
        )
        return employee, membership

    def test_owner_can_suspend_and_resume_employee(self):
        employee, membership = self._cashier_member()
        suspended = self.client.post(f'/api/stores/members/{membership.id}/suspend/')
        self.assertEqual(suspended.status_code, status.HTTP_200_OK, suspended.data)
        membership.refresh_from_db()
        self.assertFalse(membership.is_active)

        public = APIClient()
        blocked = public.post('/api/auth/login/', {
            'username': employee.username,
            'password': 'RiverStone88!',
        }, format='json')
        self.assertEqual(blocked.status_code, status.HTTP_403_FORBIDDEN)

        resumed = self.client.post(f'/api/stores/members/{membership.id}/resume/')
        self.assertEqual(resumed.status_code, status.HTTP_200_OK, resumed.data)
        membership.refresh_from_db()
        self.assertTrue(membership.is_active)
        login = public.post('/api/auth/login/', {
            'username': employee.username,
            'password': 'RiverStone88!',
        }, format='json')
        self.assertEqual(login.status_code, status.HTTP_200_OK)

    def test_owner_can_delete_employee_without_removing_other_data(self):
        employee, membership = self._cashier_member('to_delete')
        deleted = self.client.delete(f'/api/stores/members/{membership.id}/')
        self.assertEqual(deleted.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(StoreMembership.objects.filter(pk=membership.id).exists())
        self.assertTrue(User.objects.filter(pk=employee.id).exists())
        employee.refresh_from_db()
        self.assertFalse(employee.is_active)

        public = APIClient()
        login = public.post('/api/auth/login/', {
            'username': employee.username,
            'password': 'RiverStone88!',
        }, format='json')
        self.assertIn(login.status_code, (status.HTTP_400_BAD_REQUEST, status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN))

        invited = self.client.post('/api/stores/invite/', {
            'username': employee.username,
            'role_id': self.cashier_role.id,
        }, format='json')
        self.assertEqual(invited.status_code, status.HTTP_201_CREATED, invited.data)
        employee.refresh_from_db()
        self.assertTrue(employee.is_active)
        self.assertTrue(employee.check_password('RiverStone88!'))

    def test_activation_keeps_employee_role_separate_from_owner(self):
        res = self.client.post('/api/stores/invite/', {
            'username': 'activated_cashier',
            'role_id': self.cashier_role.id,
        }, format='json')
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        public = APIClient()
        done = public.post(f"/api/auth/activate/{res.data['activation_token']}/", {
            'password': 'RiverStone88!',
            'password_confirm': 'RiverStone88!',
        }, format='json')
        self.assertEqual(done.status_code, status.HTTP_200_OK)
        self.assertEqual(done.data['username'], 'activated_cashier')

        employee = User.objects.get(username='activated_cashier')
        membership = StoreMembership.objects.get(store=self.store, user=employee)
        self.assertEqual(membership.role.code, Role.Code.CASHIER)
        self.owner.refresh_from_db()
        self.assertTrue(self.owner.check_password('OwnerPass123'))

        login = public.post('/api/auth/login/', {
            'username': 'activated_cashier',
            'password': 'RiverStone88!',
        }, format='json')
        self.assertEqual(login.status_code, status.HTTP_200_OK)
        public.credentials(HTTP_AUTHORIZATION=f"Bearer {login.data['access']}")
        me = public.get('/api/auth/me/')
        self.assertEqual(me.data['username'], 'activated_cashier')
        stores = public.get('/api/stores/')
        payload = stores.data if isinstance(stores.data, list) else stores.data.get('results', stores.data)
        self.assertEqual(payload[0]['role']['code'], Role.Code.CASHIER)
        self.assertNotIn('*', payload[0]['role']['permissions'])

    def test_suspended_employee_sees_account_status(self):
        employee, membership = self._cashier_member('status_cashier')
        employee_client = APIClient()
        employee_client.force_authenticate(user=employee)
        self.client.post(f'/api/stores/members/{membership.id}/suspend/')
        me = employee_client.get('/api/auth/me/')
        self.assertEqual(me.status_code, status.HTTP_200_OK)
        self.assertEqual(me.data['account_access'], 'suspended')
        created = employee_client.post('/api/stores/create/', {'name': 'متجر جديد'}, format='json')
        self.assertEqual(created.status_code, status.HTTP_400_BAD_REQUEST)

        self.client.post(f'/api/stores/members/{membership.id}/resume/')
        me = employee_client.get('/api/auth/me/')
        self.assertEqual(me.data['account_access'], '')

    def test_owner_membership_cannot_be_suspended_or_deleted(self):
        owner_membership = StoreMembership.objects.get(store=self.store, user=self.owner)
        suspended = self.client.post(f'/api/stores/members/{owner_membership.id}/suspend/')
        self.assertEqual(suspended.status_code, status.HTTP_400_BAD_REQUEST)
        deleted = self.client.delete(f'/api/stores/members/{owner_membership.id}/')
        self.assertEqual(deleted.status_code, status.HTTP_400_BAD_REQUEST)
        owner_membership.refresh_from_db()
        self.assertTrue(owner_membership.is_active)

    def test_cashier_cannot_suspend_or_delete_employee(self):
        employee, membership = self._cashier_member('target_cashier')
        other, _ = self._cashier_member('other_cashier')
        client = APIClient()
        client.force_authenticate(user=other)
        client.credentials(HTTP_X_STORE_ID=str(self.store.id))
        self.assertEqual(client.post(f'/api/stores/members/{membership.id}/suspend/').status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(client.delete(f'/api/stores/members/{membership.id}/').status_code, status.HTTP_403_FORBIDDEN)
        membership.refresh_from_db()
        self.assertTrue(membership.is_active)
        self.assertTrue(employee.is_active)

    def test_owner_keeps_full_permissions(self):
        res = self.client.get('/api/stores/')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        stores = res.data if isinstance(res.data, list) else res.data.get('results', res.data)
        self.assertIn('*', stores[0]['role']['permissions'])

    def test_activated_employee_keeps_assigned_role(self):
        StoreRolePermission.objects.update_or_create(
            store=self.store,
            role=self.cashier_role,
            defaults={'permissions': ['pos', 'sales']},
        )
        res = self.client.post('/api/stores/invite/', {
            'username': 'role_cashier',
            'role_id': self.cashier_role.id,
        }, format='json')
        token = res.data['activation_token']
        public = APIClient()
        done = public.post(f'/api/auth/activate/{token}/', {
            'password': 'RiverStone88!',
            'password_confirm': 'RiverStone88!',
        }, format='json')
        self.assertEqual(done.status_code, status.HTTP_200_OK)
        login = public.post('/api/auth/login/', {
            'username': 'role_cashier',
            'password': 'RiverStone88!',
        }, format='json')
        self.assertEqual(login.status_code, status.HTTP_200_OK)
        public.credentials(HTTP_AUTHORIZATION=f"Bearer {login.data['access']}")
        stores = public.get('/api/stores/')
        payload = stores.data if isinstance(stores.data, list) else stores.data.get('results', stores.data)
        role = payload[0]['role']
        self.assertEqual(role['code'], Role.Code.CASHIER)
        self.assertNotIn('dashboard', role['permissions'])
        self.assertIn('pos', role['permissions'])
