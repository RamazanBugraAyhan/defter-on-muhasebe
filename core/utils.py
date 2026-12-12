import csv
import datetime

from django.core.paginator import Paginator
from django.http import HttpResponse
from django.utils import timezone


def csv_safe(value):
    """CSV/Excel formül enjeksiyonunu engeller: = + - @ ile başlayan hücrenin başına ' eklenir."""
    text = "" if value is None else str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


def tr_number(value):
    return str(value).replace(".", ",")


def csv_response(filename, header, rows):
    """Excel'in Türkçe açabileceği (UTF-8 BOM, ; ayraçlı) CSV indirme yanıtı."""
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}-{timezone.localdate():%Y%m%d}.csv"'
    response.write("﻿")
    writer = csv.writer(response, delimiter=";")
    writer.writerow(header)
    for row in rows:
        writer.writerow([csv_safe(c) if isinstance(c, str) else c for c in row])
    return response


def paginate(request, items, per_page=25):
    """Sayfalama. Dönen querystring, sayfa bağlantılarında mevcut filtreleri korumak içindir."""
    page = Paginator(items, per_page).get_page(request.GET.get("sayfa"))
    params = request.GET.copy()
    params.pop("sayfa", None)
    return page, params.urlencode()


def parse_date(value, default=None):
    try:
        return datetime.date.fromisoformat(value) if value else default
    except ValueError:
        return default
