from django.urls import path

from . import views

app_name = "invoices"

urlpatterns = [
    path("<slug:slug>/", views.invoice_list, name="list"),
    path("<slug:slug>/yeni/", views.invoice_create, name="create"),
    path("<slug:slug>/disa-aktar/", views.invoice_export, name="export"),
    path("belge/<int:pk>/", views.invoice_detail, name="detail"),
    path("belge/<int:pk>/duzenle/", views.invoice_edit, name="edit"),
    path("belge/<int:pk>/yazdir/", views.invoice_print, name="print"),
    path("belge/<int:pk>/odeme/", views.invoice_pay, name="pay"),
    path("belge/<int:pk>/iptal/", views.invoice_cancel, name="cancel"),
    path("belge/<int:pk>/sil/", views.invoice_delete, name="delete"),
    path("belge/<int:pk>/dosya/", views.invoice_file, name="file"),
]
