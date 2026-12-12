"""Cari bakiye ve ekstre hesapları.

İşaret kuralı: pozitif bakiye = cari bize borçlu (alacağımız var), negatif = biz cariye borçluyuz.
Borç (debit): satış faturası, cariye yaptığımız ödeme.  Alacak (credit): alış faturası, cariden tahsilat.
"""
from decimal import Decimal

from django.db.models import DecimalField, OuterRef, Subquery, Sum, Value
from django.db.models.functions import Coalesce

from core.models import money
from finance.models import Transaction
from invoices.models import Invoice

ZERO = Value(Decimal("0"), output_field=DecimalField(max_digits=16, decimal_places=2))


def _sum_sub(model, filters, field="amount"):
    qs = model.objects.filter(contact=OuterRef("pk"), **filters).values("contact").annotate(s=Sum(field)).values("s")
    return Coalesce(Subquery(qs, output_field=DecimalField(max_digits=16, decimal_places=2)), ZERO)


def with_balances(qs):
    """Her cariye satış/alış toplamı ve tahsilat/ödeme toplamını tek sorguda ekler."""
    active = {"status": Invoice.Status.ACTIVE}
    return qs.annotate(
        sales_total=_sum_sub(Invoice, {**active, "kind": Invoice.Kind.SALES}, "total"),
        purchase_total=_sum_sub(Invoice, {**active, "kind": Invoice.Kind.PURCHASE}, "total"),
        collected=_sum_sub(Transaction, {"kind": Transaction.Kind.COLLECTION}),
        paid=_sum_sub(Transaction, {"kind": Transaction.Kind.PAYMENT}),
    )


def annotated_balance(c):
    """Bakiye = açılış + satışlar − tahsilatlar − alışlar + ödemeler (with_balances ile gelen cari için)."""
    return money(c.opening_balance + c.sales_total - c.collected - c.purchase_total + c.paid)


def balance_of(contact):
    """Tek bir carinin güncel bakiyesi."""
    return annotated_balance(with_balances(type(contact).objects.filter(pk=contact.pk)).get())


def statement(contact, start=None, end=None):
    """Tarih sıralı ekstre satırları ve yürüyen bakiye."""
    rows = []
    invoices = contact.invoices.filter(status=Invoice.Status.ACTIVE)
    txs = contact.transactions.filter(kind__in=[Transaction.Kind.COLLECTION, Transaction.Kind.PAYMENT]).select_related("account")
    for inv in invoices:
        debit = inv.total if inv.kind == Invoice.Kind.SALES else Decimal("0")
        credit = inv.total if inv.kind == Invoice.Kind.PURCHASE else Decimal("0")
        rows.append({"date": inv.issue_date, "type": f"{inv.get_kind_display()} faturası", "ref": inv.number,
                     "description": inv.description, "debit": debit, "credit": credit, "due": inv.due_date, "obj": inv, "is_invoice": True, "sort": (inv.issue_date, 0, inv.pk)})
    for t in txs:
        debit = t.amount if t.kind == Transaction.Kind.PAYMENT else Decimal("0")
        credit = t.amount if t.kind == Transaction.Kind.COLLECTION else Decimal("0")
        rows.append({"date": t.date, "type": t.get_kind_display(), "ref": t.account.name, "description": t.description,
                     "debit": debit, "credit": credit, "due": None, "obj": t, "is_invoice": False, "sort": (t.date, 1, t.pk)})
    rows.sort(key=lambda r: r["sort"])

    opening = contact.opening_balance
    running = opening
    result = []
    for r in rows:
        if start and r["date"] < start:
            opening += r["debit"] - r["credit"]
            running = opening
            continue
        if end and r["date"] > end:
            continue
        running += r["debit"] - r["credit"]
        r["balance"] = money(running)
        result.append(r)
    return {"opening": money(opening), "rows": result, "closing": money(running),
            "debit_total": money(sum(r["debit"] for r in result)), "credit_total": money(sum(r["credit"] for r in result))}
