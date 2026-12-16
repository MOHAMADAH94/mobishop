from decimal import Decimal

from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from labels.defaults import ensure_store_label_defaults
from labels.models import LabelPrintSettings, LabelTemplate
from labels.services import calculate_batch_totals, expand_label_jobs
from labels.pdf import format_label_price
from labels.sizing import align_size_to_orientation, normalize_size
from products.barcode_validation import (
    ean13_check_digit,
    is_valid_ean13,
    validate_barcode_value,
)
from products.barcode_service import generate_unique_barcode
from products.models import Product
from stores.models import Role, Store, StoreMembership

User = get_user_model()


def _make_store(username, store_name, *, labels_enabled=True):
    user = User.objects.create_user(username=username, password='Test1234!')
    store = Store.objects.create(
        name=store_name,
        owner=user,
        label_printing_enabled=labels_enabled,
    )
    owner_role, _ = Role.objects.get_or_create(code=Role.Code.OWNER, defaults={'name': 'مالك'})
    StoreMembership.objects.get_or_create(
        store=store, user=user, defaults={'role': owner_role, 'is_active': True},
    )
    return user, store


class BarcodeValidationTests(APITestCase):
    def test_ean13_check_digit(self):
        # Well-known valid EAN-13 (example)
        body = '590123412345'
        check = ean13_check_digit(body)
        self.assertTrue(is_valid_ean13(body + check))
        self.assertFalse(is_valid_ean13(body + str((int(check) + 1) % 10)))

    def test_validate_rejects_bad_ean13(self):
        with self.assertRaises(ValueError):
            validate_barcode_value('5901234123450')  # check digit should be 7

    def test_generate_preserves_existing_barcode(self):
        user, store = _make_store('b1', 'B1')
        p = Product.objects.create(
            store=store, name='P', barcode='OLDCODE123', sell_price=Decimal('10'),
        )
        # regenerate would replace — API path only generates when empty; service assigns
        code = generate_unique_barcode(store)
        self.assertNotEqual(code, '')
        p.refresh_from_db()
        self.assertEqual(p.barcode, 'OLDCODE123')


