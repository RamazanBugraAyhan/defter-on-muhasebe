import ipaddress
import logging

from django.conf import settings

from .models import AuditLog

logger = logging.getLogger("security")


def client_ip(request):
    # Ters proxy arkasında gerçek IP, ayarlarda adı verilen güvenilir başlıktan okunur (CLIENT_IP_HEADER).
    header = getattr(settings, "CLIENT_IP_HEADER", "")
    if header:
        value = request.META.get(header, "").split(",")[0].strip()
        try:
            return str(ipaddress.ip_address(value))
        except ValueError:
            pass
    return request.META.get("REMOTE_ADDR")


def log_action(request, action, detail="", user=None, company=None):
    if user is None and getattr(request, "user", None) is not None and request.user.is_authenticated:
        user = request.user
    if company is None:
        company = getattr(request, "company", None)
    entry = AuditLog.objects.create(company=company, user=user, action=action, detail=detail[:255], ip_address=client_ip(request))
    logger.info("audit company=%s action=%s user=%s ip=%s detail=%s", getattr(company, "pk", None), action, user, entry.ip_address, detail[:255])
    return entry
