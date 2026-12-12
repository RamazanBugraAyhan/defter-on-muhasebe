from django.db.models import Q
from django.shortcuts import render
from django.urls import reverse

from core.audit import log_action
from core.crud import delete_view, form_view, get_scoped
from core.models import AuditLog
from core.permissions import company_required
from core.utils import csv_response, paginate, parse_date, tr_number

from .forms import ContactForm
from .models import Contact
from .services import annotated_balance, balance_of, statement, with_balances


def _contacts(request):
    """Aranan/süzülen cariler, her birinin güncel bakiyesiyle (liste ve CSV ortak kullanır)."""
    qs = with_balances(Contact.objects.filter(company=request.company))
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(code__icontains=q) | Q(phone__icontains=q) | Q(email__icontains=q))
    kind = request.GET.get("tur")
    if kind == "customer":
        qs = qs.exclude(kind=Contact.Kind.SUPPLIER)
    elif kind == "supplier":
        qs = qs.exclude(kind=Contact.Kind.CUSTOMER)
    items = list(qs)
    for c in items:
        c.balance = annotated_balance(c)
    bal = request.GET.get("bakiye")
    if bal == "alacak":
        items = [c for c in items if c.balance > 0]
    elif bal == "borc":
        items = [c for c in items if c.balance < 0]
    return items


@company_required("view")
def contact_list(request):
    items = _contacts(request)
    receivable = sum((c.balance for c in items if c.balance > 0), 0)
    payable = -sum((c.balance for c in items if c.balance < 0), 0)
    page, querystring = paginate(request, items)
    return render(request, "contacts/list.html", {"page": page, "receivable": receivable, "payable": payable, "querystring": querystring})


@company_required("view")
def contact_export(request):
    items = _contacts(request)
    log_action(request, AuditLog.Action.EXPORT, f"{len(items)} cari CSV")
    return csv_response("cariler", ["Kod", "Ünvan", "Tür", "Telefon", "E-posta", "İl", "Bakiye"],
                        [[c.code, c.name, c.get_kind_display(), c.phone, c.email, c.city, tr_number(c.balance)] for c in items])


@company_required("view")
def contact_detail(request, pk):
    contact = get_scoped(Contact, request, pk)
    start, end = parse_date(request.GET.get("baslangic")), parse_date(request.GET.get("bitis"))
    st = statement(contact, start, end)
    if request.GET.get("format") == "csv":
        log_action(request, AuditLog.Action.EXPORT, f"cari ekstre #{contact.pk}")
        rows = [["", "Devir", "", "", "", "", tr_number(st["opening"])]]
        rows += [[r["date"].isoformat(), r["type"], r["ref"], r["description"], tr_number(r["debit"]), tr_number(r["credit"]), tr_number(r["balance"])] for r in st["rows"]]
        return csv_response(f"ekstre-{contact.pk}", ["Tarih", "İşlem", "Belge", "Açıklama", "Borç", "Alacak", "Bakiye"], rows)
    open_invoices = [i for i in contact.invoices.filter(status="active").order_by("due_date") if i.remaining > 0]
    return render(request, "contacts/detail.html", {"contact": contact, "st": st, "balance": balance_of(contact),
                                                    "open_invoices": open_invoices, "start": start, "end": end})


@company_required("view")
def contact_print(request, pk):
    contact = get_scoped(Contact, request, pk)
    start, end = parse_date(request.GET.get("baslangic")), parse_date(request.GET.get("bitis"))
    return render(request, "contacts/statement_print.html", {"contact": contact, "st": statement(contact, start, end), "start": start, "end": end})


@company_required("edit")
def contact_create(request):
    return form_view(request, ContactForm, "contacts/form.html", lambda o: reverse("contacts:detail", args=[o.pk]),
                     title="Yeni cari", company=request.company, initial={"kind": request.GET.get("tur") or "customer"})


@company_required("edit")
def contact_edit(request, pk):
    contact = get_scoped(Contact, request, pk)
    return form_view(request, ContactForm, "contacts/form.html", lambda o: reverse("contacts:detail", args=[o.pk]),
                     instance=contact, title="Cariyi düzenle", company=request.company)


@company_required("edit")
def contact_delete(request, pk):
    contact = get_scoped(Contact, request, pk)
    return delete_view(request, contact, reverse("contacts:list"), "Bu cariye ait fatura veya hareket olduğu için silinemez. Pasif yapabilirsiniz.")
