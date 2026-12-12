from decimal import Decimal, InvalidOperation

from django import template
from django.utils.html import format_html

register = template.Library()


@register.simple_tag
def icon(name, cls=""):
    return format_html('<svg class="ic {}" aria-hidden="true"><use href="#i-{}"></use></svg>', cls, name)


@register.filter
def tl(value, digits=2):
    """1234567.8 -> 1.234.567,80"""
    try:
        d = Decimal(value or 0)
    except (InvalidOperation, TypeError, ValueError):
        return value
    neg = d < 0
    s = f"{abs(d):,.{int(digits)}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return ("−" if neg else "") + s


@register.filter
def qty(value):
    try:
        d = Decimal(value or 0).normalize()
    except (InvalidOperation, TypeError, ValueError):
        return value
    s = f"{d:f}"
    return s.replace(".", ",")


@register.filter
def sign_class(value):
    try:
        v = Decimal(value or 0)
    except (InvalidOperation, TypeError, ValueError):
        return ""
    return "pos" if v > 0 else "neg" if v < 0 else "zero"
