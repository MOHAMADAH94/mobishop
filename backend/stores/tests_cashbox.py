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
