import logging

from .models import AuditLog

logger = logging.getLogger("security")


def client_ip(request):
    # Ters proxy arkasında çalışılıyorsa güvenilir proxy'nin başlığı ayrıca yapılandırılmalıdır.
    return request.META.get("REMOTE_ADDR")


def log_action(request, action, detail="", user=None, company=None):
    if user is None and getattr(request, "user", None) is not None and request.user.is_authenticated:
        user = request.user
    if company is None:
        company = getattr(request, "company", None)
    entry = AuditLog.objects.create(company=company, user=user, action=action, detail=detail[:255], ip_address=client_ip(request))
    logger.info("audit company=%s action=%s user=%s ip=%s detail=%s", getattr(company, "pk", None), action, user, entry.ip_address, detail[:255])
    return entry
