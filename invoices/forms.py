from decimal import Decimal

from django import forms
from django.conf import settings
from django.db.models import F, Q
from django.forms import BaseInlineFormSet, inlineformset_factory
from django.utils import timezone

from contacts.models import Contact
from core.creators import get_or_create_named
from core.fields import CreatableFormMixin
from core.widgets import DateInput
from finance.models import Account, Category
from products.models import Product

from .models import Invoice, InvoiceLine

# İzin verilen belge türleri: uzantı -> (içerik türü, dosyanın ilk baytlarında olması gereken imzalar)
ALLOWED_UPLOADS = {
    ".pdf": ("application/pdf", [b"%PDF-"]),
    ".png": ("image/png", [b"\x89PNG\r\n\x1a\n"]),
    ".jpg": ("image/jpeg", [b"\xff\xd8\xff"]),
    ".jpeg": ("image/jpeg", [b"\xff\xd8\xff"]),
    ".xml": ("application/xml", [b"<?xml", b"\xef\xbb\xbf<?xml"]),
}


def validate_upload(f):
    """Boyut + uzantı + dosya imzası kontrolü (adı .pdf yapılmış bir .exe kabul edilmez)."""
    if f.size > settings.MAX_UPLOAD_SIZE:
        raise forms.ValidationError("Dosya 5 MB'tan büyük olamaz.")
    name = f.name.lower()
    ext = "." + name.rsplit(".", 1)[-1] if "." in name else ""
    if ext not in ALLOWED_UPLOADS:
        raise forms.ValidationError("Sadece PDF, PNG, JPG veya e-Fatura XML yükleyebilirsiniz.")
    content_type, signatures = ALLOWED_UPLOADS[ext]
    head = f.read(16)
    f.seek(0)
    if not any(head.startswith(sig) for sig in signatures):
        raise forms.ValidationError("Dosya içeriği uzantısıyla uyuşmuyor.")
    f.validated_content_type = content_type
    return f


class InvoiceForm(CreatableFormMixin, forms.ModelForm):
    file = forms.FileField(label="Belge (PDF/JPG/PNG/XML, en fazla 5 MB)", required=False)
    remove_file = forms.BooleanField(label="Mevcut belgeyi kaldır", required=False)

    class Meta:
        model = Invoice
        fields = ["kind", "doc_type", "number", "ettn", "contact", "category", "issue_date", "due_date", "description", "notes"]
        widgets = {"issue_date": DateInput(), "due_date": DateInput(), "notes": forms.Textarea(attrs={"rows": 2}), "kind": forms.HiddenInput()}

    def __init__(self, *args, company, **kwargs):
        super().__init__(*args, **kwargs)
        self.company = company
        kind = self.data.get("kind") or self.initial.get("kind") or self.instance.kind
        contacts = Contact.objects.filter(company=company, is_active=True)
        if self.instance.pk:
            contacts = contacts | Contact.objects.filter(pk=self.instance.contact_id)
        if kind == Invoice.Kind.SALES:
            contacts = contacts.exclude(kind=Contact.Kind.SUPPLIER)
            self.fields["category"].queryset = Category.objects.filter(company=company, kind=Category.Kind.INCOME)
            self.fields["number"].help_text = "Boş bırakırsanız otomatik verilir."
        else:
            contacts = contacts.exclude(kind=Contact.Kind.CUSTOMER)
            self.fields["category"].queryset = Category.objects.filter(company=company, kind=Category.Kind.EXPENSE)
            self.fields["number"].help_text = "Tedarikçinin fatura numarası."
        self.fields["contact"].queryset = contacts.distinct()
        self.fields["contact"].empty_label = "Cari seçin"
        self.fields["category"].empty_label = "Kategori seçin"
        is_sales = kind == Invoice.Kind.SALES
        self.make_creatable("contact", lambda t: get_or_create_named(Contact, company, t, kind=Contact.Kind.CUSTOMER if is_sales else Contact.Kind.SUPPLIER),
                            "Yeni carinin adını yazın (sonra kartını tamamlayabilirsiniz)")
        self.make_creatable("category", lambda t: get_or_create_named(Category, company, t, kind=Category.Kind.INCOME if is_sales else Category.Kind.EXPENSE),
                            "Yeni kategori adını yazın")
        if not (self.instance and self.instance.attachment):
            del self.fields["remove_file"]

    def clean_kind(self):
        kind = self.cleaned_data["kind"]
        if self.instance.pk and kind != self.instance.kind:
            raise forms.ValidationError("Fatura türü değiştirilemez.")
        return kind

    def clean_file(self):
        f = self.cleaned_data.get("file")
        return validate_upload(f) if f else f

    def clean(self):
        cleaned = super().clean()
        issue, due = cleaned.get("issue_date"), cleaned.get("due_date")
        if issue and due and due < issue:
            self.add_error("due_date", "Vade tarihi fatura tarihinden önce olamaz.")
        number, kind, contact = cleaned.get("number"), cleaned.get("kind"), cleaned.get("contact")
        if number and kind:
            qs = Invoice.objects.filter(company=self.company, kind=kind, number=number)
            if kind == Invoice.Kind.PURCHASE and contact:
                qs = qs.filter(contact=contact)
            if self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                self.add_error("number", "Bu numarayla bir fatura zaten var.")
        return cleaned


