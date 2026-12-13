"""Giriş, kayıt, çıkış ve şifre değiştirme.

Güvenlik: hatalı girişler sayılır (ratelimit.py), her giriş/çıkış işlem kaydına yazılır.
"""
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login, logout
from django.contrib.auth.views import LoginView, PasswordChangeView
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.views.decorators.http import require_POST

from core.audit import client_ip, log_action
from core.models import AuditLog, Company
from core.setup import start_company

from . import ratelimit
from .forms import RegisterForm, SecurePasswordChangeForm


def _target_user(username):
    """Denenen kullanıcı adı gerçek bir hesaba aitse o hesap (kayıt, yöneticinin işlem kayıtlarında görünsün diye).

    Saldırgana hiçbir şey gösterilmez; yalnızca işlem kaydına yazılır.
    """
    if not username:
        return None
    return get_user_model().objects.filter(username=username).first()


class SecureLoginView(LoginView):
    """Django'nun giriş ekranı + kaba kuvvet kilidi + işlem kaydı."""

    template_name = "accounts/login.html"
    redirect_authenticated_user = True

    def post(self, request, *args, **kwargs):
        username = request.POST.get("username", "")
        # 5 hatalı denemeden sonra şifre doğru olsa bile 15 dk giriş yapılamaz
        if ratelimit.is_locked(username, client_ip(request)):
            log_action(request, AuditLog.Action.LOGIN_LOCKED, f"kullanıcı adı: {username}", user=_target_user(username))
            form = self.get_form()
            form.add_error(None, "Çok fazla başarısız deneme. Lütfen 15 dakika sonra tekrar deneyin.")
            return self.render_to_response(self.get_context_data(form=form))
        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        user = form.get_user()
        ratelimit.reset(user.get_username(), client_ip(self.request))
        response = super().form_valid(form)  # oturum kimliği yenilenir
        log_action(self.request, AuditLog.Action.LOGIN, user=user)
        return response

    def form_invalid(self, form):
        username = self.request.POST.get("username", "")
        ratelimit.register_failure(username, client_ip(self.request))
        log_action(self.request, AuditLog.Action.LOGIN_FAILED, f"kullanıcı adı: {username}", user=_target_user(username))
        return super().form_invalid(form)


class SecurePasswordChangeView(PasswordChangeView):
    template_name = "accounts/password_change.html"
    form_class = SecurePasswordChangeForm
    success_url = reverse_lazy("reports:dashboard")

    def form_valid(self, form):
        response = super().form_valid(form)
        log_action(self.request, AuditLog.Action.UPDATE, "şifre değiştirildi")
        messages.success(self.request, "Şifreniz değiştirildi.")
        return response


def register(request):
    if request.user.is_authenticated:
        return redirect("reports:dashboard")
    form = RegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            user = form.save()
            company = Company.objects.create(name=form.cleaned_data["company_name"], email=user.email)
            start_company(company, owner=user)
        login(request, user, backend="django.contrib.auth.backends.ModelBackend")
        request.session["company_id"] = company.pk
        log_action(request, AuditLog.Action.REGISTER, user=user, company=company)
        messages.success(request, "Hesabınız oluşturuldu. Şirket bilgilerinizi Ayarlar'dan tamamlayabilirsiniz.")
        return redirect("reports:dashboard")
    return render(request, "accounts/register.html", {"form": form})


@require_POST
def logout_view(request):
    if request.user.is_authenticated:
        log_action(request, AuditLog.Action.LOGOUT)
    logout(request)
    return redirect("accounts:login")


@require_POST
def session_keepalive(request):
    """'Oturumu uzat' düğmesi. Süre sayacını zaten SessionTimeoutMiddleware sıfırlar."""
    if not request.user.is_authenticated:
        return JsonResponse({"expired": True}, status=401)
    return JsonResponse({"ok": True, "idle_seconds": settings.SESSION_IDLE_MINUTES * 60})
