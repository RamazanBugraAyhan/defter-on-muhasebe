from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("giris/", views.SecureLoginView.as_view(), name="login"),
    path("kayit/", views.register, name="register"),
    path("cikis/", views.logout_view, name="logout"),
    path("oturum/uzat/", views.session_keepalive, name="keepalive"),
    path("sifre/", views.SecurePasswordChangeView.as_view(), name="password_change"),
]
