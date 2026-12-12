from django import forms

from core.forms import validate_iban, validate_tax_number

from .models import Contact


class ContactForm(forms.ModelForm):
    class Meta:
        model = Contact
        fields = ["kind", "name", "code", "tax_office", "tax_number", "contact_person", "phone", "email", "city", "address",
                  "iban", "payment_term_days", "opening_balance", "notes", "is_active"]
        widgets = {"address": forms.Textarea(attrs={"rows": 2}), "notes": forms.Textarea(attrs={"rows": 2}),
                   "tax_number": forms.TextInput(attrs={"autocomplete": "off"}), "iban": forms.TextInput(attrs={"autocomplete": "off"})}

    def __init__(self, *args, company, **kwargs):
        super().__init__(*args, **kwargs)
        self.company = company

    def clean_tax_number(self):
        return validate_tax_number(self.cleaned_data.get("tax_number"))

    def clean_iban(self):
        return validate_iban(self.cleaned_data.get("iban"))

    def clean_code(self):
        code = self.cleaned_data.get("code", "").strip()
        if code:
            qs = Contact.objects.filter(company=self.company, code__iexact=code)
            if self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise forms.ValidationError("Bu cari kodu zaten kullanılıyor.")
        return code
