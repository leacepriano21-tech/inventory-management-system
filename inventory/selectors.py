"""
Read-side queries for lists, the dashboard and reports.

Keeping them here (rather than in views) makes them easy to test and reuse,
for example by both the HTML report and its CSV export.
Dashboard and report figures cover active products only.
"""
from datetime import date, timedelta
from decimal import Decimal

from django.db.models import Count, DecimalField, ExpressionWrapper, F, Q, Sum, Value
from django.db.models.functions import Coalesce, TruncDate
from django.utils import timezone

from .models import Category, MovementType, Product, StockMovement


def _money() -> DecimalField:
    return DecimalField(max_digits=16, decimal_places=2)


def _sum_money(expression, **extra):
    return Coalesce(Sum(expression, **extra), Value(Decimal("0.00")), output_field=_money())


# --- Products ---------------------------------------------------------------------


def search_products(*, q="", category=None, status=""):
    products = Product.objects.select_related("category", "supplier")
    if q:
        products = products.filter(Q(name__icontains=q) | Q(sku__icontains=q))
    if category:
        products = products.filter(category=category)
    if status:
        products = products.with_status(status)
    return products


def low_stock_products():
    return (
        Product.objects.active()
        .needs_reorder()
        .select_related("category", "supplier")
        .order_by("quantity_on_hand", "name", "pk")
    )


# --- Stock movements --------------------------------------------------------------


def search_movements(*, product=None, movement_type="", start=None, end=None):
    movements = StockMovement.objects.select_related("product", "recorded_by")
    if product:
        movements = movements.filter(product=product)
    if movement_type:
        movements = movements.filter(movement_type=movement_type)
    if start:
        movements = movements.filter(created_at__date__gte=start)
    if end:
        movements = movements.filter(created_at__date__lte=end)
    return movements


def movement_totals(movements) -> dict:
    """Units added and removed by a set of movements (removed is reported as a positive number)."""
    totals = movements.aggregate(
        units_in=Coalesce(Sum("quantity", filter=Q(quantity__gt=0)), 0),
        units_out=Coalesce(Sum("quantity", filter=Q(quantity__lt=0)), 0),
    )
    totals["units_out"] = abs(totals["units_out"])
    return totals


# --- Dashboard --------------------------------------------------------------------


def inventory_summary() -> dict:
    stock_value = ExpressionWrapper(F("quantity_on_hand") * F("unit_cost"), output_field=_money())
    return Product.objects.active().aggregate(
        product_count=Count("id"),
        total_units=Coalesce(Sum("quantity_on_hand"), 0),
        total_value=_sum_money(stock_value),
        low_stock_count=Count("id", filter=Q(quantity_on_hand__lte=F("reorder_level"))),
        out_of_stock_count=Count("id", filter=Q(quantity_on_hand=0)),
    )


def daily_movement_totals(days: int = 7, today: date | None = None) -> dict:
    """Units received and issued per day over the last `days` days (today included), for the chart."""
    today = today or timezone.localdate()
    start = today - timedelta(days=days - 1)
    rows = (
        StockMovement.objects.filter(
            created_at__date__gte=start,
            created_at__date__lte=today,
            movement_type__in=[MovementType.STOCK_IN, MovementType.STOCK_OUT],
        )
        .annotate(day=TruncDate("created_at"))
        .values("day", "movement_type")
        .annotate(units=Sum("quantity"))
        .order_by()
    )
    units = {(row["day"], row["movement_type"]): abs(row["units"]) for row in rows}
    days_in_range = [start + timedelta(days=offset) for offset in range(days)]
    return {
        "labels": [day.strftime("%b %d") for day in days_in_range],
        "stock_in": [units.get((day, MovementType.STOCK_IN), 0) for day in days_in_range],
        "stock_out": [units.get((day, MovementType.STOCK_OUT), 0) for day in days_in_range],
    }


# --- Reports ----------------------------------------------------------------------


def valuation_by_category():
    """One row per category: active product count, units on hand and stock value."""
    active = Q(products__is_active=True)
    line_value = ExpressionWrapper(
        F("products__quantity_on_hand") * F("products__unit_cost"), output_field=_money()
    )
    return Category.objects.annotate(
        product_count=Count("products", filter=active),
        total_units=Coalesce(Sum("products__quantity_on_hand", filter=active), 0),
        total_value=_sum_money(line_value, filter=active),
    ).order_by("-total_value", "name")
