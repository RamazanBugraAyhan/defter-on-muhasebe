"""Oturum zaman aşımı: boşta kalma süresi ve en uzun oturum süresi."""
import time
from urllib.parse import urlencode

from django.conf import settings
from django.contrib.auth import logout
from django.http import JsonResponse
from django.shortcuts import redirect
from django.urls import reverse

from core.audit import log_action
from core.models import AuditLog

LAST = "_last_activity"
START = "_session_start"


class SessionTimeoutMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            now = time.time()
            session = request.session
            last = session.get(LAST)
            start = session.setdefault(START, now)
            reason = None
            if last is not None and now - last > settings.SESSION_IDLE_MINUTES * 60:
                reason = f"{settings.SESSION_IDLE_MINUTES} dakika işlem yapılmadı"
            elif now - start > settings.SESSION_MAX_HOURS * 3600:
                reason = f"en uzun oturum süresi ({settings.SESSION_MAX_HOURS} saat) doldu"
            if reason:
                log_action(request, AuditLog.Action.TIMEOUT, reason, user=user)
                logout(request)
                login_url = reverse("accounts:login")
                if request.headers.get("x-requested-with") == "fetch":
                    return JsonResponse({"expired": True, "login": login_url + "?zaman_asimi=1"}, status=401)
                params = {"zaman_asimi": "1"}
                if request.method == "GET" and request.path != login_url:
                    params["next"] = request.get_full_path()
                return redirect(f"{login_url}?{urlencode(params)}")
            session[LAST] = now
        return self.get_response(request)
