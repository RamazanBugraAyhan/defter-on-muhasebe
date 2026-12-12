from django.contrib import admin
from django.urls import include, path

admin.site.site_header = "Defter - Sistem Yönetimi"

urlpatterns = [
    path("yonetim/", admin.site.urls),
    path("hesap/", include("accounts.urls")),
    path("cariler/", include("contacts.urls")),
    path("urunler/", include("products.urls")),
    path("faturalar/", include("invoices.urls")),
    path("finans/", include("finance.urls")),
    path("", include("core.urls")),
    path("", include("reports.urls")),
]
