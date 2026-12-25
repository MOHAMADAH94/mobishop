from decimal import Decimal

from django.test import TestCase

from products.models import Product
from purchases.models import Supplier
from purchases.services import create_purchase, record_purchase_payment
from sales.services import cancel_sale, create_sale, process_partial_return
from stores.cashbox import compute_cashbox
from stores.models import Role, Store, StoreMembership
from users.models import User


def _store():
    user = User.objects.create_user(username='cash_owner', password='pass12345')
    store = Store.objects.create(name='cash shop', owner=user, currency='USD')
    store.settings.tax_rate = Decimal('15')
    store.settings.save(update_fields=['tax_rate'])
    role, _ = Role.objects.get_or_create(code=Role.Code.OWNER, defaults={'name': 'مالك'})
    StoreMembership.objects.get_or_create(store=store, user=user, defaults={'role': role, 'is_active': True})
    product = Product.objects.create(
        store=store, name='كفر', buy_price=Decimal('8'), sell_price=Decimal('25'), quantity=10,
    )
    return user, store, product


def _usd(store):
    return next(row for row in compute_cashbox(store)['currencies'] if row['code'] == 'USD')


class CashboxMovementTests(TestCase):
    def setUp(self):
        self.user, self.store, self.product = _store()

    def test_partial_purchase_and_later_cash_payment(self):
        supplier = Supplier.objects.create(store=self.store, name='مورد', phone='0999')
        purchase = create_purchase(
            self.store,
            self.user,
            [{'product_id': self.product.id, 'quantity': 1, 'unit_cost': Decimal('120')}],
            supplier=supplier,
            payment_method='partial',
            amount_paid=Decimal('50'),
        )
        box = _usd(self.store)
        self.assertEqual(Decimal(box['cash_out']), Decimal('50'))
        self.assertEqual(Decimal(box['balance']), Decimal('-50'))

        rest = purchase.total - Decimal('50')
        record_purchase_payment(purchase, rest, self.user, method='cash')
        box = _usd(self.store)
        self.assertEqual(Decimal(box['cash_out']), purchase.total)
        self.assertEqual(Decimal(box['breakdown']['purchases']), purchase.total)

    def test_partial_cash_return_leaves_the_drawer(self):
        sale = create_sale(
            self.store,
            self.user,
            [{'product_id': self.product.id, 'quantity': 2, 'unit_price': Decimal('25')}],
            payment_method='cash',
        )
        item = sale.items.get()
        process_partial_return(sale, self.user, [{'sale_item_id': item.id, 'quantity': 1}])
        box = _usd(self.store)
        self.assertEqual(Decimal(box['cash_in']), sale.amount_paid)
        self.assertEqual(Decimal(box['breakdown']['refunds']), Decimal('28.75'))
        self.assertEqual(Decimal(box['balance']), sale.amount_paid - Decimal('28.75'))

    def test_cancel_after_partial_return_returns_remaining_cash(self):
        sale = create_sale(
            self.store,
            self.user,
            [{'product_id': self.product.id, 'quantity': 2, 'unit_price': Decimal('25')}],
            payment_method='cash',
        )
        item = sale.items.get()
        process_partial_return(sale, self.user, [{'sale_item_id': item.id, 'quantity': 1}])
        sale.refresh_from_db()
        cancel_sale(sale, self.user)
        box = _usd(self.store)
        self.assertEqual(Decimal(box['balance']), Decimal('0'))

    def test_date_range_keeps_full_balance_and_sums_the_period(self):
        from datetime import timedelta
        from django.utils import timezone

        sale = create_sale(
            self.store,
            self.user,
            [{'product_id': self.product.id, 'quantity': 1, 'unit_price': Decimal('25')}],
            payment_method='cash',
        )
        full = _usd(self.store)
        today = timezone.localdate()
        yesterday = today - timedelta(days=1)
        sale.created_at = timezone.now() - timedelta(days=1)
        sale.save(update_fields=['created_at'])
        sale.payments.update(created_at=sale.created_at)

        same_day = compute_cashbox(self.store, today.isoformat(), today.isoformat())
        today_box = next(row for row in same_day['currencies'] if row['code'] == 'USD')
        self.assertEqual(Decimal(today_box['cash_in']), Decimal('0'))
        self.assertEqual(Decimal(today_box['balance']), Decimal(full['balance']))

        week = compute_cashbox(self.store, yesterday.isoformat(), today.isoformat())
        week_box = next(row for row in week['currencies'] if row['code'] == 'USD')
        self.assertEqual(Decimal(week_box['cash_in']), Decimal(full['cash_in']))
        self.assertEqual(Decimal(week_box['balance']), Decimal(full['balance']))
        self.assertEqual(Decimal(week_box['opening']), Decimal(full['opening']))

        all_time = compute_cashbox(self.store)
        self.assertEqual(all_time['currencies'][0]['balance'], full['balance'])
        self.assertFalse(all_time['ranged'])

    def test_payment_methods_stay_inside_each_currency(self):
        from stores.currency_service import rate_to_base_from_display
        from stores.models import StoreCurrency

        rate = rate_to_base_from_display('USD', 'SYP', Decimal('15000'))
        StoreCurrency.objects.update_or_create(
            store=self.store, code='USD',
            defaults={'rate_to_base': Decimal('1'), 'is_active': True},
        )
        StoreCurrency.objects.update_or_create(
            store=self.store, code='SYP',
            defaults={'rate_to_base': rate, 'is_active': True},
        )
        self.store.settings.tax_rate = Decimal('0')
        self.store.settings.save(update_fields=['tax_rate'])
        create_sale(
            self.store,
            self.user,
            [{'product_id': self.product.id, 'quantity': 1, 'unit_price': Decimal('25')}],
            payment_method='cash',
            currency='USD',
        )
        create_sale(
            self.store,
            self.user,
            [{
                'product_id': self.product.id,
                'quantity': 1,
                'unit_price': Decimal('10'),
                'unit_price_pay': Decimal('150000'),
            }],
            payment_method='cash',
            currency='SYP',
            display_exchange_rate=Decimal('15000'),
        )
        box = compute_cashbox(self.store)
        usd = next(row for row in box['currencies'] if row['code'] == 'USD')
        syp = next(row for row in box['currencies'] if row['code'] == 'SYP')
        self.assertEqual(usd['payment_methods'][0]['currency'], 'USD')
        self.assertEqual(Decimal(usd['payment_methods'][0]['total']), Decimal('25'))
        self.assertEqual(syp['payment_methods'][0]['currency'], 'SYP')
        self.assertEqual(Decimal(syp['payment_methods'][0]['total']), Decimal('150000'))
        self.assertNotIn('payment_methods', box)

    def test_invalid_cashbox_dates_are_rejected(self):
        with self.assertRaises(ValueError):
            compute_cashbox(self.store, '2026-12-25', '2026-12-20')
        with self.assertRaises(ValueError):
            compute_cashbox(self.store, '25-12-2026', None)

    def test_manual_cancel_removes_cash_sale_from_drawer(self):
        sale = create_sale(
            self.store,
            self.user,
            [{'product_id': self.product.id, 'quantity': 1, 'unit_price': Decimal('25')}],
            payment_method='cash',
        )
        cancel_sale(sale, self.user)
        box = _usd(self.store)
        self.assertEqual(Decimal(box['balance']), Decimal('0'))
