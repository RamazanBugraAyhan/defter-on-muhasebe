from decimal import Decimal

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from core.models import CompanyScoped

VAT_CHOICES = [(Decimal("0"), "%0"), (Decimal("1"), "%1"), (Decimal("10"), "%10"), (Decimal("20"), "%20")]


class Product(CompanyScoped):
    class Kind(models.TextChoices):
        PRODUCT = "product", "Ürün"
        SERVICE = "service", "Hizmet"

    class Unit(models.TextChoices):
        PIECE = "adet", "Adet"
        KG = "kg", "Kg"
        LT = "lt", "Litre"
        M = "m", "Metre"
        M2 = "m2", "m²"
        HOUR = "saat", "Saat"
        DAY = "gun", "Gün"
        MONTH = "ay", "Ay"
        PACKAGE = "paket", "Paket"

    kind = models.CharField("Tür", max_length=10, choices=Kind.choices, default=Kind.PRODUCT)
    code = models.CharField("Ürün kodu", max_length=40, blank=True)
    name = models.CharField("Ad", max_length=200)
    unit = models.CharField("Birim", max_length=20, default=Unit.PIECE)
    sale_price = models.DecimalField("Satış fiyatı (KDV hariç)", max_digits=14, decimal_places=2, default=Decimal("0"), validators=[MinValueValidator(0)])
    purchase_price = models.DecimalField("Alış fiyatı (KDV hariç)", max_digits=14, decimal_places=2, default=Decimal("0"), validators=[MinValueValidator(0)])
    vat_rate = models.DecimalField("KDV %", max_digits=5, decimal_places=2, default=Decimal("20"), validators=[MinValueValidator(0), MaxValueValidator(100)])
    is_active = models.BooleanField("Aktif", default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "Ürün / hizmet"
        verbose_name_plural = "Ürünler / hizmetler"

    @property
    def unit_label(self):
        return dict(self.Unit.choices).get(self.unit, self.unit)

    def __str__(self):
        return f"{self.code} - {self.name}" if self.code else self.name
