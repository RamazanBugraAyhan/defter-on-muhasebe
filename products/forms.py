from django import forms

from core.fields import CreatableFormMixin

from .models import Product


class ProductForm(CreatableFormMixin, forms.ModelForm):
    class Meta:
        model = Product
        fields = ["kind", "code", "name", "unit", "sale_price", "purchase_price", "vat_rate", "is_active"]

    unit = forms.ChoiceField(label="Birim", choices=Product.Unit.choices, initial=Product.Unit.PIECE)

    def __init__(self, *args, company, **kwargs):
        super().__init__(*args, **kwargs)
        self.company = company
        units = list(Product.Unit.choices)
        used = Product.objects.filter(company=company).exclude(unit__in=[u for u, _ in units]).values_list("unit", flat=True).distinct()
        units += [(u, u) for u in used]
        if self.instance.pk and self.instance.unit not in dict(units):
            units.append((self.instance.unit, self.instance.unit))
        self.fields["unit"].choices = units
        self.make_creatable("unit", lambda t: t[:20], "Birimi yazın (ör. koli, ton, rulo)")

    def clean_code(self):
        code = self.cleaned_data.get("code", "").strip()
        if code:
            qs = Product.objects.filter(company=self.company, code__iexact=code)
            if self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise forms.ValidationError("Bu ürün kodu zaten kullanılıyor.")
        return code
