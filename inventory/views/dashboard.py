from django.views.generic import TemplateView

from accounts.permissions import RoleRequiredMixin
from accounts.roles import EVERYONE

from ..models import StockMovement
from ..selectors import daily_movement_totals, inventory_summary, low_stock_products


class DashboardView(RoleRequiredMixin, TemplateView):
    allowed_roles = EVERYONE
    template_name = "inventory/dashboard.html"

    def get_context_data(self, **kwargs):
        return super().get_context_data(
            summary=inventory_summary(),
            low_stock=low_stock_products()[:8],
            recent_movements=StockMovement.objects.select_related("product", "recorded_by")[:8],
            chart_data=daily_movement_totals(days=7),
            **kwargs,
        )
