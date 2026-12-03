from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    # The Django admin is a maintenance tool for superusers; the app UI is everything else.
    path("admin/", admin.site.urls),
    path("accounts/", include("accounts.urls")),
    path("", include("inventory.urls")),
]
