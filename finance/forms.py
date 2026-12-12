from decimal import Decimal

from django import forms

from contacts.models import Contact
from core.creators import get_or_create_named
from core.forms import validate_iban
from core.fields import CreatableFormMixin
from core.widgets import DateInput
from invoices.models import Invoice

from .models import Account, Category, Transaction


class AccountForm(forms.ModelForm):
    class Meta:
        model = Account
        fields = ["kind", "name", "bank_name", "iban", "opening_balance", "is_active"]

    def clean_iban(self):
        return validate_iban(self.cleaned_data.get("iban"))


class CategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ["name", "kind"]

    def __init__(self, *args, company, **kwargs):
        super().__init__(*args, **kwargs)
        self.company = company

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("name") and cleaned.get("kind"):
            if Category.objects.filter(company=self.company, name__iexact=cleaned["name"], kind=cleaned["kind"]).exclude(pk=self.instance.pk).exists():
                raise forms.ValidationError("Bu kategori zaten var.")
        return cleaned


class InvoiceSelect(forms.Select):
    """Fatura seçeneklerine cari ve kalan tutar bilgisini ekler (JS ile süzmek için)."""

    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        option = super().create_option(name, value, label, selected, index, subindex, attrs)
        inst = getattr(value, "instance", None)
        if inst is not None:
            option["attrs"]["data-contact"] = str(inst.contact_id)
            option["attrs"]["data-remaining"] = str(inst.remaining)
        return option


class TransactionForm(CreatableFormMixin, forms.ModelForm):
    """Tahsilat, ödeme, masraf ve diğer gelir için ortak form."""

    class Meta:
        model = Transaction
        fields = ["kind", "account", "contact", "invoice", "category", "date", "amount", "method", "description"]
        widgets = {"date": DateInput()}

    method = forms.ChoiceField(label="Ödeme şekli", choices=[c for c in Transaction.Method.choices if c[0] != "other"], initial="transfer")

    def __init__(self, *args, company, kind=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.company = company
        f = self.fields
        f["kind"].choices = [c for c in Transaction.Kind.choices if c[0] != Transaction.Kind.TRANSFER]
        if kind:  # tür sayfanın adresinden gelir (tahsilat, ödeme, masraf, gelir), formda gizli
            f["kind"].initial = kind
            f["kind"].widget = forms.HiddenInput()

        # Seçim listelerinde yalnızca bu şirketin kayıtları görünür
        f["account"].queryset = Account.objects.filter(company=company, is_active=True)
        f["contact"].queryset = Contact.objects.filter(company=company)
        f["invoice"].queryset = Invoice.objects.filter(company=company, status=Invoice.Status.ACTIVE).select_related("contact")
        categories = Category.objects.filter(company=company)
        if kind == Transaction.Kind.EXPENSE:
            categories = categories.filter(kind=Category.Kind.EXPENSE)
        elif kind == Transaction.Kind.INCOME:
            categories = categories.filter(kind=Category.Kind.INCOME)
        f["category"].queryset = categories

        f["account"].empty_label = "Hesap seçin"
        f["contact"].empty_label = "Cari seçin"
        f["invoice"].empty_label = "Faturaya bağlama (isteğe bağlı)"
        f["category"].empty_label = "Kategori seçin"
        f["invoice"].widget = InvoiceSelect(choices=f["invoice"].choices)
        f["invoice"].label_from_instance = lambda i: f"{i.number} · {i.contact.name} · kalan {i.remaining} ₺"
        if kind in (Transaction.Kind.EXPENSE, Transaction.Kind.INCOME):
            f["category"].required = True
        if kind in (Transaction.Kind.COLLECTION, Transaction.Kind.PAYMENT):
            f["contact"].required = True

        # 'Diğer (kendim yazacağım)': listede olmayan değer yazılınca kaydı oluşturulur
        contact_kind = {Transaction.Kind.COLLECTION: Contact.Kind.CUSTOMER, Transaction.Kind.PAYMENT: Contact.Kind.SUPPLIER}.get(kind, Contact.Kind.BOTH)
        cat_kind = Category.Kind.INCOME if kind == Transaction.Kind.INCOME else Category.Kind.EXPENSE
        self.make_creatable("account", lambda t: get_or_create_named(Account, company, t, kind=Account.guess_kind(t)), "Yeni hesap adı (ör. Ziraat TL, Cep kasası)")
        self.make_creatable("contact", lambda t: get_or_create_named(Contact, company, t, kind=contact_kind), "Yeni carinin adını yazın")
        self.make_creatable("category", lambda t: get_or_create_named(Category, company, t, kind=cat_kind), "Yeni kategori adını yazın")
        self.make_creatable("method", lambda t: t[:30], "Ödeme şeklini yazın (ör. Çek, Senet, Mahsup)")

    def clean(self):
        """Tutarlılık kuralları: tahsilat satış, ödeme alış faturasına bağlanır; fatura kalanı aşılamaz."""
        cleaned = super().clean()
        kind, contact, invoice, category = cleaned.get("kind"), cleaned.get("contact"), cleaned.get("invoice"), cleaned.get("category")
        if kind in (Transaction.Kind.COLLECTION, Transaction.Kind.PAYMENT):
            if not contact:
                self.add_error("contact", "Tahsilat ve ödemede cari seçilmelidir.")
            if invoice:
                expected = Invoice.Kind.SALES if kind == Transaction.Kind.COLLECTION else Invoice.Kind.PURCHASE
                if invoice.kind != expected:
                    self.add_error("invoice", "Tahsilat satış, ödeme alış faturasına bağlanabilir.")
                elif contact and invoice.contact_id != contact.pk:
                    self.add_error("invoice", "Fatura seçilen cariye ait değil.")
                else:
                    already = invoice.paid_amount - (self.instance.amount if self.instance.pk and self.instance.invoice_id == invoice.pk else 0)
                    if cleaned.get("amount") and cleaned["amount"] > invoice.total - already:
                        self.add_error("amount", f"Tutar fatura kalanını ({invoice.total - already} ₺) aşıyor.")
            if category:
                cleaned["category"] = None
        else:
            if invoice:
                self.add_error("invoice", "Masraf/diğer gelir faturaya bağlanamaz.")
            if not category:
                self.add_error("category", "Kategori seçin.")
            elif kind == Transaction.Kind.EXPENSE and category.kind != Category.Kind.EXPENSE:
                self.add_error("category", "Gider kategorisi seçin.")
            elif kind == Transaction.Kind.INCOME and category.kind != Category.Kind.INCOME:
                self.add_error("category", "Gelir kategorisi seçin.")
        return cleaned


class TransferForm(forms.Form):
    source = forms.ModelChoiceField(label="Çıkış hesabı", queryset=Account.objects.none())
    target = forms.ModelChoiceField(label="Giriş hesabı", queryset=Account.objects.none())
    date = forms.DateField(label="Tarih", widget=DateInput())
    amount = forms.DecimalField(label="Tutar", max_digits=14, decimal_places=2, min_value=Decimal("0.01"))
    description = forms.CharField(label="Açıklama", max_length=255, required=False)

    def __init__(self, *args, company, **kwargs):
        super().__init__(*args, **kwargs)
        qs = Account.objects.filter(company=company, is_active=True)
        self.fields["source"].queryset = qs
        self.fields["target"].queryset = qs

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("source") and cleaned.get("source") == cleaned.get("target"):
            raise forms.ValidationError("Çıkış ve giriş hesabı aynı olamaz.")
        return cleaned
