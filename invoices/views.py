"""Satış ve alış faturaları: liste, ekle/düzenle, tahsilat/ödeme, iptal, sil, belge indirme."""
import datetime

from django.contrib import messages
from django.db import transaction as db_tx
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from core.audit import log_action
from core.crud import get_scoped
from core.crypto import delete_encrypted_file, read_encrypted_file, save_encrypted_file
from core.models import AuditLog, money
from core.permissions import company_required
from core.utils import csv_response, paginate, tr_number
from finance.models import Transaction
from products.models import Product

from .forms import InvoiceFilterForm, InvoiceForm, LineFormSet, PaymentForm
from .models import Invoice

KIND_SLUGS = {"satis": Invoice.Kind.SALES, "alis": Invoice.Kind.PURCHASE}
SLUG_OF = {v: k for k, v in KIND_SLUGS.items()}


def _kind(slug):
    if slug not in KIND_SLUGS:
        raise Http404
    return KIND_SLUGS[slug]


def _filtered(request, kind):
    form = InvoiceFilterForm(request.GET or None, company=request.company)
    qs = form.apply(Invoice.objects.filter(company=request.company, kind=kind).select_related("contact", "category"))
    return form, qs


@company_required("view")
def invoice_list(request, slug):
    kind = _kind(slug)
    form, qs = _filtered(request, kind)
    active = [i for i in qs if i.status == Invoice.Status.ACTIVE]
    totals = {"total": money(sum((i.total for i in active), 0)), "paid": money(sum((i.paid_amount for i in active), 0))}
    totals["remaining"] = money(totals["total"] - totals["paid"])
    totals["overdue"] = money(sum((i.remaining for i in active if i.is_overdue), 0))
    page, querystring = paginate(request, qs)
    return render(request, "invoices/list.html", {"form": form, "page": page, "totals": totals, "kind": kind, "slug": slug,
                                                  "querystring": querystring})


@company_required("view")
def invoice_export(request, slug):
    kind = _kind(slug)
    _, qs = _filtered(request, kind)
    log_action(request, AuditLog.Action.EXPORT, f"{qs.count()} {slug} faturası CSV")
    return csv_response(f"{slug}-faturalari", ["Fatura No", "Belge", "Tarih", "Vade", "Cari", "Kategori", "Ara toplam", "İskonto", "KDV", "Genel toplam", "Ödenen", "Kalan", "Durum"],
                        [[i.number, i.get_doc_type_display(), i.issue_date.isoformat(), i.due_date.isoformat() if i.due_date else "", i.contact.name, i.category.name,
                          tr_number(i.subtotal), tr_number(i.discount_total), tr_number(i.vat_total), tr_number(i.total), tr_number(i.paid_amount),
                          tr_number(i.remaining), i.payment_state_label] for i in qs])


def _product_data(company):
    """Faturada ürün seçilince fiyat/KDV/birimi otomatik doldurmak için (invoice_form.js okur)."""
    return {p.pk: {"name": p.name, "unit": p.unit, "sale": str(p.sale_price), "purchase": str(p.purchase_price), "vat": str(p.vat_rate)}
            for p in Product.objects.filter(company=company, is_active=True)}


def _handle_file(form, invoice):
    """Yüklenen belgeyi şifreleyip saklar; eskisi varsa ve değiştiyse/silindiyse diskten de siler."""
    f = form.cleaned_data.get("file")
    if form.cleaned_data.get("remove_file") or f:
        delete_encrypted_file(invoice.attachment)
        invoice.attachment = invoice.attachment_name = invoice.attachment_type = ""
    if f:
        invoice.attachment = save_encrypted_file(f)
        invoice.attachment_name = f.name[:255]
        invoice.attachment_type = f.validated_content_type


def _edit(request, invoice, kind):
    """Yeni fatura ve düzenleme için ortak akış: başlık formu + kalemler (formset) tek işlemde kaydedilir."""
    creating = invoice.pk is None
    form = InvoiceForm(request.POST or None, request.FILES or None, instance=invoice, company=request.company,
                       initial={"kind": kind} if creating else None)
    formset = LineFormSet(request.POST or None, instance=invoice, prefix="lines", form_kwargs={"company": request.company})
    if request.method == "POST" and form.is_valid() and formset.is_valid():
        with db_tx.atomic():
            inv = form.save(commit=False)
            if creating:
                inv.company, inv.created_by = request.company, request.user
            if not inv.number:
                inv.number = Invoice.next_number(request.company, inv.kind, inv.issue_date.year)
            if not inv.due_date and inv.contact.payment_term_days:
                inv.due_date = inv.issue_date + datetime.timedelta(days=inv.contact.payment_term_days)
            _handle_file(form, inv)
            inv.save()
            formset.instance = inv
            formset.save()
            inv.recalculate()
            if inv.total < inv.paid_amount:  # toplam, yapılmış ödemelerin altına inemez: hepsini geri al
                db_tx.set_rollback(True)
                messages.error(request, f"Fatura toplamı, yapılmış ödemelerin ({inv.paid_amount} ₺) altına inemez.")
                return redirect("invoices:edit", pk=invoice.pk)
        log_action(request, AuditLog.Action.CREATE if creating else AuditLog.Action.UPDATE, f"fatura #{inv.pk} {inv.number}")
        messages.success(request, f"{inv.number} numaralı fatura kaydedildi.")
        return redirect("invoices:detail", pk=inv.pk)
    # Birim önerileri: hazır birimler + şirketin ürünlerinde kullandığı birimler
    units = {u for u, _ in Product.Unit.choices} | set(Product.objects.filter(company=request.company).values_list("unit", flat=True))
    return render(request, "invoices/form.html", {
        "form": form, "formset": formset, "kind": kind, "invoice": invoice if not creating else None,
        "title": ("Yeni " if creating else "") + ("satış faturası" if kind == Invoice.Kind.SALES else "alış faturası"),
        "product_data": _product_data(request.company),
        "units": sorted(units), "price_key": "sale" if kind == Invoice.Kind.SALES else "purchase",
    })


