from decimal import Decimal

from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from core.date_ranges import local_day_bounds
from core.repair_economics import delivered_repair_totals
from intelligence.profit_service import compute_period_profit
from repairs.models import RepairOrder
from stores.models import Role, Store, StoreMembership, StoreRolePermission
from users.models import User


class RepairReceiptTests(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username='repair_owner', password='OwnerPass123')
        self.store = Store.objects.create(name='متجر الصيانة', owner=self.owner, currency='USD')
        self.client = APIClient()
        self.client.force_authenticate(user=self.owner)
        self.client.credentials(HTTP_X_STORE_ID=str(self.store.id))
        self.order = RepairOrder.objects.create(
            store=self.store,
            ticket_number='REP-00001',
            customer_name='سامي',
            customer_phone='0999000000',
            device_brand='Apple',
            device_model='iPhone 13',
            imei='356938035643809',
            issue_description='الشاشة مكسورة\nوالبطارية ضعيفة',
            status=RepairOrder.Status.RECEIVED,
            labor_cost='10',
            parts_cost='5',
            deposit_paid='3',
            created_by=self.owner,
        )

    def test_receipt_and_a4_are_pdf(self):
        for paper in ('receipt', 'a4'):
            res = self.client.get(f'/api/repairs/{self.order.id}/pdf/?paper={paper}')
            self.assertEqual(res.status_code, status.HTTP_200_OK)
            self.assertEqual(res['Content-Type'], 'application/pdf')
            self.assertTrue(res.content.startswith(b'%PDF'))

    def test_other_store_cannot_print(self):
        other = User.objects.create_user(username='other_owner', password='OwnerPass123')
        other_store = Store.objects.create(name='آخر', owner=other, currency='USD')
        client = APIClient()
        client.force_authenticate(user=other)
        client.credentials(HTTP_X_STORE_ID=str(other_store.id))
        res = client.get(f'/api/repairs/{self.order.id}/pdf/')
        self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)

    def test_printing_receipt_does_not_change_ticket_amounts(self):
        self.order.refresh_from_db()
        before = (self.order.labor_cost, self.order.parts_cost, self.order.deposit_paid, self.order.status)
        res = self.client.get(f'/api/repairs/{self.order.id}/pdf/?paper=receipt')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.order.refresh_from_db()
        self.assertEqual(
            (self.order.labor_cost, self.order.parts_cost, self.order.deposit_paid, self.order.status),
            before,
        )
        start, end = local_day_bounds(timezone.localdate())
        revenue, parts, labor = delivered_repair_totals(self.store, start, end)
        self.assertEqual((revenue, parts, labor), (Decimal('0'), Decimal('0'), Decimal('0')))

    def test_profit_is_recognized_only_after_delivery(self):
        start, end = local_day_bounds(timezone.localdate())
        self.order.status = RepairOrder.Status.READY
        self.order.save(update_fields=['status'])
        self.assertEqual(delivered_repair_totals(self.store, start, end), (Decimal('0'), Decimal('0'), Decimal('0')))

        delivered = self.client.patch(f'/api/repairs/{self.order.id}/', {'status': 'delivered'}, format='json')
        self.assertEqual(delivered.status_code, status.HTTP_200_OK, delivered.data)
        revenue, parts, labor = delivered_repair_totals(self.store, start, end)
        self.assertEqual(revenue, Decimal('15'))
        self.assertEqual(parts, Decimal('5'))
        self.assertEqual(labor, Decimal('10'))

        profit = compute_period_profit(self.store, 'today')
        self.assertEqual(Decimal(profit['breakdown']['repairs']['revenue']), Decimal('15'))
        self.assertEqual(Decimal(profit['breakdown']['repairs']['parts_cost']), Decimal('5'))
        self.assertEqual(Decimal(profit['breakdown']['repairs']['profit']), Decimal('10'))

        reopened = self.client.patch(f'/api/repairs/{self.order.id}/', {'status': 'ready'}, format='json')
        self.assertEqual(reopened.status_code, status.HTTP_200_OK, reopened.data)
        self.assertEqual(delivered_repair_totals(self.store, start, end), (Decimal('0'), Decimal('0'), Decimal('0')))

    def test_cancelled_ticket_is_excluded_from_repair_profit(self):
        start, end = local_day_bounds(timezone.localdate())
        self.order.status = RepairOrder.Status.CANCELLED
        self.order.completed_at = timezone.now()
        self.order.save(update_fields=['status', 'completed_at'])
        self.assertEqual(delivered_repair_totals(self.store, start, end), (Decimal('0'), Decimal('0'), Decimal('0')))

    def test_user_without_repairs_permission_cannot_open_repairs(self):
        cashier_role = Role.objects.get(code=Role.Code.CASHIER)
        StoreRolePermission.objects.update_or_create(
            store=self.store,
            role=cashier_role,
            defaults={'permissions': ['pos', 'sales']},
        )
        cashier = User.objects.create_user(username='no_repair', password='RiverStone88!')
        StoreMembership.objects.create(store=self.store, user=cashier, role=cashier_role, is_active=True)
        client = APIClient()
        client.force_authenticate(user=cashier)
        client.credentials(HTTP_X_STORE_ID=str(self.store.id))
        listed = client.get('/api/repairs/')
        self.assertEqual(listed.status_code, status.HTTP_403_FORBIDDEN)
        printed = client.get(f'/api/repairs/{self.order.id}/pdf/')
        self.assertEqual(printed.status_code, status.HTTP_403_FORBIDDEN)
