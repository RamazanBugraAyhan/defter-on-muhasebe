"""Kasa/banka hesapları, para hareketleri, virman ve gelir/gider kategorileri."""
import uuid

from django.contrib import messages
from django.db import transaction as db_tx
from django.db.models import Q
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone

from core.audit import log_action
from core.crud import delete_view, form_view, get_scoped
from core.models import AuditLog, money
from core.permissions import company_required
from core.utils import csv_response, paginate, parse_date, tr_number

from .forms import AccountForm, CategoryForm, TransactionForm, TransferForm
from .models import Account, Category, Transaction


@company_required("view")
def account_list(request):
    accounts = list(Account.objects.filter(company=request.company))
    for a in accounts:
        a.current = a.balance()
    total = money(sum((a.current for a in accounts if a.kind != Account.Kind.CARD), 0))
    return render(request, "finance/accounts.html", {"accounts": accounts, "total": total})


@company_required("edit")
def account_create(request):
    return form_view(request, AccountForm, "core/simple_form.html", reverse("finance:accounts"), title="Yeni kasa / banka hesabı",
                     extra={"back": reverse("finance:accounts")})


@company_required("edit")
def account_edit(request, pk):
    return form_view(request, AccountForm, "core/simple_form.html", reverse("finance:accounts"), instance=get_scoped(Account, request, pk),
                     title="Hesabı düzenle", extra={"back": reverse("finance:accounts")})


@company_required("edit")
def account_delete(request, pk):
    return delete_view(request, get_scoped(Account, request, pk), reverse("finance:accounts"), "Bu hesapta hareket olduğu için silinemez. Pasif yapabilirsiniz.")


def _transactions(request):
    """Adres çubuğundaki filtrelere (hesap, tür, arama, tarih) göre para hareketleri."""
    qs = Transaction.objects.filter(company=request.company).select_related("account", "contact", "invoice", "category")
    g = request.GET
    if g.get("hesap", "").isdigit():
        qs = qs.filter(account_id=int(g["hesap"]))
    if g.get("tur") in Transaction.Kind.values:
        qs = qs.filter(kind=g["tur"])
    if g.get("q"):
        qs = qs.filter(Q(description__icontains=g["q"]) | Q(contact__name__icontains=g["q"]))
    start, end = parse_date(g.get("baslangic")), parse_date(g.get("bitis"))
    if start:
        qs = qs.filter(date__gte=start)
    if end:
        qs = qs.filter(date__lte=end)
    return qs


@company_required("view")
def transaction_list(request):
    qs = _transactions(request)
    if request.GET.get("format") == "csv":
        log_action(request, AuditLog.Action.EXPORT, f"{qs.count()} hareket CSV")
        return csv_response("hareketler", ["Tarih", "Tür", "Hesap", "Cari", "Fatura", "Kategori", "Açıklama", "Giriş", "Çıkış"],
                            [[t.date.isoformat(), t.get_kind_display(), t.account.name, t.contact.name if t.contact else "",
                              t.invoice.number if t.invoice else "", t.category.name if t.category else "", t.description,
                              tr_number(t.amount) if t.direction == "in" else "", tr_number(t.amount) if t.direction == "out" else ""] for t in qs])
    page, querystring = paginate(request, qs, 30)
    return render(request, "finance/transactions.html", {
        "page": page, "querystring": querystring, "accounts": Account.objects.filter(company=request.company),
        "kinds": Transaction.Kind.choices, "g": request.GET})


KIND_TITLES = {"collection": "Tahsilat al", "payment": "Ödeme yap", "expense": "Masraf gir", "income": "Diğer gelir gir"}


@company_required("edit")
def transaction_create(request, kind):
    if kind not in KIND_TITLES:
        kind = "expense"
    initial = {"kind": kind, "date": timezone.localdate()}
    if request.GET.get("cari", "").isdigit():
        initial["contact"] = int(request.GET["cari"])
    form = TransactionForm(request.POST or None, company=request.company, kind=kind, initial=initial)
    if request.method == "POST" and form.is_valid():
        with db_tx.atomic():
            t = form.save(commit=False)
            t.company, t.created_by, t.kind = request.company, request.user, kind
            t.save()
            if t.invoice:
                t.invoice.refresh_paid()
        log_action(request, AuditLog.Action.CREATE, f"{t.get_kind_display()} #{t.pk} {t.amount}")
        messages.success(request, f"{t.get_kind_display()} kaydedildi.")
        return redirect("finance:transactions")
    return render(request, "finance/transaction_form.html", {"form": form, "title": KIND_TITLES[kind], "kind": kind})


@company_required("edit")
def transaction_delete(request, pk):
    t = get_scoped(Transaction, request, pk)
    if request.method == "POST":
        invoice = t.invoice
        label = f"{t.get_kind_display()} #{t.pk} {t.amount}"
        with db_tx.atomic():
            if t.transfer_group:  # virmanda iki bacak birlikte silinir
                Transaction.objects.filter(company=request.company, transfer_group=t.transfer_group).delete()
            else:
                t.delete()
            if invoice:
                invoice.refresh_paid()
        log_action(request, AuditLog.Action.DELETE, label)
        messages.success(request, "Hareket silindi.")
        return redirect("finance:transactions")
    return render(request, "core/confirm_delete.html", {"object": t, "cancel_url": reverse("finance:transactions")})


@company_required("edit")
def transfer_create(request):
    form = TransferForm(request.POST or None, company=request.company, initial={"date": timezone.localdate()})
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        group = uuid.uuid4()  # virmanın iki bacağı (çıkış + giriş) aynı grup kimliğiyle bağlanır
        with db_tx.atomic():
            for account, direction in ((d["source"], Transaction.Direction.OUT), (d["target"], Transaction.Direction.IN)):
                t = Transaction(company=request.company, kind=Transaction.Kind.TRANSFER, account=account, date=d["date"], amount=d["amount"],
                                description=d["description"] or f"Virman: {d['source']} → {d['target']}", transfer_group=group, created_by=request.user)
                t.direction = direction
                t.save()
        log_action(request, AuditLog.Action.CREATE, f"virman {d['amount']} {d['source']} -> {d['target']}")
        messages.success(request, "Virman kaydedildi.")
        return redirect("finance:accounts")
    return render(request, "core/simple_form.html", {"form": form, "title": "Hesaplar arası virman", "back": reverse("finance:accounts")})


@company_required("view")
def category_list(request):
    form = CategoryForm(request.POST or None, company=request.company)
    if request.method == "POST":
        if not request.membership.can_edit:
            return redirect("finance:categories")
        if form.is_valid():
            c = form.save(commit=False)
            c.company = request.company
            c.save()
            log_action(request, AuditLog.Action.CREATE, f"kategori {c.name}")
            messages.success(request, "Kategori eklendi.")
            return redirect("finance:categories")
    cats = Category.objects.filter(company=request.company)
    return render(request, "finance/categories.html", {"form": form, "income": cats.filter(kind="income"), "expense": cats.filter(kind="expense")})


@company_required("edit")
def category_delete(request, pk):
    return delete_view(request, get_scoped(Category, request, pk), reverse("finance:categories"), "Bu kategori kullanıldığı için silinemez.")