class LabelsAPITests(APITestCase):
    def setUp(self):
        self.user, self.store = _make_store('owner_l', 'Label Store', labels_enabled=True)
        self.other, self.other_store = _make_store('owner_o', 'Other', labels_enabled=True)
        self.client = APIClient()
        self.p1 = Product.objects.create(
            store=self.store, name='Phone A', barcode='111111111111',
            sell_price=Decimal('100'), imei='356938035643809',
        )
        self.p2 = Product.objects.create(
            store=self.store, name='Case B', barcode='222222222222',
            sell_price=Decimal('20'),
        )

    def _auth(self, user, store):
        self.client.force_authenticate(user=user)
        self.client.credentials(HTTP_X_STORE_ID=str(store.id))

    def test_feature_disabled(self):
        user, store = _make_store('off', 'Off', labels_enabled=False)
        self._auth(user, store)
        res = self.client.get('/api/labels/templates/')
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

    def test_defaults_seeded_and_tenant_isolation(self):
        self._auth(self.user, self.store)
        res = self.client.get('/api/labels/templates/')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        data = res.data if isinstance(res.data, list) else res.data.get('results', res.data)
        self.assertGreaterEqual(len(data), 4)
        ids = {t['id'] for t in data}

        self._auth(self.other, self.other_store)
        res2 = self.client.get('/api/labels/templates/')
        data2 = res2.data if isinstance(res2.data, list) else res2.data.get('results', res2.data)
        other_ids = {t['id'] for t in data2}
        self.assertTrue(ids.isdisjoint(other_ids))

    def test_batch_quantity_expansion(self):
        jobs = expand_label_jobs(
            self.store,
            [
                {'product_id': self.p1.id, 'quantity': 5},
                {'product_id': self.p2.id, 'quantity': 2},
            ],
        )
        self.assertEqual(len(jobs), 7)
        totals = calculate_batch_totals([
            {'product_id': self.p1.id, 'quantity': 5},
            {'product_id': self.p2.id, 'quantity': 2},
        ])
        self.assertEqual(totals['selected_products'], 2)
        self.assertEqual(totals['total_labels'], 7)

    def test_preview_and_pdf(self):
        self._auth(self.user, self.store)
        ensure_store_label_defaults(self.store)
        tpl = LabelTemplate.objects.filter(store=self.store).first()
        payload = {
            'items': [
                {'product_id': self.p1.id, 'quantity': 3},
                {'product_id': self.p2.id, 'quantity': 1},
            ],
            'template_id': tpl.id,
        }
        res = self.client.post('/api/labels/batch/preview/', payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['totals']['total_labels'], 4)
        self.assertEqual(len(res.data['labels']), 4)

        pdf = self.client.post('/api/labels/batch/pdf/', payload, format='json')
        self.assertEqual(pdf.status_code, status.HTTP_200_OK)
        self.assertEqual(pdf['Content-Type'], 'application/pdf')
        self.assertTrue(pdf.content.startswith(b'%PDF'))

    def test_cannot_use_other_store_product(self):
        self._auth(self.user, self.store)
        foreign = Product.objects.create(
            store=self.other_store, name='X', barcode='999', sell_price=1,
        )
        res = self.client.post(
            '/api/labels/batch/preview/',
            {'items': [{'product_id': foreign.id, 'quantity': 2}]},
            format='json',
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(res.data['labels']), 0)

    def test_settings_and_test_print(self):
        self._auth(self.user, self.store)
        res = self.client.get('/api/labels/settings/')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertIn('size_presets', res.data)
        self.assertTrue(res.data['feature_enabled'])

        res = self.client.post('/api/labels/test-print/', {}, format='json')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(res.data['labels']), 1)

    def test_size_kept_as_client_chose(self):
        self.assertEqual(
            normalize_size(Decimal('50'), Decimal('30')),
            (Decimal('50'), Decimal('30')),
        )
        # Optional helper only — not applied automatically on print
        self.assertEqual(
            align_size_to_orientation(Decimal('50'), Decimal('30'), 'portrait'),
            (Decimal('30'), Decimal('50')),
        )

        self._auth(self.user, self.store)
        ensure_store_label_defaults(self.store)
        settings = LabelPrintSettings.objects.get(store=self.store)
        settings.orientation = 'portrait'
        settings.width_mm = Decimal('50')
        settings.height_mm = Decimal('30')
        settings.save(update_fields=['orientation', 'width_mm', 'height_mm', 'updated_at'])

        res = self.client.post(
            '/api/labels/batch/preview/',
            {
                'items': [{'product_id': self.p1.id, 'quantity': 1}],
                'width_mm': '50',
                'height_mm': '30',
            },
            format='json',
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(Decimal(res.data['width_mm']), Decimal('50'))
        self.assertEqual(Decimal(res.data['height_mm']), Decimal('30'))
        self.assertEqual(res.data['orientation'], 'portrait')

        presets = self.client.get('/api/labels/settings/').data.get('size_presets', [])
        labels = {p['label'] for p in presets}
        self.assertIn('50 × 30 mm', labels)
        self.assertIn('60 × 40 mm', labels)
        self.assertTrue(any('عمودي اختياري' in p['label'] for p in presets))

    def test_hide_price_on_preview(self):
        self._auth(self.user, self.store)
        ensure_store_label_defaults(self.store)
        res = self.client.post(
            '/api/labels/batch/preview/',
            {
                'items': [{'product_id': self.p1.id, 'quantity': 1}],
                'show_price': False,
            },
            format='json',
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertNotIn('price', res.data['fields'])

    def test_format_label_price_keeps_currency(self):
        self.assertEqual(format_label_price('5.0000', 'USD'), '$5')
        self.assertEqual(format_label_price('5.5', 'USD'), '$5.5')
        self.assertEqual(format_label_price('10', 'IQD'), 'د.ع10')
        # Must not clip to a single letter like "U"
        self.assertNotEqual(format_label_price('5.0000', 'USD')[-1:], 'U')

    def test_receipt_hybrid_profile_and_rotated_pdf(self):
        self._auth(self.user, self.store)
        ensure_store_label_defaults(self.store)
        settings = LabelPrintSettings.objects.get(store=self.store)
        self.assertEqual(settings.printer_profile, 'receipt_hybrid')

        # Switch away then back to trigger hybrid preset apply
        self.client.patch('/api/labels/settings/', {'printer_profile': 'standard'}, format='json')
        res = self.client.patch(
            '/api/labels/settings/',
            {'printer_profile': 'receipt_hybrid'},
            format='json',
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['printer_profile'], 'receipt_hybrid')
        self.assertEqual(Decimal(res.data['width_mm']), Decimal('40'))
        self.assertEqual(Decimal(res.data['height_mm']), Decimal('30'))
        self.assertEqual(res.data['media_type'], 'gap')
        self.assertEqual(res.data['rotate_deg'], 90)

        pdf = self.client.post(
            '/api/labels/batch/pdf/',
            {
                'items': [{'product_id': self.p1.id, 'quantity': 1}],
                'width_mm': '40',
                'height_mm': '30',
                'rotate_deg': 90,
                'fields': ['name', 'price', 'barcode', 'barcode_text'],
            },
            format='json',
        )
        self.assertEqual(pdf.status_code, status.HTTP_200_OK)
        self.assertTrue(pdf.content.startswith(b'%PDF'))

