from django.urls import path

from . import views

app_name = "products"

urlpatterns = [
    path("", views.product_list, name="list"),
    path("yeni/", views.product_create, name="create"),
    path("<int:pk>/duzenle/", views.product_edit, name="edit"),
    path("<int:pk>/sil/", views.product_delete, name="delete"),
]
