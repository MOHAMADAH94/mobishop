from decimal import Decimal

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from core.date_ranges import local_day_bounds
from core.repair_economics import delivered_repair_totals, repair_deposits_for_period
from core.sale_economics import sale_financials
from products.models import Product
from repairs.models import RepairOrder
from sales.models import Sale, SaleItem
from sales.services import create_sale
from stores.models import Role, Store, StoreMembership
from users.models import User


def _make_store(username):
    user = User.objects.create_user(username=username, password='pass12345')
    store = Store.objects.create(name=f'{username} shop', owner=user, currency='USD')
    owner_role, _ = Role.objects.get_or_create(code=Role.Code.OWNER, defaults={'name': 'مالك'})
    StoreMembership.objects.get_or_create(
        store=store, user=user, defaults={'role': owner_role, 'is_active': True},
    )
    return user, store


def _sale(store, **kwargs):
    defaults = dict(
        invoice_number='T-1',
        currency='USD',
        exchange_rate_to_base=Decimal('1'),
        subtotal=Decimal('0'),
        discount=Decimal('0'),
        tax_amount=Decimal('0'),
        total=Decimal('0'),
    )
    defaults.update(kwargs)
    return Sale.objects.create(store=store, **defaults)


class SaleEconomicsTests(TestCase):
    def setUp(self):
        self.user, self.store = _make_store('econ_owner')

    def test_invoice_discount_and_tax_are_not_profit(self):
        sale = _sale(
            self.store,
            subtotal=Decimal('100'),
            discount=Decimal('10'),
            tax_amount=Decimal('13.5'),
            total=Decimal('103.5'),
        )
        SaleItem.objects.create(
            sale=sale, product_name='هاتف', quantity=Decimal('1'),
            unit_price=Decimal('100'), cost_price=Decimal('60'),
            discount=Decimal('0'), line_total=Decimal('100'),
        )
        revenue, cogs, profit = sale_financials(sale)
        self.assertEqual(revenue, Decimal('90'))
        self.assertEqual(cogs, Decimal('60'))
        self.assertEqual(profit, Decimal('30'))

    def test_line_discount_and_partial_return(self):
        sale = _sale(self.store, discount=Decimal('20'), invoice_number='T-2')
        SaleItem.objects.create(
            sale=sale, product_name='قطعة', quantity=Decimal('2'),
            quantity_returned=Decimal('1'),
            unit_price=Decimal('100'), cost_price=Decimal('50'),
            discount=Decimal('0'), line_total=Decimal('200'),
        )
        revenue, cogs, profit = sale_financials(sale)
        self.assertEqual(revenue, Decimal('80'))
        self.assertEqual(cogs, Decimal('50'))
        self.assertEqual(profit, Decimal('30'))

    def test_fractional_quantity_and_exchange_rate(self):
        sale = _sale(
            self.store, exchange_rate_to_base=Decimal('2'), invoice_number='T-3',
        )
        SaleItem.objects.create(
            sale=sale, product_name='سلك', quantity=Decimal('1.5'),
            unit_price=Decimal('10'), cost_price=Decimal('4'),
            discount=Decimal('1.5'), line_total=Decimal('13.5'),
        )
        revenue, cogs, profit = sale_financials(sale)
        # (10*1.5 - 1.5) * 2 = 27 base; cost 4 * 1.5 = 6
        self.assertEqual(revenue, Decimal('27'))
        self.assertEqual(cogs, Decimal('6'))
        self.assertEqual(profit, Decimal('21'))

    def test_invoice_discount_splits_across_lines(self):
        sale = _sale(self.store, discount=Decimal('20'), invoice_number='T-4')
        SaleItem.objects.create(
            sale=sale, product_name='أ', quantity=1, unit_price=75,
            cost_price=0, discount=0, line_total=75,
        )
        SaleItem.objects.create(
            sale=sale, product_name='ب', quantity=1, unit_price=25,
            cost_price=0, discount=0, line_total=25,
        )
        revenue, _cogs, profit = sale_financials(sale)
        self.assertEqual(revenue, Decimal('80'))
        self.assertEqual(profit, Decimal('80'))


class RepairEconomicsTests(TestCase):
    def setUp(self):
        self.user, self.store = _make_store('repair_econ')
        self.start, self.end = local_day_bounds(timezone.localdate())

    def test_profit_is_labor_in_base_on_delivery_only(self):
        RepairOrder.objects.create(
            store=self.store, ticket_number='REP-1', issue_description='شاشة',
            status=RepairOrder.Status.DELIVERED,
            labor_cost=Decimal('70'), parts_cost=Decimal('30'),
            exchange_rate_to_base=Decimal('2'),
            completed_at=timezone.now(),
        )
        RepairOrder.objects.create(
            store=self.store, ticket_number='REP-2', issue_description='مفتوح',
            status=RepairOrder.Status.RECEIVED,
            labor_cost=Decimal('100'), parts_cost=Decimal('0'),
            deposit_paid=Decimal('40'),
        )
        RepairOrder.objects.create(
            store=self.store, ticket_number='REP-3', issue_description='ملغي',
            status=RepairOrder.Status.CANCELLED,
            labor_cost=Decimal('50'), parts_cost=Decimal('0'),
            deposit_paid=Decimal('25'),
            completed_at=timezone.now(),
        )
        revenue, parts, labor = delivered_repair_totals(self.store, self.start, self.end)
        self.assertEqual(revenue, Decimal('200'))
        self.assertEqual(parts, Decimal('60'))
        self.assertEqual(labor, Decimal('140'))
        deposits = repair_deposits_for_period(self.store, self.start, self.end)
        self.assertEqual(deposits, Decimal('40'))


class DashboardStatsApiTests(TestCase):
    def setUp(self):
        self.user, self.store = _make_store('dash_econ')
        self.store.settings.tax_rate = Decimal('15')
        self.store.settings.save(update_fields=['tax_rate'])
        self.product = Product.objects.create(
            store=self.store, name='هاتف', buy_price=Decimal('60'),
            sell_price=Decimal('100'), quantity=5,
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        self.client.credentials(HTTP_X_STORE_ID=str(self.store.id))

    def test_dashboard_matches_net_profit(self):
        create_sale(
            self.store, self.user,
            [{'product_id': self.product.id, 'quantity': 1, 'unit_price': Decimal('100')}],
            discount=Decimal('10'),
        )
        RepairOrder.objects.create(
            store=self.store, ticket_number='REP-D', issue_description='بطارية',
            status=RepairOrder.Status.DELIVERED,
            labor_cost=Decimal('70'), parts_cost=Decimal('30'),
            completed_at=timezone.now(),
        )
        response = self.client.get('/api/dashboard/stats/')
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(Decimal(response.data['today_sales']), Decimal('90'))
        self.assertEqual(Decimal(response.data['today_repairs']), Decimal('100'))
        self.assertEqual(Decimal(response.data['today_total']), Decimal('190'))
        self.assertEqual(Decimal(response.data['today_profit']), Decimal('100'))
        self.assertEqual(Decimal(response.data['today_net_profit']), Decimal('100'))
