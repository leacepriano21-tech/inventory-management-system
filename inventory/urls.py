from django.urls import path

from .views import catalog, dashboard, movements, reports

app_name = "inventory"

urlpatterns = [
    path("", dashboard.DashboardView.as_view(), name="dashboard"),
    # Products
    path("products/", catalog.ProductListView.as_view(), name="product_list"),
    path("products/new/", catalog.ProductCreateView.as_view(), name="product_create"),
    path("products/<int:pk>/", catalog.ProductDetailView.as_view(), name="product_detail"),
    path("products/<int:pk>/edit/", catalog.ProductUpdateView.as_view(), name="product_update"),
    path("products/<int:pk>/delete/", catalog.ProductDeleteView.as_view(), name="product_delete"),
    # Categories
    path("categories/", catalog.CategoryListView.as_view(), name="category_list"),
    path("categories/new/", catalog.CategoryCreateView.as_view(), name="category_create"),
    path("categories/<int:pk>/edit/", catalog.CategoryUpdateView.as_view(), name="category_update"),
    path("categories/<int:pk>/delete/", catalog.CategoryDeleteView.as_view(), name="category_delete"),
    # Suppliers
    path("suppliers/", catalog.SupplierListView.as_view(), name="supplier_list"),
    path("suppliers/new/", catalog.SupplierCreateView.as_view(), name="supplier_create"),
    path("suppliers/<int:pk>/edit/", catalog.SupplierUpdateView.as_view(), name="supplier_update"),
    path("suppliers/<int:pk>/delete/", catalog.SupplierDeleteView.as_view(), name="supplier_delete"),
    # Stock movements
    path("movements/", movements.MovementListView.as_view(), name="movement_list"),
    path("movements/new/", movements.MovementCreateView.as_view(), name="movement_create"),
    # Reports (add ?export=csv for a CSV download)
    path("reports/valuation/", reports.ValuationReportView.as_view(), name="report_valuation"),
    path("reports/low-stock/", reports.LowStockReportView.as_view(), name="report_low_stock"),
    path("reports/movements/", reports.MovementReportView.as_view(), name="report_movements"),
]
