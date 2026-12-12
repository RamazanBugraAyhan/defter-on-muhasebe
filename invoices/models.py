from decimal import Decimal, ROUND_HALF_UP

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Max, Sum
from django.utils import timezone

from core.crypto import EncryptedTextField
from core.models import CompanyScoped, money

D0 = Decimal("0")


class Invoice(CompanyScoped):
    class Kind(models.TextChoices):
        SALES = "sales", "Satış"
        PURCHASE = "purchase", "Alış"

    class Status(models.TextChoices):
        ACTIVE = "active", "Geçerli"
        CANCELLED = "cancelled", "İptal"

    class DocType(models.TextChoices):
        PAPER = "paper", "Kağıt fatura"
        E_INVOICE = "e_invoice", "e-Fatura"
        E_ARCHIVE = "e_archive", "e-Arşiv"

    kind = models.CharField("Tür", max_length=10, choices=Kind.choices)
    doc_type = models.CharField("Belge tipi", max_length=10, choices=DocType.choices, default=DocType.PAPER)
    number = models.CharField("Fatura no", max_length=50, blank=True)
    ettn = models.CharField("ETTN", max_length=36, blank=True, help_text="e-Fatura / e-Arşiv için evrensel tekil numara")
    contact = models.ForeignKey("contacts.Contact", verbose_name="Cari", on_delete=models.PROTECT, related_name="invoices")
    category = models.ForeignKey("finance.Category", verbose_name="Kategori", on_delete=models.PROTECT, related_name="invoices")
    issue_date = models.DateField("Fatura tarihi", default=timezone.localdate)
    due_date = models.DateField("Vade tarihi", null=True, blank=True)
    status = models.CharField("Durum", max_length=10, choices=Status.choices, default=Status.ACTIVE)
    description = models.CharField("Açıklama", max_length=255, blank=True)
    notes = EncryptedTextField("Özel not (şifreli)", blank=True)

    subtotal = models.DecimalField(max_digits=14, decimal_places=2, default=D0, editable=False)
    discount_total = models.DecimalField(max_digits=14, decimal_places=2, default=D0, editable=False)
    vat_total = models.DecimalField(max_digits=14, decimal_places=2, default=D0, editable=False)
    total = models.DecimalField(max_digits=14, decimal_places=2, default=D0, editable=False)
    paid_amount = models.DecimalField(max_digits=14, decimal_places=2, default=D0, editable=False)

    attachment = models.CharField(max_length=100, blank=True, editable=False)
    attachment_name = models.CharField(max_length=255, blank=True, editable=False)
    attachment_type = models.CharField(max_length=100, blank=True, editable=False)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, editable=False, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-issue_date", "-id"]
        verbose_name = "Fatura"
        verbose_name_plural = "Faturalar"
        indexes = [models.Index(fields=["company", "kind", "issue_date"])]

    def __str__(self):
        return f"{self.number} · {self.contact}"

    # ---- hesaplamalar ----
    def recalculate(self, save=True):
        """Toplamları kalemlerden yeniden hesaplar (kullanıcıdan gelen toplama güvenilmez)."""
        subtotal = discount = vat = D0
        for line in self.lines.all():
            subtotal += line.gross
            discount += line.discount_amount
            vat += line.vat_amount
        self.subtotal, self.discount_total, self.vat_total = money(subtotal), money(discount), money(vat)
        self.total = money(self.subtotal - self.discount_total + self.vat_total)
        if save:
            self.save(update_fields=["subtotal", "discount_total", "vat_total", "total", "updated_at"])

    def refresh_paid(self):
        """Ödenen tutarı bu faturaya bağlı hareketlerden yeniden toplar."""
        paid = self.transactions.aggregate(s=Sum("amount"))["s"] or D0
        self.paid_amount = money(paid)
        self.save(update_fields=["paid_amount", "updated_at"])

    @property
    def remaining(self):
        return money(self.total - self.paid_amount) if self.status == self.Status.ACTIVE else D0

    @property
    def payment_state(self):
        """Ödendi / Kısmi / Bekliyor / Vadesi geçti / İptal."""
        if self.status == self.Status.CANCELLED:
            return "cancelled"
        if self.paid_amount > 0 and self.paid_amount >= self.total:
            return "paid"
        if self.is_overdue:
            return "overdue"
        return "partial" if self.paid_amount > 0 else "unpaid"

    PAYMENT_STATE_LABELS = {"paid": "Ödendi", "partial": "Kısmi", "unpaid": "Bekliyor", "overdue": "Vadesi geçti", "cancelled": "İptal"}

    @property
    def payment_state_label(self):
        return self.PAYMENT_STATE_LABELS[self.payment_state]

    @property
    def is_overdue(self):
        return self.status == self.Status.ACTIVE and self.due_date and self.due_date < timezone.localdate() and self.paid_amount < self.total

    @property
    def vat_breakdown(self):
        rates = {}
        for line in self.lines.all():
            base, vat = rates.get(line.vat_rate, (D0, D0))
            rates[line.vat_rate] = (base + line.net, vat + line.vat_amount)
        return [{"rate": r, "base": money(b), "vat": money(v)} for r, (b, v) in sorted(rates.items())]

    @classmethod
    def next_number(cls, company, kind, year):
        """Sıradaki fatura numarası: SF2026000001 (satış) / AF2026000001 (alış)."""
        prefix = ("SF" if kind == cls.Kind.SALES else "AF") + str(year)
        last = cls.objects.filter(company=company, kind=kind, number__startswith=prefix).aggregate(m=Max("number"))["m"]
        seq = 1
        if last and last[len(prefix):].isdigit():
            seq = int(last[len(prefix):]) + 1
        return f"{prefix}{seq:06d}"


class InvoiceLine(models.Model):
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name="lines")
    product = models.ForeignKey("products.Product", verbose_name="Ürün", null=True, blank=True, on_delete=models.SET_NULL)
    description = models.CharField("Açıklama", max_length=255)
    quantity = models.DecimalField("Miktar", max_digits=12, decimal_places=3, default=Decimal("1"), validators=[MinValueValidator(Decimal("0.001"))])
    unit = models.CharField("Birim", max_length=20, default="adet")
    unit_price = models.DecimalField("Birim fiyat", max_digits=14, decimal_places=2, validators=[MinValueValidator(D0)])
    discount_rate = models.DecimalField("İskonto %", max_digits=5, decimal_places=2, default=D0, validators=[MinValueValidator(D0), MaxValueValidator(Decimal("100"))])
    vat_rate = models.DecimalField("KDV %", max_digits=5, decimal_places=2, default=Decimal("20"), validators=[MinValueValidator(D0), MaxValueValidator(Decimal("100"))])

    class Meta:
        ordering = ["id"]

    @property
    def gross(self):
        return (self.quantity * self.unit_price).quantize(Decimal("0.01"), ROUND_HALF_UP)

    @property
    def discount_amount(self):
        return (self.gross * self.discount_rate / 100).quantize(Decimal("0.01"), ROUND_HALF_UP)

    @property
    def net(self):
        return self.gross - self.discount_amount

    @property
    def vat_amount(self):
        return (self.net * self.vat_rate / 100).quantize(Decimal("0.01"), ROUND_HALF_UP)

    @property
    def line_total(self):
        return self.net + self.vat_amount
