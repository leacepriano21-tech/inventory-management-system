from django import forms

from core.forms import BootstrapFormMixin

from .models import MAX_MOVEMENT_QUANTITY, Category, MovementType, Product, StockStatus, Supplier


def date_input():
    return forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")


class ProductForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Product
        fields = [
            "sku",
            "name",
            "category",
            "supplier",
            "unit",
            "unit_cost",
            "selling_price",
            "reorder_level",
            "quantity_on_hand",
            "is_active",
        ]
        widgets = {
            "unit_cost": forms.NumberInput(attrs={"step": "0.01", "min": "0"}),
            "selling_price": forms.NumberInput(attrs={"step": "0.01", "min": "0"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        quantity = self.fields["quantity_on_hand"]
        quantity.disabled = True  # shown for reference; submitted values are ignored
        quantity.required = False
        quantity.help_text = "Read-only. Record a stock movement to change it."

    def clean_sku(self):
        return self.cleaned_data["sku"].strip().upper()

    def clean(self):
        cleaned_data = super().clean()
        unit_cost = cleaned_data.get("unit_cost")
        selling_price = cleaned_data.get("selling_price")
        if unit_cost is not None and selling_price is not None and selling_price < unit_cost:
            self.add_error("selling_price", "Selling price cannot be lower than the unit cost.")
        return cleaned_data

    def save(self, commit=True):
        product = super().save(commit=False)
        if not commit:
            return product
        if product.pk is None:
            product.save()
        else:
            # Never write quantity_on_hand from this form: a stock movement may have
            # changed it since the form was loaded.
            editable = [name for name in self._meta.fields if name != "quantity_on_hand"]
            product.save(update_fields=[*editable, "updated_at"])
        return product


class CategoryForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Category
        fields = ["name", "description"]


class SupplierForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Supplier
        fields = ["name", "contact_person", "phone", "email", "address"]
        widgets = {"address": forms.Textarea(attrs={"rows": 3})}


class ProductChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, product):
        return f"{product.sku} · {product.name} ({product.quantity_on_hand} {product.unit} on hand)"


class StockMovementForm(BootstrapFormMixin, forms.Form):
    """Input for inventory.services.record_movement, which enforces the stock rules."""

    product = ProductChoiceField(queryset=Product.objects.active().order_by("name"))
    movement_type = forms.ChoiceField(label="Type", choices=MovementType.choices)
    quantity = forms.IntegerField(
        min_value=0,
        max_value=MAX_MOVEMENT_QUANTITY,
        help_text="Units received or issued. For an adjustment, enter the physically counted quantity.",
    )
    reference = forms.CharField(
        max_length=60, required=False, help_text="Delivery receipt, invoice or count sheet number."
    )
    remarks = forms.CharField(
        max_length=255, required=False, widget=forms.Textarea(attrs={"rows": 2})
    )


class ProductFilterForm(BootstrapFormMixin, forms.Form):
    q = forms.CharField(
        label="Search",
        required=False,
        widget=forms.TextInput(attrs={"placeholder": "Search name or SKU", "type": "search"}),
    )
    category = forms.ModelChoiceField(
        queryset=Category.objects.all(), required=False, empty_label="All categories"
    )
    status = forms.ChoiceField(
        label="Stock status",
        required=False,
        choices=[("", "Any status"), *StockStatus.choices],
    )


class DateRangeForm(BootstrapFormMixin, forms.Form):
    start = forms.DateField(label="From", required=False, widget=date_input())
    end = forms.DateField(label="To", required=False, widget=date_input())

    def clean(self):
        cleaned_data = super().clean()
        start, end = cleaned_data.get("start"), cleaned_data.get("end")
        if start and end and end < start:
            self.add_error("end", "The end date must be on or after the start date.")
        return cleaned_data


class MovementFilterForm(DateRangeForm):
    product = forms.ModelChoiceField(
        queryset=Product.objects.order_by("name"), required=False, empty_label="All products"
    )
    movement_type = forms.ChoiceField(
        label="Type", required=False, choices=[("", "All types"), *MovementType.choices]
    )

    field_order = ["product", "movement_type", "start", "end"]
