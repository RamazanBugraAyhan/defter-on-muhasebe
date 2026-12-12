"""'Diğer (kendim yazacağım)' seçenekli açılır listeler.

Kullanıcı listede aradığını bulamazsa 'Diğer'i seçer, altında açılan kutuya yazar.
Yazılan değer (kategori, cari, hesap gibi) kaydedilir ve bir dahaki sefere listede çıkar.
"""
from django import forms
from django.utils.html import format_html
from django.utils.safestring import mark_safe

NEW = "__new__"
OTHER_LABEL = "Diğer (kendim yazacağım)…"


class CreatableSelect(forms.Select):
    """Normal açılır liste + sona 'Diğer' seçeneği + altında gizli yazı kutusu (app.js açar)."""

    def __init__(self, attrs=None, choices=(), placeholder="Yeni değeri yazın"):
        super().__init__(attrs, choices)
        self.placeholder = placeholder

    def render(self, name, value, attrs=None, renderer=None):
        selected = str(value) == NEW
        html = super().render(name, value, attrs, renderer)
        option = format_html('<option value="{}"{}>{}</option>', NEW, " selected" if selected else "", OTHER_LABEL)
        html = mark_safe(html.replace("</select>", option + "</select>"))
        typed = getattr(self, "typed_value", "") or ""
        field_id = (attrs or {}).get("id", "")
        box = format_html(
            '<input type="text" name="{}" id="{}" value="{}" class="creatable-input" placeholder="{}" maxlength="200" aria-label="{}"{}>',
            f"{name}__new", f"{field_id}__new", typed, self.placeholder, self.placeholder, "" if selected else " hidden")
        return format_html('<div class="creatable">{}{}</div>', html, box)


class _CreatableMixin:
    """'Diğer' seçildiğinde (__new__) alanın normal doğrulamasını atlar; değer formda işlenir."""

    def to_python(self, value):
        if value == NEW:
            return NEW
        return super().to_python(value)

    def validate(self, value):
        if value == NEW:
            return
        super().validate(value)

    def clean(self, value):
        if value == NEW:
            return NEW
        return super().clean(value)


class CreatableModelChoiceField(_CreatableMixin, forms.ModelChoiceField):
    pass


class CreatableChoiceField(_CreatableMixin, forms.ChoiceField):
    pass


class CreatableFormMixin:
    """Formun __init__'inde self.make_creatable(alan_adı, oluşturucu) çağrılır.

    oluşturucu(text) -> kayıt (ModelChoice için) ya da metin (Choice için) döner.
    """

    def make_creatable(self, name, creator, placeholder="Yeni değeri yazın"):
        old = self.fields[name]
        kwargs = dict(label=old.label, required=old.required, help_text=old.help_text, initial=old.initial)
        if isinstance(old, forms.ModelChoiceField):
            field = CreatableModelChoiceField(queryset=old.queryset, empty_label=old.empty_label, widget=CreatableSelect(placeholder=placeholder), **kwargs)
        else:
            field = CreatableChoiceField(choices=old.choices, widget=CreatableSelect(placeholder=placeholder), **kwargs)
        field.widget.typed_value = self.data.get(self.add_prefix(name) + "__new", "") if self.is_bound else ""
        self.fields[name] = field
        self._creators = getattr(self, "_creators", {})
        self._creators[name] = creator

    def _clean_form(self):
        # Form doğrulanırken 'Diğer' seçilen her alan için yazılan metinden kayıt oluşturulur
        for name, creator in getattr(self, "_creators", {}).items():
            if self.cleaned_data.get(name) != NEW:
                continue
            text = " ".join((self.data.get(self.add_prefix(name) + "__new") or "").split())[:200]
            if not text:
                self.cleaned_data.pop(name, None)
                self.add_error(name, "'Diğer'i seçtiniz; lütfen yeni değeri yazın.")
                continue
            self.cleaned_data[name] = creator(text)
        super()._clean_form()