@company_required("edit")
def invoice_create(request, slug):
    kind = _kind(slug)
    invoice = Invoice(kind=kind)
    if request.GET.get("cari", "").isdigit():
        invoice.contact_id = int(request.GET["cari"])
    return _edit(request, invoice, kind)


@company_required("edit")
def invoice_edit(request, pk):
    invoice = get_scoped(Invoice, request, pk)
    if invoice.status == Invoice.Status.CANCELLED:
        messages.error(request, "İptal edilmiş fatura düzenlenemez.")
        return redirect("invoices:detail", pk=pk)
    return _edit(request, invoice, invoice.kind)


@company_required("view")
def invoice_detail(request, pk):
    invoice = get_scoped(Invoice, request, pk)
    payment_form = None
    if request.membership.can_edit and invoice.remaining > 0:
        payment_form = PaymentForm(company=request.company, invoice=invoice, initial={"amount": invoice.remaining, "date": timezone.localdate()})
    return render(request, "invoices/detail.html", {"invoice": invoice, "lines": invoice.lines.select_related("product"),
                                                    "payments": invoice.transactions.select_related("account"), "payment_form": payment_form,
                                                    "slug": SLUG_OF[invoice.kind]})


@company_required("view")
def invoice_print(request, pk):
    invoice = get_scoped(Invoice, request, pk)
    return render(request, "invoices/print.html", {"invoice": invoice, "lines": invoice.lines.all(), "company": request.company})


@company_required("edit")
@require_POST
def invoice_pay(request, pk):
    invoice = get_scoped(Invoice, request, pk)
    form = PaymentForm(request.POST, company=request.company, invoice=invoice)
    if invoice.status == Invoice.Status.ACTIVE and form.is_valid():
        d = form.cleaned_data
        kind = Transaction.Kind.COLLECTION if invoice.kind == Invoice.Kind.SALES else Transaction.Kind.PAYMENT
        # 'Diğer' ile yazılan hesap yeni hesap olarak oluşturulmuş olabilir
        with db_tx.atomic():
            t = Transaction.objects.create(company=request.company, kind=kind, account=d["account"], contact=invoice.contact, invoice=invoice,
                                           date=d["date"], amount=d["amount"], method=d["method"], created_by=request.user,
                                           description=d["description"] or f"{invoice.number} {'tahsilatı' if kind == 'collection' else 'ödemesi'}")
            invoice.refresh_paid()
        log_action(request, AuditLog.Action.CREATE, f"{t.get_kind_display()} #{t.pk} fatura #{invoice.pk} {t.amount}")
        messages.success(request, f"{t.get_kind_display()} kaydedildi.")
        if invoice.payment_state == "paid":
            return redirect(reverse("invoices:detail", args=[pk]) + "?odendi=1")
    else:
        for errors in form.errors.values():
            for e in errors:
                messages.error(request, e)
    return redirect("invoices:detail", pk=pk)


@company_required("edit")
@require_POST
def invoice_cancel(request, pk):
    invoice = get_scoped(Invoice, request, pk)
    if invoice.paid_amount > 0:
        messages.error(request, "Tahsilat/ödeme yapılmış fatura iptal edilemez. Önce hareketleri silin.")
    elif invoice.status == Invoice.Status.ACTIVE:
        invoice.status = Invoice.Status.CANCELLED
        invoice.save(update_fields=["status", "updated_at"])
        log_action(request, AuditLog.Action.UPDATE, f"fatura #{invoice.pk} iptal")
        messages.success(request, "Fatura iptal edildi.")
    return redirect("invoices:detail", pk=pk)


@company_required("edit")
def invoice_delete(request, pk):
    invoice = get_scoped(Invoice, request, pk)
    slug = SLUG_OF[invoice.kind]
    if invoice.transactions.exists():
        messages.error(request, "Bu faturaya bağlı tahsilat/ödeme var. Önce hareketleri silin.")
        return redirect("invoices:detail", pk=pk)
    if request.method == "POST":
        label = f"fatura #{invoice.pk} {invoice.number}"
        delete_encrypted_file(invoice.attachment)
        invoice.delete()
        log_action(request, AuditLog.Action.DELETE, label)
        messages.success(request, "Fatura silindi.")
        return redirect("invoices:list", slug=slug)
    return render(request, "core/confirm_delete.html", {"object": invoice, "cancel_url": reverse("invoices:detail", args=[pk])})


@company_required("view")
def invoice_file(request, pk):
    invoice = get_scoped(Invoice, request, pk)
    if not invoice.attachment:
        raise Http404
    try:
        data = read_encrypted_file(invoice.attachment)
    except FileNotFoundError:
        raise Http404
    log_action(request, AuditLog.Action.DOWNLOAD, f"fatura #{invoice.pk} belge")
    ext = {"application/pdf": ".pdf", "image/png": ".png", "image/jpeg": ".jpg", "application/xml": ".xml"}.get(invoice.attachment_type, "")
    response = HttpResponse(data, content_type=invoice.attachment_type or "application/octet-stream")
    response["Content-Disposition"] = f'attachment; filename="fatura-{invoice.pk}{ext}"'
    return response
