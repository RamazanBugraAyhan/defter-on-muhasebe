from django.conf import settings


def session_timeout(request):
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return {}
    return {"session_idle_seconds": settings.SESSION_IDLE_MINUTES * 60, "session_idle_minutes": settings.SESSION_IDLE_MINUTES}
