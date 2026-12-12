"""Raporlama hesapları: özet, aylık seriler, yaşlandırma, kâr-zarar, KDV, nakit akışı."""
import datetime
from collections import defaultdict
from decimal import Decimal

from django.db.models import F, Sum
from django.db.models.functions import TruncMonth
from django.utils import timezone

from contacts.models import Contact
from contacts.services import annotated_balance, with_balances
from core.models import money
from finance.models import Account, Transaction
from invoices.models import Invoice, InvoiceLine

MONTHS_TR = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]
MONTHS_SHORT = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"]
D0 = Decimal("0")


def month_starts(end, count):
    """end tarihinden geriye count ayın ilk günleri, eskiden yeniye."""
    y, m = end.year, end.month
    out = []
    for _ in range(count):
        out.append(datetime.date(y, m, 1))
        m -= 1
        if m == 0:
            m, y = 12, y - 1
    return out[::-1]


def active_invoices(company):
    return Invoice.objects.filter(company=company, status=Invoice.Status.ACTIVE)


def sum_field(qs, field):
    return money(qs.aggregate(s=Sum(field))["s"])


def period_summary(company, start, end):
    inv = active_invoices(company).filter(issue_date__gte=start, issue_date__lte=end)
    tx = Transaction.objects.filter(company=company, date__gte=start, date__lte=end)
    sales = sum_field(inv.filter(kind=Invoice.Kind.SALES), "total")
    purchases = sum_field(inv.filter(kind=Invoice.Kind.PURCHASE), "total")
    return {
        "sales": sales, "purchases": purchases,
        "collections": sum_field(tx.filter(kind=Transaction.Kind.COLLECTION), "amount"),
        "payments": sum_field(tx.filter(kind=Transaction.Kind.PAYMENT), "amount"),
        "expenses": sum_field(tx.filter(kind=Transaction.Kind.EXPENSE), "amount"),
        "other_income": sum_field(tx.filter(kind=Transaction.Kind.INCOME), "amount"),
    }


def cash_position(company):
    accounts = list(Account.objects.filter(company=company, is_active=True))
    for a in accounts:
        a.current = a.balance()
    return accounts, money(sum((a.current for a in accounts), D0))


def receivables_payables(company):
    contacts = list(with_balances(Contact.objects.filter(company=company)))
    rec = pay = D0
    for c in contacts:
        b = annotated_balance(c)
        if b > 0:
            rec += b
        else:
            pay -= b
    return money(rec), money(pay)


def overdue_total(company, kind):
    today = timezone.localdate()
    qs = active_invoices(company).filter(kind=kind, due_date__lt=today, paid_amount__lt=F("total"))
    return money(sum((i.total - i.paid_amount for i in qs), D0)), qs.count()


def monthly_series(company, end, count=12):
    """Genel durum grafiği için son 12 ayın satış, alış, gider, kâr ve nakit giriş/çıkış serileri."""
    months = month_starts(end, count)
    inv = (active_invoices(company).filter(issue_date__gte=months[0], issue_date__lte=end)
           .annotate(m=TruncMonth("issue_date")).values("m", "kind").annotate(net=Sum(F("subtotal") - F("discount_total"))))
    tx = (Transaction.objects.filter(company=company, date__gte=months[0], date__lte=end).exclude(kind=Transaction.Kind.TRANSFER)
          .annotate(m=TruncMonth("date")).values("m", "direction", "kind").annotate(s=Sum("amount")))
    sales, purchases, cin, cout, exp = (defaultdict(lambda: D0) for _ in range(5))
    for r in inv:
        (sales if r["kind"] == Invoice.Kind.SALES else purchases)[r["m"]] += r["net"] or D0
    for r in tx:
        (cin if r["direction"] == "in" else cout)[r["m"]] += r["s"] or D0
        if r["kind"] == Transaction.Kind.EXPENSE:
            exp[r["m"]] += r["s"] or D0
    f = lambda d: [float(money(d[m])) for m in months]
    s, p, e = f(sales), f(purchases), f(exp)
    return {
        "labels": [f"{MONTHS_SHORT[m.month - 1]} {str(m.year)[2:]}" for m in months],
        "sales": s, "purchases": p, "expenses": e,
        "profit": [round(a - b - c, 2) for a, b, c in zip(s, p, e)],
        "cash_in": f(cin), "cash_out": f(cout),
    }


def aging(company, kind):
    """Açık faturaların kalan tutarlarını vadesinden bu yana geçen güne göre gruplar."""
    today = timezone.localdate()
    labels = ["Vadesi gelmemiş", "1–30 gün", "31–60 gün", "61–90 gün", "90+ gün"]
    totals = [D0] * len(labels)
    for inv in active_invoices(company).filter(kind=kind, paid_amount__lt=F("total")):
        days = (today - inv.due_date).days if inv.due_date else 0
        idx = sum(days > limit for limit in (0, 30, 60, 90))  # 0 → gelmemiş, 1–30 → 1, ..., 90+ → 4
        totals[idx] += inv.total - inv.paid_amount
    return [{"label": label, "amount": money(t)} for label, t in zip(labels, totals)]


