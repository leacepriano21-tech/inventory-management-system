from datetime import date

from django.test import TestCase

from core.testing import make_product
from inventory.forms import MovementFilterForm, ProductForm, StockMovementForm
from inventory.models import MAX_MOVEMENT_QUANTITY, Category, MovementType, Product


class ProductFormTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.category = Category.objects.create(name="Hand Tools")

    def form_data(self, **overrides):
        data = {
            "sku": "tls-100",
            "name": "Claw Hammer 16 oz",
            "category": self.category.pk,
            "supplier": "",
            "unit": "pcs",
            "unit_cost": "185.00",
            "selling_price": "260.00",
            "reorder_level": "5",
            "is_active": "on",
        }
        data.update(overrides)
        return data

    def test_valid_form_creates_product_with_normalised_sku_and_zero_stock(self):
        form = ProductForm(data=self.form_data())
        self.assertTrue(form.is_valid(), form.errors)

        product = form.save()
        self.assertEqual(product.sku, "TLS-100")
        self.assertEqual(product.quantity_on_hand, 0)

    def test_sku_must_be_unique_regardless_of_case(self):
        make_product(sku="TLS-100", category=self.category)

        form = ProductForm(data=self.form_data(sku="tls-100"))
        self.assertFalse(form.is_valid())
        self.assertIn("sku", form.errors)

    def test_sku_rejects_spaces_and_symbols(self):
        form = ProductForm(data=self.form_data(sku="TLS 100!"))
        self.assertFalse(form.is_valid())
        self.assertIn("sku", form.errors)

    def test_selling_price_cannot_be_below_unit_cost(self):
        form = ProductForm(data=self.form_data(unit_cost="100.00", selling_price="99.99"))
        self.assertFalse(form.is_valid())
        self.assertIn("selling_price", form.errors)

    def test_negative_prices_are_rejected(self):
        form = ProductForm(data=self.form_data(unit_cost="-1.00"))
        self.assertFalse(form.is_valid())
        self.assertIn("unit_cost", form.errors)

    def test_required_fields(self):
        form = ProductForm(data={})
        self.assertFalse(form.is_valid())
        for field in ("sku", "name", "category", "unit_cost", "selling_price"):
            self.assertIn(field, form.errors)

    def test_quantity_on_hand_cannot_be_set_through_the_form(self):
        form = ProductForm(data=self.form_data(quantity_on_hand="999"))
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.save().quantity_on_hand, 0)

    def test_editing_a_product_never_overwrites_its_stock(self):
        product = make_product(sku="TLS-100", category=self.category, quantity=10)
        form = ProductForm(data=self.form_data(name="Renamed"), instance=product)
        self.assertTrue(form.is_valid(), form.errors)

        # Simulate a stock movement saved after the edit form was loaded.
        Product.objects.filter(pk=product.pk).update(quantity_on_hand=4)
        form.save()

        product.refresh_from_db()
        self.assertEqual(product.name, "Renamed")
        self.assertEqual(product.quantity_on_hand, 4)

    def test_invalid_fields_get_bootstrap_error_class(self):
        form = ProductForm(data=self.form_data(sku=""))
        form.is_valid()
        self.assertIn("is-invalid", form.fields["sku"].widget.attrs["class"])
        self.assertNotIn("is-invalid", form.fields["name"].widget.attrs["class"])


class StockMovementFormTests(TestCase):
    def test_quantity_above_the_cap_is_rejected(self):
        product = make_product(quantity=5)
        data = {"product": product.pk, "movement_type": MovementType.STOCK_IN}

        self.assertTrue(StockMovementForm(data={**data, "quantity": MAX_MOVEMENT_QUANTITY}).is_valid())
        for quantity in (MAX_MOVEMENT_QUANTITY + 1, 10**20):
            with self.subTest(quantity=quantity):
                form = StockMovementForm(data={**data, "quantity": quantity})
                self.assertFalse(form.is_valid())
                self.assertIn("quantity", form.errors)


class MovementFilterFormTests(TestCase):
    def test_end_date_must_not_be_before_start_date(self):
        form = MovementFilterForm(data={"start": "2026-03-10", "end": "2026-03-01"})
        self.assertFalse(form.is_valid())
        self.assertIn("end", form.errors)

    def test_all_filters_are_optional(self):
        form = MovementFilterForm(data={})
        self.assertTrue(form.is_valid())

    def test_valid_range(self):
        form = MovementFilterForm(data={"start": "2026-03-01", "end": "2026-03-10"})
        self.assertTrue(form.is_valid())
        self.assertEqual(form.cleaned_data["start"], date(2026, 3, 1))
