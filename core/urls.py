from django.urls import path

from . import views

app_name = "core"

urlpatterns = [
    path("sirket/yeni/", views.company_create, name="company_create"),
    path("sirket/ayarlar/", views.company_settings, name="settings"),
    path("sirket/<int:pk>/sec/", views.company_switch, name="switch"),
    path("sirket/kullanicilar/", views.members, name="members"),
    path("sirket/kullanicilar/<int:pk>/rol/", views.member_role, name="member_role"),
    path("sirket/kullanicilar/<int:pk>/cikar/", views.member_remove, name="member_remove"),
    path("sirket/islem-kayitlari/", views.audit_log, name="audit"),
]
