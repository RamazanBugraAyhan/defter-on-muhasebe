from django import forms
from django.contrib.auth import password_validation
from django.contrib.auth.forms import PasswordChangeForm, UserCreationForm
from django.contrib.auth.models import User


class PasswordRulesMixin:
    """Şifre kuralı hataları, yazılan ilk şifre alanının altında görünsün (Django onay alanına koyuyordu).

    İlk şifre alanı, kuralları listeleyen bir yardım metni taşır (şablonda canlı kontrol listesi olur).
    """

    password_field = "password1"
    confirm_field = "password2"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        first, second = self.fields[self.password_field], self.fields[self.confirm_field]
        first.help_text = ""
        first.rules = [
            {"code": type(v).__name__, "text": v.get_help_text(), "min": getattr(v, "min_length", "")}
            for v in password_validation.get_default_password_validators()
        ]
        second.help_text = ""
        self.error_messages = {**self.error_messages, "password_mismatch": "İki şifre birbirinin aynısı değil."}

    def validate_password_for_user(self, user, password_field_name=None):
        super().validate_password_for_user(user, self.password_field)


class RegisterForm(PasswordRulesMixin, UserCreationForm):
    email = forms.EmailField(label="E-posta", required=True)
    company_name = forms.CharField(label="Şirket / işletme adı", max_length=200)

    class Meta:
        model = User
        fields = ("company_name", "username", "email")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].help_text = "Harf, rakam ve @ . + - _ kullanılabilir."
        self.fields["password1"].label = "Şifre"
        self.fields["password2"].label = "Şifre (tekrar)"

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("Bu e-posta adresi zaten kayıtlı.")
        return email


class SecurePasswordChangeForm(PasswordRulesMixin, PasswordChangeForm):
    password_field = "new_password1"
    confirm_field = "new_password2"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["old_password"].label = "Mevcut şifre"
        self.fields["new_password1"].label = "Yeni şifre"
        self.fields["new_password2"].label = "Yeni şifre (tekrar)"
        self.error_messages["password_incorrect"] = "Mevcut şifreniz yanlış girildi."
