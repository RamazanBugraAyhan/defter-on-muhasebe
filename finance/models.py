from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q, Sum
from django.utils import timezone

from core.crypto import EncryptedTextField
from core.models import CompanyScoped, money


class Category(CompanyScoped):
    """Gelir/gider sınıflandırması (kâr-zarar raporu için)."""

    class Kind(models.TextChoices):
        INCOME = "income", "Gelir"
        EXPENSE = "expense", "Gider"

    DEFAULTS = {
        "income": ["Ürün Satışı", "Hizmet Geliri", "Kira Geliri", "Faiz Geliri", "Diğer Gelir"],
        "expense": ["Mal Alımı", "Kira", "Elektrik/Su/Doğalgaz", "İnternet/Telefon", "Personel", "Ulaşım/Akaryakıt",
                    "Pazarlama", "Vergi/SGK", "Banka Masrafı", "Ofis Malzemesi", "Diğer Gider"],
    }

    name = models.CharField("Ad", max_length=60)
    kind = models.CharField("Tür", max_length=10, choices=Kind.choices)

    class Meta:
        ordering = ["kind", "name"]
        verbose_name = "Kategori"
        verbose_name_plural = "Kategoriler"
        constraints = [models.UniqueConstraint(fields=["company", "name", "kind"], name="unique_category_per_company")]

    def __str__(self):
        return self.name

    @classmethod
    def create_defaults(cls, company):
        for kind, names in cls.DEFAULTS.items():
            for name in names:
                cls.objects.get_or_create(company=company, name=name, kind=kind)


class Account(CompanyScoped):
    class Kind(models.TextChoices):
        CASH = "cash", "Kasa"
        BANK = "bank", "Banka"
        CARD = "card", "Kredi kartı"

    kind = models.CharField("Tür", max_length=10, choices=Kind.choices, default=Kind.BANK)
    name = models.CharField("Hesap adı", max_length=100)
    bank_name = models.CharField("Banka", max_length=100, blank=True)
    iban = EncryptedTextField("IBAN", blank=True)
    opening_balance = models.DecimalField("Açılış bakiyesi", max_digits=14, decimal_places=2, default=Decimal("0"))
    is_active = models.BooleanField("Aktif", default=True)

    class Meta:
        ordering = ["kind", "name"]
        verbose_name = "Kasa / banka hesabı"
        verbose_name_plural = "Kasa / banka hesapları"

    def __str__(self):
        return self.name

    @staticmethod
    def guess_kind(name):
        """'Diğer' ile yazılan hesap adından türünü tahmin eder (Cep kasası -> Kasa)."""
        n = name.lower()
        if "kasa" in n or "nakit" in n:
            return Account.Kind.CASH
        if "kart" in n:
            return Account.Kind.CARD
        return Account.Kind.BANK

    def balance(self, until=None):
        """Bakiye = açılış + girişler − çıkışlar."""
        qs = self.transactions.all()
        if until:
            qs = qs.filter(date__lte=until)
        agg = qs.aggregate(i=Sum("amount", filter=Q(direction=Transaction.Direction.IN)),
                           o=Sum("amount", filter=Q(direction=Transaction.Direction.OUT)))
        return money(self.opening_balance + (agg["i"] or 0) - (agg["o"] or 0))


class Transaction(CompanyScoped):
    """Kasa/banka hareketi: tahsilat, ödeme, masraf, diğer gelir, virman."""

    class Kind(models.TextChoices):
        COLLECTION = "collection", "Tahsilat"
        PAYMENT = "payment", "Ödeme"
        INCOME = "income", "Diğer gelir"
        EXPENSE = "expense", "Masraf"
        TRANSFER = "transfer", "Virman"

    class Direction(models.TextChoices):
        IN = "in", "Giriş"
        OUT = "out", "Çıkış"

    class Method(models.TextChoices):
        CASH = "cash", "Nakit"
        TRANSFER = "transfer", "Havale/EFT"
        CARD = "card", "Kredi kartı"
        OTHER = "other", "Diğer"

    kind = models.CharField("İşlem türü", max_length=12, choices=Kind.choices)
    direction = models.CharField(max_length=3, choices=Direction.choices, editable=False)
    account = models.ForeignKey(Account, verbose_name="Hesap", on_delete=models.PROTECT, related_name="transactions")
    contact = models.ForeignKey("contacts.Contact", verbose_name="Cari", null=True, blank=True, on_delete=models.PROTECT, related_name="transactions")
    invoice = models.ForeignKey("invoices.Invoice", verbose_name="Fatura", null=True, blank=True, on_delete=models.SET_NULL, related_name="transactions")
    category = models.ForeignKey(Category, verbose_name="Kategori", null=True, blank=True, on_delete=models.PROTECT, related_name="transactions")
    date = models.DateField("Tarih", default=timezone.localdate)
    amount = models.DecimalField("Tutar", max_digits=14, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))])
    method = models.CharField("Ödeme şekli", max_length=30, default=Method.TRANSFER)
    description = models.CharField("Açıklama", max_length=255, blank=True)
    transfer_group = models.UUIDField(null=True, blank=True, editable=False)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, editable=False, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date", "-id"]
        verbose_name = "Kasa/banka hareketi"
        verbose_name_plural = "Kasa/banka hareketleri"
        indexes = [models.Index(fields=["company", "date"])]

    IN_KINDS = {Kind.COLLECTION, Kind.INCOME}

    def __str__(self):
        return f"{self.get_kind_display()} {self.amount}"

    def save(self, *args, **kwargs):
        # Yön (giriş/çıkış) türden otomatik çıkar; virmanda yönü görünüm belirler
        if self.kind != self.Kind.TRANSFER:
            self.direction = self.Direction.IN if self.kind in self.IN_KINDS else self.Direction.OUT
        super().save(*args, **kwargs)

    @property
    def method_label(self):
        return dict(self.Method.choices).get(self.method, self.method)
