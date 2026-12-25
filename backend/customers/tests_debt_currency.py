from decimal import Decimal

from django.test import TestCase
from rest_framework.test import APIClient

from customers.models import Customer
from products.models import Product
from sales.services import create_sale, record_sale_payment
from stores.currency_service import amount_in_base, rate_to_base_from_display
from stores.models import Role, Store, StoreCurrency, StoreMembership, Subscription
from users.models import User


class CustomerDebtCurrencyTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='debt_owner', password='pass12345')
        self.store = Store.objects.create(name='debt shop', owner=self.user, currency='USD')
        Subscription.objects.get_or_create(store=self.store)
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
            name='cable',
            buy_price=Decimal('1'),
            sell_price=Decimal('10'),
            quantity=5,
        )
        self.customer = Customer.objects.create(
            store=self.store, name='سامي', phone='0999',
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        self.client.credentials(HTTP_X_STORE_ID=str(self.store.id))

    def test_syp_credit_keeps_invoice_amount_and_base_debt(self):
        sale = create_sale(
            self.store,
            self.user,
            [{
                'product_id': self.product.id,
                'quantity': 1,
                'unit_price': Decimal('10'),
                'unit_price_pay': Decimal('150000'),
            }],
            customer=self.customer,
            currency='SYP',
            display_exchange_rate=Decimal('15000'),
            payments=[],
            amount_paid=Decimal('0'),
            payment_method='partial',
        )
        self.customer.refresh_from_db()
        expected_base = amount_in_base(sale.total, sale.exchange_rate_to_base)
        self.assertEqual(sale.currency, 'SYP')
        self.assertEqual(sale.total, Decimal('150000'))
        self.assertEqual(self.customer.debt, expected_base)

        res = self.client.get(f'/api/customers/{self.customer.id}/')
        self.assertEqual(res.status_code, 200)
        refs = res.data['debt_references']
        self.assertEqual(len(refs), 1)
        self.assertEqual(refs[0]['currency'], 'SYP')
        self.assertEqual(Decimal(refs[0]['amount_due_original']), Decimal('150000'))
        self.assertEqual(Decimal(refs[0]['amount_due']), expected_base)
        self.assertEqual(Decimal(res.data['debt']), expected_base)

    def test_syp_credit_payment_clears_original_and_base_debt(self):
        sale = create_sale(
            self.store,
            self.user,
            [{
                'product_id': self.product.id,
                'quantity': 1,
                'unit_price': Decimal('10'),
                'unit_price_pay': Decimal('150000'),
            }],
            customer=self.customer,
            currency='SYP',
            display_exchange_rate=Decimal('15000'),
            payments=[],
            amount_paid=Decimal('0'),
            payment_method='partial',
        )
        record_sale_payment(sale, Decimal('150000'), self.user)
        self.customer.refresh_from_db()
        self.assertEqual(self.customer.debt, Decimal('0'))
        res = self.client.get(f'/api/customers/{self.customer.id}/')
        self.assertEqual(res.data['debt_references'], [])
