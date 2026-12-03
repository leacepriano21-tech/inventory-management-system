"""Products, categories and suppliers."""
from django.contrib.messages.views import SuccessMessageMixin
from django.db.models import Count
from django.urls import reverse_lazy
from django.views.generic import CreateView, DeleteView, DetailView, ListView, UpdateView

from accounts.permissions import RoleRequiredMixin
from accounts.roles import CATALOG_MANAGERS, EVERYONE
from core.views import FormPageMixin, ProtectedDeleteMixin

from ..forms import CategoryForm, ProductFilterForm, ProductForm, SupplierForm
from ..models import Category, Product, Supplier
from ..selectors import search_products

# --- Products ---------------------------------------------------------------------


class ProductListView(RoleRequiredMixin, ListView):
    allowed_roles = EVERYONE
    template_name = "inventory/product_list.html"
    context_object_name = "products"
    paginate_by = 15

    def get_queryset(self):
        self.filter_form = ProductFilterForm(self.request.GET or None)
        filters = self.filter_form.cleaned_data if self.filter_form.is_valid() else {}
        return search_products(**filters)

    def get_context_data(self, **kwargs):
        return super().get_context_data(filter_form=self.filter_form, **kwargs)


class ProductDetailView(RoleRequiredMixin, DetailView):
    allowed_roles = EVERYONE
    queryset = Product.objects.select_related("category", "supplier")
    template_name = "inventory/product_detail.html"

    def get_context_data(self, **kwargs):
        movements = self.object.movements.select_related("recorded_by")[:15]
        return super().get_context_data(movements=movements, **kwargs)


class ProductCreateView(RoleRequiredMixin, SuccessMessageMixin, FormPageMixin, CreateView):
    allowed_roles = CATALOG_MANAGERS
    model = Product
    form_class = ProductForm
    success_message = "Product %(name)s was created."
    page_title = "New product"
    cancel_url_name = "inventory:product_list"


class ProductUpdateView(RoleRequiredMixin, SuccessMessageMixin, FormPageMixin, UpdateView):
    allowed_roles = CATALOG_MANAGERS
    model = Product
    form_class = ProductForm
    success_message = "Product %(name)s was updated."
    page_title = "Edit product"
    cancel_url_name = "inventory:product_list"


class ProductDeleteView(RoleRequiredMixin, ProtectedDeleteMixin, DeleteView):
    allowed_roles = CATALOG_MANAGERS
    model = Product
    success_url = reverse_lazy("inventory:product_list")
    protected_message = "{object} has stock movement history and cannot be deleted. Mark it inactive instead."


# --- Categories -------------------------------------------------------------------


class CategoryListView(RoleRequiredMixin, ListView):
    allowed_roles = CATALOG_MANAGERS
    template_name = "inventory/category_list.html"
    context_object_name = "categories"
    paginate_by = 20
    queryset = Category.objects.annotate(product_count=Count("products")).order_by("name")


class CategoryCreateView(RoleRequiredMixin, SuccessMessageMixin, FormPageMixin, CreateView):
    allowed_roles = CATALOG_MANAGERS
    model = Category
    form_class = CategoryForm
    success_url = reverse_lazy("inventory:category_list")
    success_message = "Category %(name)s was created."
    page_title = "New category"
    cancel_url_name = "inventory:category_list"


class CategoryUpdateView(RoleRequiredMixin, SuccessMessageMixin, FormPageMixin, UpdateView):
    allowed_roles = CATALOG_MANAGERS
    model = Category
    form_class = CategoryForm
    success_url = reverse_lazy("inventory:category_list")
    success_message = "Category %(name)s was updated."
    page_title = "Edit category"
    cancel_url_name = "inventory:category_list"


class CategoryDeleteView(RoleRequiredMixin, ProtectedDeleteMixin, DeleteView):
    allowed_roles = CATALOG_MANAGERS
    model = Category
    success_url = reverse_lazy("inventory:category_list")
    protected_message = "{object} still has products. Move or delete them first."


# --- Suppliers --------------------------------------------------------------------


class SupplierListView(RoleRequiredMixin, ListView):
    allowed_roles = CATALOG_MANAGERS
    template_name = "inventory/supplier_list.html"
    context_object_name = "suppliers"
    paginate_by = 20
    queryset = Supplier.objects.annotate(product_count=Count("products")).order_by("name")


class SupplierCreateView(RoleRequiredMixin, SuccessMessageMixin, FormPageMixin, CreateView):
    allowed_roles = CATALOG_MANAGERS
    model = Supplier
    form_class = SupplierForm
    success_url = reverse_lazy("inventory:supplier_list")
    success_message = "Supplier %(name)s was created."
    page_title = "New supplier"
    cancel_url_name = "inventory:supplier_list"


class SupplierUpdateView(RoleRequiredMixin, SuccessMessageMixin, FormPageMixin, UpdateView):
    allowed_roles = CATALOG_MANAGERS
    model = Supplier
    form_class = SupplierForm
    success_url = reverse_lazy("inventory:supplier_list")
    success_message = "Supplier %(name)s was updated."
    page_title = "Edit supplier"
    cancel_url_name = "inventory:supplier_list"


class SupplierDeleteView(RoleRequiredMixin, ProtectedDeleteMixin, DeleteView):
    """Products keep working without a supplier (the link is set to empty)."""

    allowed_roles = CATALOG_MANAGERS
    model = Supplier
    success_url = reverse_lazy("inventory:supplier_list")
