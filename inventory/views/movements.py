from django.contrib import messages
from django.shortcuts import redirect
from django.views.generic import FormView, ListView

from accounts.permissions import RoleRequiredMixin
from accounts.roles import EVERYONE

from ..forms import MovementFilterForm, StockMovementForm
from ..models import MovementType
from ..selectors import search_movements
from ..services import StockError, record_movement


class MovementListView(RoleRequiredMixin, ListView):
    allowed_roles = EVERYONE
    template_name = "inventory/movement_list.html"
    context_object_name = "movements"
    paginate_by = 25

    def get_queryset(self):
        self.filter_form = MovementFilterForm(self.request.GET or None)
        filters = self.filter_form.cleaned_data if self.filter_form.is_valid() else {}
        return search_movements(**filters)

    def get_context_data(self, **kwargs):
        return super().get_context_data(filter_form=self.filter_form, **kwargs)


class MovementCreateView(RoleRequiredMixin, FormView):
    allowed_roles = EVERYONE
    form_class = StockMovementForm
    template_name = "inventory/movement_form.html"

    def get_initial(self):
        """Allow links such as ?product=12&type=OUT to pre-fill the form."""
        initial = super().get_initial()
        if product_id := self.request.GET.get("product"):
            initial["product"] = product_id
        if self.request.GET.get("type") in MovementType.values:
            initial["movement_type"] = self.request.GET["type"]
        return initial

    def form_valid(self, form):
        data = form.cleaned_data
        try:
            movement = record_movement(
                product=data["product"],
                movement_type=data["movement_type"],
                quantity=data["quantity"],
                user=self.request.user,
                reference=data["reference"],
                remarks=data["remarks"],
            )
        except StockError as exc:
            form.add_error(None, exc)  # the error dict maps each message to its field
            return self.form_invalid(form)

        product = movement.product
        messages.success(
            self.request,
            f"{movement.get_movement_type_display()} recorded for {product.name}. "
            f"New balance: {movement.balance_after} {product.unit}.",
        )
        return redirect(product)
