from decimal import Decimal

from django.conf import settings
from django.db import models

from .crypto import EncryptedTextField

TWO = Decimal("0.01")


def money(value) -> Decimal:
    return Decimal(value or 0).quantize(TWO)


class Company(models.Model):
    name = models.CharField("Şirket ünvanı", max_length=200)
    tax_office = models.CharField("Vergi dairesi", max_length=100, blank=True)
    tax_number = EncryptedTextField("Vergi / TC no", blank=True)
    address = models.TextField("Adres", blank=True)
    phone = models.CharField("Telefon", max_length=30, blank=True)
    email = models.EmailField("E-posta", blank=True)
    iban = EncryptedTextField("IBAN", blank=True)
    invoice_note = models.TextField("Fatura alt notu", blank=True, help_text="Her satış faturasının altında görünür.")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Şirket"
        verbose_name_plural = "Şirketler"

    def __str__(self):
        return self.name


class Membership(models.Model):
    class Role(models.TextChoices):
        OWNER = "owner", "Yönetici"
        ACCOUNTANT = "accountant", "Muhasebeci"
        VIEWER = "viewer", "Sadece görüntüleme"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="memberships")
    company = models.ForeignKey(Company, on_delete=models.CASCADE, related_name="memberships")
    role = models.CharField("Rol", max_length=20, choices=Role.choices, default=Role.VIEWER)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "company"], name="unique_membership")]
        verbose_name = "Üyelik"
        verbose_name_plural = "Üyelikler"

    def __str__(self):
        return f"{self.user} @ {self.company} ({self.get_role_display()})"

    @property
    def can_edit(self):
        return self.role in (self.Role.OWNER, self.Role.ACCOUNTANT)

    @property
    def is_owner(self):
        return self.role == self.Role.OWNER


class CompanyScoped(models.Model):
    company = models.ForeignKey(Company, on_delete=models.CASCADE, related_name="+", editable=False)

    class Meta:
        abstract = True


class AuditLog(models.Model):
    class Action(models.TextChoices):
        LOGIN = "login", "Giriş"
        LOGIN_FAILED = "login_failed", "Başarısız giriş"
        LOGIN_LOCKED = "login_locked", "Kilitli hesaba giriş denemesi"
        LOGOUT = "logout", "Çıkış"
        REGISTER = "register", "Kayıt"
        CREATE = "create", "Oluşturma"
        UPDATE = "update", "Güncelleme"
        DELETE = "delete", "Silme"
        DOWNLOAD = "download", "Dosya indirme"
        EXPORT = "export", "Dışa aktarma"
        MEMBER = "member", "Kullanıcı yönetimi"
        TIMEOUT = "timeout", "Oturum zaman aşımı"

    company = models.ForeignKey(Company, null=True, blank=True, on_delete=models.CASCADE, related_name="audit_logs")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    action = models.CharField(max_length=20, choices=Action.choices)
    detail = models.CharField(max_length=255, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "İşlem kaydı"
        verbose_name_plural = "İşlem kayıtları"

    def __str__(self):
        return f"{self.created_at:%Y-%m-%d %H:%M} {self.user} {self.get_action_display()}"
