"""Management reports. Each one renders as HTML, or as CSV with ?export=csv."""
import csv
from datetime import timedelta

from django.http import HttpResponse
from django.utils import timezone
from django.utils.functional import cached_property
from django.views.generic import TemplateView

from accounts.permissions import RoleRequiredMixin
from accounts.roles import REPORT_VIEWERS

from ..forms import DateRangeForm
from ..selectors import low_stock_products, movement_totals, search_movements, valuation_by_category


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
        writer = csv.writer(response)
        writer.writerow(self.csv_header)
        writer.writerows(self.get_csv_rows())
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

    @cached_property
    def form(self):
        return DateRangeForm(self.request.GET or None)

    @cached_property
    def date_range(self):
        today = timezone.localdate()
        cleaned = self.form.cleaned_data if self.form.is_valid() else {}
        return cleaned.get("start") or today - timedelta(days=29), cleaned.get("end") or today

    def get_movements(self):
        start, end = self.date_range
        return search_movements(start=start, end=end)

    def get_context_data(self, **kwargs):
        movements = self.get_movements()
        start, end = self.date_range
        return super().get_context_data(
            form=self.form,
            start=start,
            end=end,
            movements=movements,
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
