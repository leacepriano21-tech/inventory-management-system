import codecs
import csv
import io
from datetime import timedelta
from decimal import Decimal
from unittest import mock

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.roles import MANAGER, STAFF
from core.testing import make_product, make_user
from inventory.models import Category, MovementType, StockMovement
from inventory.selectors import valuation_by_category
from inventory.services import record_movement
from inventory.views.reports import MovementReportView, csv_safe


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
        self.assertTrue(response.content.startswith(codecs.BOM_UTF8), "Excel needs the BOM to read UTF-8")
        return list(csv.reader(io.StringIO(response.content.decode("utf-8-sig"))))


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

    def test_only_an_end_date_shows_the_30_days_up_to_it(self):
        old = record_movement(product=self.bond, movement_type=MovementType.STOCK_IN, quantity=4, user=self.manager)
        StockMovement.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=60))
        end = timezone.localdate() - timedelta(days=50)

        response = self.client.get(reverse("inventory:report_movements"), {"end": end.isoformat()})

        self.assertEqual((response.context["start"], response.context["end"]), (end - timedelta(days=29), end))
        self.assertEqual([movement.pk for movement in response.context["movements"]], [old.pk])

    def test_invalid_range_shows_the_error_and_no_movements(self):
        response = self.client.get(reverse("inventory:report_movements"), {"start": "2026-03-10", "end": "2026-03-01"})

        self.assertEqual(response.status_code, 200)
        self.assertIn("end", response.context["form"].errors)
        self.assertEqual(list(response.context["movements"]), [])
        self.assertEqual(response.context["totals"], {"units_in": 0, "units_out": 0})

    def test_invalid_range_is_not_exported(self):
        response = self.client.get(
            reverse("inventory:report_movements"), {"export": "csv", "start": "2026-03-10", "end": "2026-03-01"}
        )
        self.assertEqual(response.status_code, 400)
        self.assertTrue(response["Content-Type"].startswith("text/html"))
        self.assertContains(response, "The end date must be on or after the start date.", status_code=400)

    def test_page_is_paginated_but_the_csv_has_every_row(self):
        with mock.patch.object(MovementReportView, "paginate_by", 1):
            first = self.client.get(reverse("inventory:report_movements"))
            second = self.client.get(reverse("inventory:report_movements"), {"page": 2})
            rows = self.get_csv("inventory:report_movements", page=2)

        self.assertEqual(first.context["page_obj"].paginator.count, 2)
        self.assertEqual(len(first.context["movements"]), 1)
        self.assertNotEqual(first.context["movements"][0].pk, second.context["movements"][0].pk)
        self.assertContains(first, "?page=2")
        self.assertEqual(len(rows), 3)  # header and both movements


class CsvExportTests(ReportTestCase):
    def test_non_ascii_text_is_exported_with_a_byte_order_mark(self):
        make_product(sku="SCH-010", name="Piña Cloth Notebook", category=self.paper, quantity=1)
        rows = self.get_csv("inventory:report_low_stock")  # checks the BOM
        self.assertIn("Piña Cloth Notebook", [row[1] for row in rows])

    def test_cells_that_look_like_formulas_are_exported_as_text(self):
        record_movement(
            product=self.bond, movement_type=MovementType.STOCK_OUT, quantity=3, user=self.manager,
            reference='=HYPERLINK("http://evil.example","Invoice")', remarks="@SUM(A1:A9)",
        )
        today = timezone.localdate().isoformat()
        rows = self.get_csv("inventory:report_movements", start=today, end=today)

        stock_out = next(row for row in rows if row[3] == "Stock out")
        self.assertEqual(stock_out[6], '\'=HYPERLINK("http://evil.example","Invoice")')
        self.assertEqual(stock_out[8], "'@SUM(A1:A9)")
        self.assertEqual(stock_out[4], "-3")  # numbers are not text and stay as they are

    def test_every_formula_prefix_is_escaped(self):
        for value in ("=1+1", "+1", "-1", "@A1", "\t=1", "\r=1"):
            with self.subTest(value=value):
                self.assertEqual(csv_safe(value), "'" + value)
        for value in ("Bond Paper", "PAP-001", "", 5, -5):
            with self.subTest(value=value):
                self.assertEqual(csv_safe(value), value)


class ReportAccessTests(ReportTestCase):
    def test_staff_cannot_export_csv(self):
        self.client.force_login(make_user("clerk", role=STAFF))
        for url_name in ("inventory:report_valuation", "inventory:report_low_stock", "inventory:report_movements"):
            with self.subTest(url_name=url_name):
                response = self.client.get(reverse(url_name), {"export": "csv"})
                self.assertEqual(response.status_code, 403)
