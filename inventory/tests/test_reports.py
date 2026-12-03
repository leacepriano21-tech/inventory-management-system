import csv
import io
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.roles import MANAGER, STAFF
from core.testing import make_product, make_user
from inventory.models import Category, MovementType
from inventory.selectors import valuation_by_category
from inventory.services import record_movement


class ReportTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.manager = make_user("manager", role=MANAGER)
        cls.paper = Category.objects.create(name="Paper")
        cls.tools = Category.objects.create(name="Tools")
        cls.bond = make_product(sku="PAP-001", name="Bond Paper", category=cls.paper, unit_cost="200.00",
                                selling_price="250.00", reorder_level=5)
        cls.hammer = make_product(sku="TLS-001", name="Hammer", category=cls.tools, unit_cost="150.50",
                                  selling_price="200.00", reorder_level=5)
        make_product(sku="OLD-001", name="Retired item", category=cls.tools, quantity=100, is_active=False)
        record_movement(product=cls.bond, movement_type=MovementType.STOCK_IN, quantity=10, user=cls.manager)
        record_movement(product=cls.hammer, movement_type=MovementType.STOCK_IN, quantity=2, user=cls.manager)

    def setUp(self):
        self.client.force_login(self.manager)

    def get_csv(self, url_name, **params):
        response = self.client.get(reverse(url_name), {"export": "csv", **params})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response["Content-Type"].startswith("text/csv"))
        self.assertIn("attachment;", response["Content-Disposition"])
        return list(csv.reader(io.StringIO(response.content.decode("utf-8"))))


class ValuationReportTests(ReportTestCase):
    def test_valuation_counts_active_products_only(self):
        rows = {row.name: row for row in valuation_by_category()}

        self.assertEqual(rows["Paper"].total_value, Decimal("2000.00"))
        self.assertEqual(rows["Tools"].total_value, Decimal("301.00"))
        self.assertEqual(rows["Tools"].product_count, 1)
        self.assertEqual(rows["Tools"].total_units, 2)

    def test_page_shows_grand_total(self):
        response = self.client.get(reverse("inventory:report_valuation"))
        self.assertEqual(response.context["total_value"], Decimal("2301.00"))
        self.assertContains(response, "₱2,301.00")

    def test_csv_export(self):
        rows = self.get_csv("inventory:report_valuation")
        self.assertEqual(rows[0], ["Category", "Active products", "Units on hand", "Stock value (PHP)"])
        self.assertEqual(rows[1], ["Paper", "1", "10", "2000.00"])
        self.assertEqual(rows[2], ["Tools", "1", "2", "301.00"])


class LowStockReportTests(ReportTestCase):
    def test_csv_export_lists_products_at_or_below_reorder_level(self):
        rows = self.get_csv("inventory:report_low_stock")
        self.assertEqual(
            rows[0], ["SKU", "Product", "Category", "Supplier", "Unit", "On hand", "Reorder level", "Status"]
        )
        self.assertEqual([row[0] for row in rows[1:]], ["TLS-001"])
        self.assertEqual(rows[1][-1], "Low stock")


class MovementReportTests(ReportTestCase):
    def test_csv_export_for_date_range(self):
        today = timezone.localdate().isoformat()
        rows = self.get_csv("inventory:report_movements", start=today, end=today)

        self.assertEqual(rows[0][:5], ["Date", "SKU", "Product", "Type", "Quantity"])
        self.assertEqual(len(rows), 3)
        self.assertEqual({row[1] for row in rows[1:]}, {"PAP-001", "TLS-001"})

    def test_range_without_movements_is_empty(self):
        rows = self.get_csv("inventory:report_movements", start="2000-01-01", end="2000-01-31")
        self.assertEqual(len(rows), 1)  # header only

    def test_page_totals(self):
        response = self.client.get(reverse("inventory:report_movements"))
        self.assertEqual(response.context["totals"], {"units_in": 12, "units_out": 0})


class ReportAccessTests(ReportTestCase):
    def test_staff_cannot_export_csv(self):
        self.client.force_login(make_user("clerk", role=STAFF))
        for url_name in ("inventory:report_valuation", "inventory:report_low_stock", "inventory:report_movements"):
            with self.subTest(url_name=url_name):
                response = self.client.get(reverse(url_name), {"export": "csv"})
                self.assertEqual(response.status_code, 403)
