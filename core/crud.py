"""Şirkete bağlı kayıtlar için ortak oluştur/düzenle/sil yardımcıları."""
from django.contrib import messages
from django.db.models import ProtectedError
from django.shortcuts import get_object_or_404, redirect, render

from .audit import log_action
from .models import AuditLog


def get_scoped(model, request, pk):
    # Başka şirketin kaydı için 404 (varlığı bile sızdırılmaz)
    return get_object_or_404(model, pk=pk, company=request.company)


def form_view(request, form_class, template, success_url, instance=None, title="", extra=None, **form_kwargs):
    """Ekle/düzenle formu: geçerliyse kaydeder, şirkete bağlar ve işlem kaydına yazar."""
    form = form_class(request.POST or None, instance=instance, **form_kwargs)
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        creating = obj.pk is None
        if creating:
            obj.company = request.company
        obj.save()
        form.save_m2m()
        log_action(request, AuditLog.Action.CREATE if creating else AuditLog.Action.UPDATE, f"{obj._meta.verbose_name} #{obj.pk} {obj}")
        messages.success(request, f"{obj._meta.verbose_name.capitalize()} kaydedildi.")
        return redirect(success_url(obj) if callable(success_url) else success_url)
    ctx = {"form": form, "title": title, "object": instance}
    ctx.update(extra or {})
    return render(request, template, ctx)


def delete_view(request, obj, success_url, protected_msg="Bu kayda bağlı işlemler olduğu için silinemez."):
    """GET: onay sayfası, POST: siler. Bağlı kaydı olan (PROTECT) silinemez."""
    if request.method == "POST":
        label = f"{obj._meta.verbose_name} #{obj.pk} {obj}"
        try:
            obj.delete()
        except ProtectedError:
            messages.error(request, protected_msg)
            return redirect(success_url)
        log_action(request, AuditLog.Action.DELETE, label)
        messages.success(request, "Kayıt silindi.")
        return redirect(success_url)
    # "Vazgeç" önceki sayfaya döner; yalnızca kendi sitemizden geliniyorsa (açık yönlendirme olmasın)
    referer = request.META.get("HTTP_REFERER") or ""
    cancel_url = referer if referer.startswith(request.build_absolute_uri("/")) else success_url
    return render(request, "core/confirm_delete.html", {"object": obj, "cancel_url": cancel_url})
