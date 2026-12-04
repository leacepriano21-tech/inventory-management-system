from django.test import TestCase
from django.urls import reverse

from accounts.roles import MANAGER, STAFF
from core.testing import make_product, make_user
from inventory.models import Category, MovementType, Product, StockMovement
from inventory.services import record_movement


class ProductListTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = make_user("clerk", role=STAFF)
        cls.paper = Category.objects.create(name="Paper")
        cls.tools = Category.objects.create(name="Tools")
        make_product(sku="PAP-001", name="Bond Paper A4", category=cls.paper, quantity=50, reorder_level=10)
        make_product(sku="PAP-002", name="Pad Paper", category=cls.paper, quantity=3, reorder_level=10)
        make_product(sku="TLS-001", name="Claw Hammer", category=cls.tools, quantity=0, reorder_level=2)

    def setUp(self):
        self.client.force_login(self.user)

    def skus(self, **params):
        response = self.client.get(reverse("inventory:product_list"), params)
        self.assertEqual(response.status_code, 200)
        return sorted(product.sku for product in response.context["products"])

    def test_lists_all_products(self):
        self.assertEqual(self.skus(), ["PAP-001", "PAP-002", "TLS-001"])

    def test_search_by_name_or_sku(self):
        self.assertEqual(self.skus(q="hammer"), ["TLS-001"])
        self.assertEqual(self.skus(q="pap-00"), ["PAP-001", "PAP-002"])

    def test_filter_by_category(self):
        self.assertEqual(self.skus(category=self.tools.pk), ["TLS-001"])

    def test_filter_by_stock_status(self):
        self.assertEqual(self.skus(status="in"), ["PAP-001"])
        self.assertEqual(self.skus(status="low"), ["PAP-002"])
        self.assertEqual(self.skus(status="out"), ["TLS-001"])

    def test_pagination(self):
        for number in range(20):
            make_product(sku=f"BULK-{number:03d}", name=f"Bulk item {number}", category=self.paper)
        first_page = self.client.get(reverse("inventory:product_list"))
        second_page = self.client.get(reverse("inventory:product_list"), {"page": 2})

        self.assertTrue(first_page.context["is_paginated"])
        self.assertEqual(len(first_page.context["products"]), 15)
        self.assertEqual(len(second_page.context["products"]), 8)

    def test_products_with_the_same_name_are_neither_repeated_nor_skipped_across_pages(self):
        for number in range(20):
            make_product(sku=f"DUP-{number:03d}", name="Same Name", category=self.paper)
        pages = [self.client.get(reverse("inventory:product_list"), {"page": page}) for page in (1, 2)]

        listed = [product.sku for page in pages for product in page.context["products"]]
        self.assertEqual(len(listed), 23)
        self.assertEqual(len(set(listed)), 23)
        # Names are not unique, so the primary key must break ties for LIMIT/OFFSET to be stable.
        self.assertIn('"inventory_product"."id" ASC', str(pages[0].context["products"].query))


class ProductCrudTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.manager = make_user("manager", role=MANAGER)
        cls.category = Category.objects.create(name="Paper")

    def setUp(self):
        self.client.force_login(self.manager)

    def test_manager_can_create_product(self):
        response = self.client.post(
            reverse("inventory:product_create"),
            {
                "sku": "pap-010",
                "name": "Yellow Pad",
                "category": self.category.pk,
                "unit": "pack",
                "unit_cost": "35.00",
                "selling_price": "48.00",
                "reorder_level": "10",
                "is_active": "on",
            },
        )
        product = Product.objects.get(sku="PAP-010")
        self.assertRedirects(response, product.get_absolute_url())

    def test_product_with_history_cannot_be_deleted(self):
        product = make_product(quantity=0, category=self.category)
        record_movement(product=product, movement_type=MovementType.STOCK_IN, quantity=5, user=self.manager)

        response = self.client.post(reverse("inventory:product_delete", args=[product.pk]), follow=True)

        self.assertTrue(Product.objects.filter(pk=product.pk).exists())
        self.assertContains(response, "cannot be deleted")

    def test_product_without_history_can_be_deleted(self):
        product = make_product(category=self.category)
        self.client.post(reverse("inventory:product_delete", args=[product.pk]))
        self.assertFalse(Product.objects.filter(pk=product.pk).exists())

    def test_category_in_use_cannot_be_deleted(self):
        make_product(category=self.category)
        response = self.client.post(reverse("inventory:category_delete", args=[self.category.pk]), follow=True)

        self.assertTrue(Category.objects.filter(pk=self.category.pk).exists())
        self.assertContains(response, "still has products")


class MovementCreateViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.staff = make_user("clerk", role=STAFF)

    def setUp(self):
        self.client.force_login(self.staff)
        self.product = make_product(quantity=5)
        self.url = reverse("inventory:movement_create")

    def post(self, movement_type, quantity):
        return self.client.post(
            self.url,
            {"product": self.product.pk, "movement_type": movement_type, "quantity": quantity, "reference": "SI-1"},
        )

    def test_staff_can_record_stock_out(self):
        response = self.post(MovementType.STOCK_OUT, 2)

        self.assertRedirects(response, self.product.get_absolute_url())
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity_on_hand, 3)
        self.assertEqual(StockMovement.objects.get().recorded_by, self.staff)

    def test_overselling_shows_a_form_error_and_changes_nothing(self):
        response = self.post(MovementType.STOCK_OUT, 6)

        self.assertEqual(response.status_code, 200)
        self.assertIn("Not enough stock", response.context["form"].errors["quantity"][0])
        self.assertContains(response, "Not enough stock")
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity_on_hand, 5)
        self.assertFalse(StockMovement.objects.exists())

    def test_huge_quantity_is_a_form_error_not_a_server_error(self):
        response = self.post(MovementType.STOCK_IN, 10**20)

        self.assertEqual(response.status_code, 200)
        self.assertIn("quantity", response.context["form"].errors)
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity_on_hand, 5)
        self.assertFalse(StockMovement.objects.exists())

    def test_form_can_be_prefilled_from_the_query_string(self):
        response = self.client.get(self.url, {"product": self.product.pk, "type": "OUT"})
        form = response.context["form"]
        self.assertEqual(form.initial, {"product": str(self.product.pk), "movement_type": "OUT"})


class MovementListTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = make_user("clerk", role=STAFF)
        cls.pens = make_product(sku="WRT-001", name="Pens")
        cls.paper = make_product(sku="PAP-001", name="Paper")
        record_movement(product=cls.pens, movement_type=MovementType.STOCK_IN, quantity=10, user=cls.user)
        record_movement(product=cls.pens, movement_type=MovementType.STOCK_OUT, quantity=3, user=cls.user)
        record_movement(product=cls.paper, movement_type=MovementType.STOCK_IN, quantity=7, user=cls.user)

    def setUp(self):
        self.client.force_login(self.user)

    def movements(self, **params):
        response = self.client.get(reverse("inventory:movement_list"), params)
        self.assertEqual(response.status_code, 200)
        return list(response.context["movements"])

    def test_filter_by_product_and_type(self):
        self.assertEqual(len(self.movements(product=self.pens.pk)), 2)
        self.assertEqual(len(self.movements(movement_type="IN")), 2)
        self.assertEqual(len(self.movements(product=self.pens.pk, movement_type="OUT")), 1)

    def test_filter_by_date_range(self):
        self.assertEqual(len(self.movements(start="2000-01-01", end="2000-01-31")), 0)
        self.assertEqual(len(self.movements(start="2000-01-01")), 3)


class DashboardTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.manager = make_user("manager", role=MANAGER)
        cls.staff = make_user("clerk", role=STAFF)
        product = make_product(quantity=0, unit_cost="20.00", selling_price="30.00", reorder_level=5)
        record_movement(product=product, movement_type=MovementType.STOCK_IN, quantity=12, user=cls.manager)
        record_movement(product=product, movement_type=MovementType.STOCK_OUT, quantity=9, user=cls.staff)

    def test_dashboard_shows_summary_and_chart_data(self):
        self.client.force_login(self.manager)
        response = self.client.get(reverse("inventory:dashboard"))

        summary = response.context["summary"]
        self.assertEqual(summary["product_count"], 1)
        self.assertEqual(summary["total_units"], 3)
        self.assertEqual(summary["total_value"], 60)
        self.assertEqual(summary["low_stock_count"], 1)

        chart = response.context["chart_data"]
        self.assertEqual(len(chart["labels"]), 7)
        self.assertEqual(chart["stock_in"][-1], 12)
        self.assertEqual(chart["stock_out"][-1], 9)
        self.assertContains(response, 'id="movement-chart-data"')
        self.assertContains(response, "₱60.00")

    def test_stock_value_card_is_hidden_from_staff(self):
        self.client.force_login(self.staff)
        response = self.client.get(reverse("inventory:dashboard"))
        self.assertNotContains(response, "Stock value")
        self.assertNotIn("total_value", response.context["summary"])  # not even computed for Staff
        self.assertContains(response, "Record movement")

    def test_unit_cost_is_shown_to_managers_only(self):
        product = Product.objects.get()
        for user, visible in ((self.manager, True), (self.staff, False)):
            self.client.force_login(user)
            for url in (reverse("inventory:product_list"), product.get_absolute_url()):
                with self.subTest(role=user.username, url=url):
                    page = self.client.get(url).content.decode()
                    self.assertEqual("Unit cost" in page, visible)
                    self.assertEqual("₱20.00" in page, visible)  # the unit cost itself
                    self.assertIn("₱30.00", page)  # the selling price stays visible to everyone
