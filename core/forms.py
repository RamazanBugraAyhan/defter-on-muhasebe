from django import forms
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import get_default_password_validators, validate_password

from .models import Company, Membership


def validate_tax_number(value):
    value = (value or "").strip()
    if value and (not value.isdigit() or len(value) not in (10, 11)):
        raise forms.ValidationError("Vergi no 10, TC kimlik no 11 haneli olmalıdır.")
    return value


def validate_iban(value):
    # Kopyala-yapıştırda gelen boşluk, tire, nokta ve görünmez karakterleri temizle
    value = "".join(ch for ch in (value or "") if ch.isalnum()).upper()
    if not value:
        return value
    if not value.startswith("TR"):
        raise forms.ValidationError("IBAN TR ile başlamalı. Örnek: TR33 0006 1005 1978 6457 8413 26")
    if len(value) != 26 or not value[2:].isdigit():
        raise forms.ValidationError(f"Türk IBAN'ı TR dahil 26 karakterdir, siz {len(value)} karakter girdiniz. Eksik veya fazla rakam olabilir.")
    # ISO 13616: TR'den sonraki 2 rakam, numaranın geri kalanından hesaplanan kontrol rakamıdır
    rearranged = value[4:] + value[:4]
    digits = "".join(str(int(ch, 36)) for ch in rearranged)
    if int(digits) % 97 != 1:
        raise forms.ValidationError("Bu IBAN'da bir rakam hatalı görünüyor (doğrulama rakamları tutmuyor). "
                                    "Bankanızın uygulamasından kopyalayıp tekrar yapıştırın.")
    return value


class CompanyForm(forms.ModelForm):
    class Meta:
        model = Company
        fields = ["name", "tax_office", "tax_number", "phone", "email", "address", "iban", "invoice_note"]
        widgets = {"address": forms.Textarea(attrs={"rows": 2}), "invoice_note": forms.Textarea(attrs={"rows": 2})}

    def clean_tax_number(self):
        return validate_tax_number(self.cleaned_data.get("tax_number"))

    def clean_iban(self):
        return validate_iban(self.cleaned_data.get("iban"))


def password_rules():
    """Şifre alanının altında listelenen kurallar (partials/field.html, static/js/password_rules.js)."""
    return [{"code": type(v).__name__, "text": v.get_help_text(), "min": getattr(v, "min_length", "")}
            for v in get_default_password_validators()]


def email_taken(email, exclude_user=None):
    qs = User.objects.filter(email__iexact=email)
    if exclude_user is not None:
        qs = qs.exclude(pk=exclude_user.pk)
    return qs.exists()


class MemberCreateForm(forms.Form):
    username = forms.CharField(label="Kullanıcı adı", max_length=150)
    email = forms.EmailField(label="E-posta")
    password = forms.CharField(label="Geçici şifre", widget=forms.PasswordInput, strip=False, help_text="Kullanıcıya güvenli bir yoldan iletin.")
    role = forms.ChoiceField(label="Rol", choices=Membership.Role.choices)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["password"].rules = password_rules()

    def clean_username(self):
        username = self.cleaned_data["username"]
        if User.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError("Bu kullanıcı adı alınmış.")
        return username

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if email_taken(email):
            raise forms.ValidationError("Bu e-posta adresiyle kayıtlı bir kullanıcı zaten var.")
        return email

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("password"):
            try:
                validate_password(cleaned["password"], User(username=cleaned.get("username", ""), email=cleaned.get("email", "")))
            except forms.ValidationError as e:
                self.add_error("password", e)  # hata şifre alanının altında görünsün
        return cleaned


class MemberRoleForm(forms.ModelForm):
    class Meta:
        model = Membership
        fields = ["role"]
