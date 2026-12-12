"""Rol kontrolü: her görünüm @company_required(...) ile korunur."""
from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect


def company_required(level="view"):
    """level: 'view' (tüm üyeler), 'edit' (yönetici + muhasebeci), 'owner' (sadece yönetici)."""

    def decorator(view):
        @login_required
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            m = request.membership  # CompanyMiddleware doldurur
            if m is None:
                return redirect("core:company_create")
            if level == "edit" and not m.can_edit:
                raise PermissionDenied("Bu işlem için yetkiniz yok.")
            if level == "owner" and not m.is_owner:
                raise PermissionDenied("Bu işlem sadece yöneticiye açıktır.")
            return view(request, *args, **kwargs)

        return wrapped

    return decorator
