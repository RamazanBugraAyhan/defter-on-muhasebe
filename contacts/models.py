from decimal import Decimal

from django.db import models

from core.crypto import EncryptedTextField
from core.models import CompanyScoped


class Contact(CompanyScoped):
    class Kind(models.TextChoices):
        CUSTOMER = "customer", "Müşteri"
        SUPPLIER = "supplier", "Tedarikçi"
        BOTH = "both", "Müşteri + Tedarikçi"

    kind = models.CharField("Tür", max_length=10, choices=Kind.choices, default=Kind.CUSTOMER)
    name = models.CharField("Ünvan / Ad Soyad", max_length=200)
    code = models.CharField("Cari kodu", max_length=30, blank=True)
    tax_office = models.CharField("Vergi dairesi", max_length=100, blank=True)
    tax_number = EncryptedTextField("Vergi / TC no", blank=True)
    contact_person = models.CharField("Yetkili kişi", max_length=120, blank=True)
    phone = models.CharField("Telefon", max_length=30, blank=True)
    email = models.EmailField("E-posta", blank=True)
    address = models.TextField("Adres", blank=True)
    city = models.CharField("İl / İlçe", max_length=100, blank=True)
    iban = EncryptedTextField("IBAN", blank=True)
    payment_term_days = models.PositiveSmallIntegerField("Vade (gün)", default=30)
    opening_balance = models.DecimalField("Açılış bakiyesi", max_digits=14, decimal_places=2, default=Decimal("0"),
                                          help_text="Pozitif: bize borçlu (alacağımız). Negatif: bizim borcumuz.")
    notes = EncryptedTextField("Notlar", blank=True)
    is_active = models.BooleanField("Aktif", default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "Cari hesap"
        verbose_name_plural = "Cari hesaplar"
        indexes = [models.Index(fields=["company", "name"])]

    def __str__(self):
        return self.name

    @property
    def is_customer(self):
        return self.kind in (self.Kind.CUSTOMER, self.Kind.BOTH)

    @property
    def is_supplier(self):
        return self.kind in (self.Kind.SUPPLIER, self.Kind.BOTH)
