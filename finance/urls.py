from django.urls import path

from . import views

app_name = "finance"

urlpatterns = [
    path("hesaplar/", views.account_list, name="accounts"),
    path("hesaplar/yeni/", views.account_create, name="account_create"),
    path("hesaplar/<int:pk>/duzenle/", views.account_edit, name="account_edit"),
    path("hesaplar/<int:pk>/sil/", views.account_delete, name="account_delete"),
    path("hesaplar/virman/", views.transfer_create, name="transfer"),
    path("hareketler/", views.transaction_list, name="transactions"),
    path("hareketler/yeni/<str:kind>/", views.transaction_create, name="transaction_create"),
    path("hareketler/<int:pk>/sil/", views.transaction_delete, name="transaction_delete"),
    path("kategoriler/", views.category_list, name="categories"),
    path("kategoriler/<int:pk>/sil/", views.category_delete, name="category_delete"),
]
