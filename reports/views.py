import datetime

from django.shortcuts import render
from django.utils import timezone

from core.permissions import company_required
from core.utils import parse_date
from invoices.models import Invoice

from . import services as s


@company_required("view")
def dashboard(request):
    """Genel durum: Kasa + Alacak − Borç = Net durum, grafikler ve vadesi gelenler."""
    c = request.company
    today = timezone.localdate()
    month_start = today.replace(day=1)
    year_start = today.replace(month=1, day=1)
    accounts, cash = s.cash_position(c)
    receivable, payable = s.receivables_payables(c)
    overdue_rec, overdue_rec_n = s.overdue_total(c, Invoice.Kind.SALES)
    overdue_pay, overdue_pay_n = s.overdue_total(c, Invoice.Kind.PURCHASE)
    month = s.period_summary(c, month_start, today)
    pl = s.profit_loss(c, year_start, today)
    aging_rec, aging_pay = s.aging(c, Invoice.Kind.SALES), s.aging(c, Invoice.Kind.PURCHASE)
    expenses = s.category_breakdown(c, year_start, today)
    ctx = {
        "today": today, "month_name": s.MONTHS_TR[today.month - 1],
        "cash": cash, "accounts": accounts, "receivable": receivable, "payable": payable,
        "net_position": cash + receivable - payable,
        "overdue_rec": overdue_rec, "overdue_rec_n": overdue_rec_n, "overdue_pay": overdue_pay, "overdue_pay_n": overdue_pay_n,
        "month": month, "pl": pl,
        "upcoming_rec": s.upcoming(c, Invoice.Kind.SALES), "upcoming_pay": s.upcoming(c, Invoice.Kind.PURCHASE),
        "top_customers": s.top_contacts(c, Invoice.Kind.SALES, year_start, today),
        "aging_rec": aging_rec,
        # Grafik verisi şablona JSON olarak gömülür, dashboard.js okur
        "chart_data": {
            "monthly": s.monthly_series(c, today),
            "expense_categories": expenses,
            "aging": {"labels": [b["label"] for b in aging_rec],
                      "receivable": [float(b["amount"]) for b in aging_rec],
                      "payable": [float(b["amount"]) for b in aging_pay]},
        },
        "has_data": Invoice.objects.filter(company=c).exists(),
        "expense_list": _with_ratio(expenses),
    }
    return render(request, "reports/dashboard.html", ctx)


def _with_ratio(d, limit=7):
    """Gider listesindeki çubuk genişlikleri (en büyüğe oran) ve yüzdeler."""
    items = list(zip(d["labels"], d["values"]))[:limit]
    top = items[0][1] if items else 0
    total = sum(d["values"]) or 1
    return [{"name": n, "value": v, "w": round(v / top, 4) if top else 0, "pct": round(v / total * 100)} for n, v in items]


PRESETS = {
    "bu-ay": "Bu ay", "gecen-ay": "Geçen ay", "bu-ceyrek": "Bu çeyrek", "bu-yil": "Bu yıl", "gecen-yil": "Geçen yıl",
}


def _period(request):
    """Rapor dönemi: elle girilen tarih aralığı ya da hazır seçenek (bu ay, bu yıl...)."""
    today = timezone.localdate()
    preset = request.GET.get("donem", "bu-yil")
    start, end = parse_date(request.GET.get("baslangic")), parse_date(request.GET.get("bitis"))
    if start and end and start <= end:
        return start, end, "ozel"
    if preset == "bu-ay":
        return today.replace(day=1), today, preset
    if preset == "gecen-ay":
        last = today.replace(day=1) - datetime.timedelta(days=1)
        return last.replace(day=1), last, preset
    if preset == "bu-ceyrek":
        q = (today.month - 1) // 3 * 3 + 1
        return today.replace(month=q, day=1), today, preset
    if preset == "gecen-yil":
        return datetime.date(today.year - 1, 1, 1), datetime.date(today.year - 1, 12, 31), preset
    return today.replace(month=1, day=1), today, "bu-yil"


@company_required("view")
def report_center(request):
    c = request.company
    start, end, preset = _period(request)
    return render(request, "reports/center.html", {
        "start": start, "end": end, "preset": preset, "presets": PRESETS,
        "pl": s.profit_loss(c, start, end), "vat": s.vat_report(c, start, end),
        "summary": s.period_summary(c, start, end),
        "aging_rec": s.aging(c, Invoice.Kind.SALES), "aging_pay": s.aging(c, Invoice.Kind.PURCHASE),
        "top_customers": s.top_contacts(c, Invoice.Kind.SALES, start, end, 10),
        "top_suppliers": s.top_contacts(c, Invoice.Kind.PURCHASE, start, end, 10),
    })
