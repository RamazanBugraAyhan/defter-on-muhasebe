from django.urls import path

from . import views

app_name = "contacts"

urlpatterns = [
    path("", views.contact_list, name="list"),
    path("yeni/", views.contact_create, name="create"),
    path("disa-aktar/", views.contact_export, name="export"),
    path("<int:pk>/", views.contact_detail, name="detail"),
    path("<int:pk>/yazdir/", views.contact_print, name="print"),
    path("<int:pk>/duzenle/", views.contact_edit, name="edit"),
    path("<int:pk>/sil/", views.contact_delete, name="delete"),
]
