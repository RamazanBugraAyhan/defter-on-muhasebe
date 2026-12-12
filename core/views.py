from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .audit import log_action
from .forms import CompanyForm, MemberCreateForm, MemberRoleForm
from .models import AuditLog, Membership
from .permissions import company_required
from .setup import start_company


@login_required
def company_create(request):
    form = CompanyForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            company = form.save()
            start_company(company, owner=request.user)
        request.session["company_id"] = company.pk
        log_action(request, AuditLog.Action.CREATE, f"şirket {company.name}", company=company)
        messages.success(request, "Şirket oluşturuldu.")
        return redirect("reports:dashboard")
    return render(request, "core/company_form.html", {"form": form, "title": "Yeni şirket"})


@company_required("owner")
def company_settings(request):
    form = CompanyForm(request.POST or None, instance=request.company)
    if request.method == "POST" and form.is_valid():
        form.save()
        log_action(request, AuditLog.Action.UPDATE, "şirket bilgileri")
        messages.success(request, "Şirket bilgileri güncellendi.")
        return redirect("core:settings")
    return render(request, "core/company_form.html", {"form": form, "title": "Şirket bilgileri"})


@login_required
@require_POST
def company_switch(request, pk):
    membership = get_object_or_404(Membership, user=request.user, company_id=pk)
    request.session["company_id"] = membership.company_id
    return redirect("reports:dashboard")


@company_required("owner")
def members(request):
    form = MemberCreateForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        with transaction.atomic():
            user = User.objects.create_user(d["username"], d["email"], d["password"])
            Membership.objects.create(user=user, company=request.company, role=d["role"])
        log_action(request, AuditLog.Action.MEMBER, f"kullanıcı eklendi: {user.username} ({d['role']})")
        messages.success(request, f"{user.username} eklendi.")
        return redirect("core:members")
    items = Membership.objects.filter(company=request.company).select_related("user").order_by("created_at")
    return render(request, "core/members.html", {"form": form, "items": items, "role_choices": Membership.Role.choices})


def _other_owner_exists(membership):
    """Şirket yöneticisiz kalmasın: son yönetici silinemez / rolü düşürülemez."""
    return Membership.objects.filter(company=membership.company, role=Membership.Role.OWNER).exclude(pk=membership.pk).exists()


@company_required("owner")
@require_POST
def member_role(request, pk):
    membership = get_object_or_404(Membership, pk=pk, company=request.company)
    was_owner = membership.is_owner
    form = MemberRoleForm(request.POST, instance=membership)
    if form.is_valid():
        if was_owner and form.cleaned_data["role"] != Membership.Role.OWNER and not _other_owner_exists(membership):
            messages.error(request, "Şirkette en az bir yönetici kalmalıdır.")
        else:
            form.save()
            log_action(request, AuditLog.Action.MEMBER, f"rol değişti: {membership.user.username} -> {membership.role}")
            messages.success(request, "Rol güncellendi.")
    return redirect("core:members")


@company_required("owner")
@require_POST
def member_remove(request, pk):
    membership = get_object_or_404(Membership, pk=pk, company=request.company)
    if membership.is_owner and not _other_owner_exists(membership):
        messages.error(request, "Son yönetici kaldırılamaz.")
    else:
        log_action(request, AuditLog.Action.MEMBER, f"kullanıcı çıkarıldı: {membership.user.username}")
        membership.delete()
        messages.success(request, "Kullanıcı şirketten çıkarıldı.")
    return redirect("core:members")


@company_required("owner")
def audit_log(request):
    items = AuditLog.objects.filter(company=request.company).select_related("user")[:300]
    return render(request, "core/audit_log.html", {"items": items})
