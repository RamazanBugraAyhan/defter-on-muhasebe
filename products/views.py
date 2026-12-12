from django.core.paginator import Paginator
from django.db.models import Count, Q, Sum
from django.shortcuts import render
from django.urls import reverse

from core.crud import delete_view, form_view, get_scoped
from core.permissions import company_required

from .forms import ProductForm
from .models import Product


@company_required("view")
def product_list(request):
    qs = Product.objects.filter(company=request.company).annotate(
        sold_qty=Sum("invoiceline__quantity", filter=Q(invoiceline__invoice__kind="sales", invoiceline__invoice__status="active")),
        line_count=Count("invoiceline")).order_by("name")
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(code__icontains=q))
    page = Paginator(qs, 25).get_page(request.GET.get("sayfa"))
    return render(request, "products/list.html", {"page": page, "q": q})


@company_required("edit")
def product_create(request):
    return form_view(request, ProductForm, "core/simple_form.html", reverse("products:list"), title="Yeni ürün / hizmet", company=request.company,
                     extra={"back": reverse("products:list")})


@company_required("edit")
def product_edit(request, pk):
    obj = get_scoped(Product, request, pk)
    return form_view(request, ProductForm, "core/simple_form.html", reverse("products:list"), instance=obj, title="Ürünü düzenle",
                     company=request.company, extra={"back": reverse("products:list")})


@company_required("edit")
def product_delete(request, pk):
    return delete_view(request, get_scoped(Product, request, pk), reverse("products:list"))
