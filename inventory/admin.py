"""Django admin registrations, for superuser maintenance only.

Stock levels stay read-only here too: quantities change only through
inventory.services.record_movement, so the ledger always matches the balance.
"""
from django.contrib import admin

from .models import Category, Product, StockMovement, Supplier

admin.site.site_header = "Inventory Management System"
admin.site.site_title = "IMS admin"


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    search_fields = ["name"]


@admin.register(Supplier)
class SupplierAdmin(admin.ModelAdmin):
    list_display = ["name", "contact_person", "phone", "email"]
    search_fields = ["name", "contact_person"]


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ["sku", "name", "category", "quantity_on_hand", "reorder_level", "is_active"]
    list_filter = ["category", "is_active"]
    search_fields = ["sku", "name"]
    readonly_fields = ["quantity_on_hand", "created_at", "updated_at"]


@admin.register(StockMovement)
class StockMovementAdmin(admin.ModelAdmin):
    list_display = ["created_at", "product", "movement_type", "quantity", "balance_after", "recorded_by"]
    list_filter = ["movement_type"]
    search_fields = ["product__sku", "product__name", "reference"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