def category_breakdown(company, start, end):
    """Gider dağılımı: alış faturaları (KDV hariç) + masraflar."""
    data = defaultdict(lambda: D0)
    for r in (active_invoices(company).filter(kind=Invoice.Kind.PURCHASE, issue_date__gte=start, issue_date__lte=end)
              .values("category__name").annotate(s=Sum(F("subtotal") - F("discount_total")))):
        data[r["category__name"]] += r["s"] or D0
    for r in (Transaction.objects.filter(company=company, kind=Transaction.Kind.EXPENSE, date__gte=start, date__lte=end)
              .values("category__name").annotate(s=Sum("amount"))):
        data[r["category__name"] or "Diğer"] += r["s"] or D0
    items = sorted(data.items(), key=lambda kv: kv[1], reverse=True)
    return {"labels": [k for k, _ in items], "values": [float(money(v)) for _, v in items]}


def top_contacts(company, kind, start, end, limit=5):
    rows = (active_invoices(company).filter(kind=kind, issue_date__gte=start, issue_date__lte=end)
            .values("contact_id", "contact__name").annotate(s=Sum("total")).order_by("-s")[:limit])
    return [{"id": r["contact_id"], "name": r["contact__name"], "total": money(r["s"])} for r in rows]


def profit_loss(company, start, end):
    """Kâr-zarar: gelirler (satış faturaları + diğer gelir) − giderler (alış faturaları + masraflar), KDV hariç."""
    inv = active_invoices(company).filter(issue_date__gte=start, issue_date__lte=end)
    income = defaultdict(lambda: D0)
    expense = defaultdict(lambda: D0)
    for r in inv.values("kind", "category__name").annotate(s=Sum(F("subtotal") - F("discount_total"))):
        (income if r["kind"] == Invoice.Kind.SALES else expense)[r["category__name"]] += r["s"] or D0
    tx = Transaction.objects.filter(company=company, date__gte=start, date__lte=end, kind__in=[Transaction.Kind.EXPENSE, Transaction.Kind.INCOME])
    for r in tx.values("kind", "category__name").annotate(s=Sum("amount")):
        (income if r["kind"] == Transaction.Kind.INCOME else expense)[r["category__name"] or "Diğer"] += r["s"] or D0
    inc = sorted(((k, money(v)) for k, v in income.items()), key=lambda kv: -kv[1])
    exp = sorted(((k, money(v)) for k, v in expense.items()), key=lambda kv: -kv[1])
    ti, te = money(sum((v for _, v in inc), D0)), money(sum((v for _, v in exp), D0))
    return {"income": inc, "expense": exp, "income_total": ti, "expense_total": te, "net": money(ti - te),
            "margin": round(float((ti - te) / ti * 100), 1) if ti else None}


def vat_report(company, start, end):
    """KDV özeti: hesaplanan (satış) − indirilecek (alış) = ödenecek KDV, oran bazında."""
    lines = InvoiceLine.objects.filter(invoice__company=company, invoice__status=Invoice.Status.ACTIVE,
                                       invoice__issue_date__gte=start, invoice__issue_date__lte=end).select_related("invoice")
    rows = defaultdict(lambda: {"sales_base": D0, "sales_vat": D0, "purchase_base": D0, "purchase_vat": D0})
    for ln in lines:
        r = rows[ln.vat_rate]
        if ln.invoice.kind == Invoice.Kind.SALES:
            r["sales_base"] += ln.net
            r["sales_vat"] += ln.vat_amount
        else:
            r["purchase_base"] += ln.net
            r["purchase_vat"] += ln.vat_amount
    out = [{"rate": k, **{kk: money(vv) for kk, vv in v.items()}} for k, v in sorted(rows.items())]
    calc = money(sum((r["sales_vat"] for r in out), D0))
    ded = money(sum((r["purchase_vat"] for r in out), D0))
    return {"rows": out, "calculated": calc, "deductible": ded, "payable": money(calc - ded)}


def upcoming(company, kind, days=14, limit=8):
    """Önümüzdeki 14 gün içinde (veya geçmişte) vadesi gelen açık faturalar."""
    today = timezone.localdate()
    return list(active_invoices(company).filter(kind=kind, paid_amount__lt=F("total"), due_date__isnull=False,
                                                due_date__lte=today + datetime.timedelta(days=days))
                .select_related("contact").order_by("due_date")[:limit])
