"""Management reports. Each one renders as HTML, or as CSV with ?export=csv."""
import csv
from datetime import timedelta

from django.core.paginator import Paginator
from django.http import HttpResponse
from django.utils import timezone
from django.utils.functional import cached_property
from django.views.generic import TemplateView

from accounts.permissions import RoleRequiredMixin
from accounts.roles import REPORT_VIEWERS

from ..forms import DateRangeForm
from ..selectors import low_stock_products, movement_totals, search_movements, valuation_by_category

# Spreadsheet apps run a cell that starts with one of these as a formula ("CSV injection").
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def csv_safe(value):
    """Prefix text that a spreadsheet would read as a formula with an apostrophe, so it stays text."""
    if isinstance(value, str) and value.startswith(FORMULA_PREFIXES):
        return f"'{value}"
    return value


class ReportView(RoleRequiredMixin, TemplateView):
    """Base report: subclasses provide the rows for both the page and the CSV file."""

    allowed_roles = REPORT_VIEWERS
    csv_filename = "report.csv"
    csv_header: list[str] = []

    def get(self, request, *args, **kwargs):
        if request.GET.get("export") == "csv":
            return self.render_csv()
        return super().get(request, *args, **kwargs)

    def get_csv_rows(self):
        raise NotImplementedError

    def get_csv_filename(self):
        return self.csv_filename

    def render_csv(self):
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="{self.get_csv_filename()}"'
        response.write("\ufeff")  # byte order mark, so Excel reads the file as UTF-8 (ñ, ₱)
        writer = csv.writer(response)
        writer.writerow(self.csv_header)
        writer.writerows([csv_safe(value) for value in row] for row in self.get_csv_rows())
        return response


class ValuationReportView(ReportView):
    template_name = "inventory/reports/valuation.html"
    csv_filename = "inventory-valuation.csv"
    csv_header = ["Category", "Active products", "Units on hand", "Stock value (PHP)"]

    def get_context_data(self, **kwargs):
        rows = list(valuation_by_category())
        return super().get_context_data(
            rows=rows,
            total_units=sum(row.total_units for row in rows),
            total_value=sum(row.total_value for row in rows),
            **kwargs,
        )

    def get_csv_rows(self):
        for row in valuation_by_category():
            yield [row.name, row.product_count, row.total_units, f"{row.total_value:.2f}"]


class LowStockReportView(ReportView):
    template_name = "inventory/reports/low_stock.html"
    csv_filename = "low-stock.csv"
    csv_header = ["SKU", "Product", "Category", "Supplier", "Unit", "On hand", "Reorder level", "Status"]

    def get_context_data(self, **kwargs):
        return super().get_context_data(products=low_stock_products(), **kwargs)

    def get_csv_rows(self):
        for product in low_stock_products():
            yield [
                product.sku,
                product.name,
                product.category.name,
                product.supplier.name if product.supplier else "",
                product.unit,
                product.quantity_on_hand,
                product.reorder_level,
                "Out of stock" if product.quantity_on_hand == 0 else "Low stock",
            ]


class MovementReportView(ReportView):
    """Stock movements within a date range (defaults to the last 30 days)."""

    template_name = "inventory/reports/movements.html"
    csv_header = ["Date", "SKU", "Product", "Type", "Quantity", "Balance after", "Reference", "Recorded by", "Remarks"]
    paginate_by = 50  # the page only; the CSV export has every row

    @cached_property
    def form(self):
        return DateRangeForm(self.request.GET or None)

    @cached_property
    def date_range(self):
        """(start, end), or None when the dates entered are invalid.

        A missing end defaults to today and a missing start to 29 days before the end.
        """
        if self.form.is_bound and not self.form.is_valid():
            return None
        cleaned = self.form.cleaned_data if self.form.is_bound else {}
        end = cleaned.get("end") or timezone.localdate()
        start = cleaned.get("start") or end - timedelta(days=29)
        return start, end

    def get_movements(self):
        if self.date_range is None:
            return search_movements().none()
        start, end = self.date_range
        return search_movements(start=start, end=end)

    def render_csv(self):
        if self.date_range is None:
            # Never export a different range from the one asked for: show the form errors instead.
            return self.render_to_response(self.get_context_data(), status=400)
        return super().render_csv()

    def get_context_data(self, **kwargs):
        movements = self.get_movements()
        start, end = self.date_range or (None, None)
        page_obj = Paginator(movements, self.paginate_by).get_page(self.request.GET.get("page"))
        return super().get_context_data(
            form=self.form,
            start=start,
            end=end,
            movements=page_obj.object_list,
            page_obj=page_obj,
            totals=movement_totals(movements),
            **kwargs,
        )

    def get_csv_filename(self):
        start, end = self.date_range
        return f"stock-movements_{start:%Y-%m-%d}_to_{end:%Y-%m-%d}.csv"

    def get_csv_rows(self):
        for movement in self.get_movements():
            yield [
                timezone.localtime(movement.created_at).strftime("%Y-%m-%d %H:%M"),
                movement.product.sku,
                movement.product.name,
                movement.get_movement_type_display(),
                movement.quantity,
                movement.balance_after,
                movement.reference,
                movement.recorded_by.get_username(),
                movement.remarks,
            ]
