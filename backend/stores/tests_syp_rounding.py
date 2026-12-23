from decimal import Decimal

from django.test import TestCase

from core.sale_economics import sale_financials
from products.models import Product
from sales.models import SaleItem
from sales.services import create_sale
from stores.currency_service import convert_amount, rate_to_base_from_display
from stores.models import Role, Store, StoreCurrency, StoreMembership
from users.models import User


class SypInvoiceRoundingTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='syp_owner', password='pass12345')
        self.store = Store.objects.create(name='syp shop', owner=self.user, currency='USD')
        self.store.settings.tax_rate = Decimal('0')
        self.store.settings.save(update_fields=['tax_rate'])
        role, _ = Role.objects.get_or_create(code=Role.Code.OWNER, defaults={'name': 'مالك'})
        StoreMembership.objects.get_or_create(
            store=self.store, user=self.user, defaults={'role': role, 'is_active': True},
        )
        self.rate = rate_to_base_from_display('USD', 'SYP', Decimal('15000'))
        StoreCurrency.objects.update_or_create(
            store=self.store, code='USD',
            defaults={'rate_to_base': Decimal('1'), 'is_active': True},
        )
        StoreCurrency.objects.update_or_create(
            store=self.store, code='SYP',
            defaults={'rate_to_base': self.rate, 'is_active': True},
        )
        self.product = Product.objects.create(
            store=self.store,
            name='test',
            buy_price=Decimal('0.05'),
            sell_price=Decimal('0.1333'),
            quantity=5,
        )

    def test_typed_syp_price_is_stored_whole(self):
        sale = create_sale(
            self.store,
            self.user,
            [{
                'product_id': self.product.id,
                'quantity': 1,
                'unit_price': Decimal('0.1333'),
                'unit_price_pay': Decimal('2000'),
            }],
            currency='SYP',
            display_exchange_rate=Decimal('15000'),
            payments=[
                {'method': 'cash', 'amount': Decimal('1000')},
                {'method': 'electronic', 'amount': Decimal('1000')},
            ],
        )
        item = SaleItem.objects.get(sale=sale)
        self.assertEqual(sale.currency, 'SYP')
        self.assertEqual(item.unit_price, Decimal('2000'))
        self.assertEqual(item.line_total, Decimal('2000'))
        self.assertEqual(sale.subtotal, Decimal('2000'))
        self.assertEqual(sale.total, Decimal('2000'))
        self.assertEqual(sale.amount_paid, Decimal('2000'))
        amounts = sorted(sale.payments.values_list('amount', flat=True))
        self.assertEqual(amounts, [Decimal('1000'), Decimal('1000')])

        revenue, _cogs, _profit = sale_financials(sale)
        self.assertEqual(revenue, (Decimal('2000') * sale.exchange_rate_to_base).quantize(Decimal('0.0001')))

    def test_converted_syp_price_has_no_fraction(self):
        sale = create_sale(
            self.store,
            self.user,
            [{'product_id': self.product.id, 'quantity': 1, 'unit_price': Decimal('0.1333')}],
            currency='SYP',
            display_exchange_rate=Decimal('15000'),
        )
        item = sale.items.get()
        self.assertEqual(item.unit_price, item.unit_price.to_integral_value())
        self.assertEqual(sale.total, sale.total.to_integral_value())
        self.assertEqual(sale.amount_paid, sale.total)

    def test_invoice_rate_is_used_when_converting_to_syp(self):
        converted = convert_amount(
            Decimal('1'),
            'USD',
            'SYP',
            self.store,
            rate_override=self.rate,
            places=Decimal('1'),
        )
        self.assertEqual(converted, Decimal('15000'))

    def test_usd_sale_keeps_four_decimal_prices(self):
        sale = create_sale(
            self.store,
            self.user,
            [{'product_id': self.product.id, 'quantity': 1, 'unit_price': Decimal('25.1234')}],
            currency='USD',
            payments=[{'method': 'cash', 'amount': Decimal('25.1234')}],
        )
        self.assertEqual(sale.total, Decimal('25.1234'))
        self.assertEqual(sale.items.get().unit_price, Decimal('25.1234'))