class InvoiceLineForm(forms.ModelForm):
    class Meta:
        model = InvoiceLine
        fields = ["product", "description", "quantity", "unit", "unit_price", "discount_rate", "vat_rate"]
        widgets = {
            "description": forms.TextInput(attrs={"placeholder": "Ürün / hizmet açıklaması"}),
            "quantity": forms.NumberInput(attrs={"step": "0.001", "min": "0"}),
            "unit_price": forms.NumberInput(attrs={"step": "0.01", "min": "0"}),
            "discount_rate": forms.NumberInput(attrs={"step": "0.01", "min": "0", "max": "100"}),
            "vat_rate": forms.NumberInput(attrs={"step": "1", "min": "0", "max": "100", "list": "vat-list"}),
            "unit": forms.TextInput(attrs={"list": "unit-list", "autocomplete": "off"}),
        }

    def __init__(self, *args, company=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["product"].queryset = Product.objects.filter(company=company, is_active=True) if company else Product.objects.none()
        self.fields["product"].required = False
        self.fields["product"].empty_label = "Serbest kalem"


class BaseLineFormSet(BaseInlineFormSet):
    def clean(self):
        super().clean()
        if any(self.errors):
            return
        alive = [f for f in self.forms if f.cleaned_data and not f.cleaned_data.get("DELETE")]
        if not alive:
            raise forms.ValidationError("Faturada en az bir kalem olmalıdır.")


LineFormSet = inlineformset_factory(Invoice, InvoiceLine, form=InvoiceLineForm, formset=BaseLineFormSet, extra=0, can_delete=True, min_num=1, validate_min=False)


class PaymentForm(CreatableFormMixin, forms.Form):
    """Fatura sayfasındaki tahsilat/ödeme formu. Kalan borçtan fazla ödeme girilemez."""

    account = forms.ModelChoiceField(label="Hesap", queryset=None)
    date = forms.DateField(label="Tarih", widget=DateInput())
    amount = forms.DecimalField(label="Tutar", max_digits=14, decimal_places=2, min_value=Decimal("0.01"))
    method = forms.ChoiceField(label="Ödeme şekli", choices=[("transfer", "Havale/EFT"), ("cash", "Nakit"), ("card", "Kredi kartı")])
    description = forms.CharField(label="Açıklama", max_length=255, required=False)

    def __init__(self, *args, company, invoice, **kwargs):
        super().__init__(*args, **kwargs)
        self.invoice = invoice
        self.fields["account"].queryset = Account.objects.filter(company=company, is_active=True)
        self.fields["account"].empty_label = "Hesap seçin"
        self.make_creatable("account", lambda t: get_or_create_named(Account, company, t, kind=Account.guess_kind(t)), "Yeni hesap adı (ör. Ziraat TL, Cep kasası)")
        self.make_creatable("method", lambda t: t[:30], "Ödeme şeklini yazın (ör. Çek, Senet)")

    def clean_amount(self):
        amount = self.cleaned_data["amount"]
        if amount > self.invoice.remaining:
            raise forms.ValidationError(f"Tutar kalan borcu ({self.invoice.remaining} ₺) aşamaz.")
        return amount


class InvoiceFilterForm(forms.Form):
    q = forms.CharField(label="Ara", required=False, widget=forms.TextInput(attrs={"placeholder": "No, cari veya açıklama"}))
    state = forms.ChoiceField(label="Ödeme", required=False, choices=[("", "Tümü"), ("open", "Açık"), ("overdue", "Vadesi geçmiş"), ("paid", "Ödenmiş"), ("cancelled", "İptal")])
    contact = forms.ModelChoiceField(label="Cari", required=False, queryset=Contact.objects.none(), empty_label="Tümü")
    start = forms.DateField(label="Başlangıç", required=False, widget=DateInput())
    end = forms.DateField(label="Bitiş", required=False, widget=DateInput())

    def __init__(self, *args, company, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["contact"].queryset = Contact.objects.filter(company=company)

    def apply(self, qs):
        """Formdaki filtreleri fatura sorgusuna uygular."""
        if not self.is_valid():
            return qs
        d = self.cleaned_data
        if d.get("q"):
            qs = qs.filter(Q(number__icontains=d["q"]) | Q(contact__name__icontains=d["q"]) | Q(description__icontains=d["q"]))
        state = d.get("state")
        active = qs.filter(status=Invoice.Status.ACTIVE)
        if state == "open":
            qs = active.filter(paid_amount__lt=F("total"))
        elif state == "overdue":
            qs = active.filter(paid_amount__lt=F("total"), due_date__lt=timezone.localdate())
        elif state == "paid":
            qs = active.filter(paid_amount__gte=F("total"))
        elif state == "cancelled":
            qs = qs.filter(status=Invoice.Status.CANCELLED)
        if d.get("contact"):
            qs = qs.filter(contact=d["contact"])
        if d.get("start"):
            qs = qs.filter(issue_date__gte=d["start"])
        if d.get("end"):
            qs = qs.filter(issue_date__lte=d["end"])
        return qs
