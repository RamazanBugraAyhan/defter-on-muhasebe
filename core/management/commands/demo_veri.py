"""Demo şirket, kullanıcı ve 12 aylık örnek veri: python manage.py demo_veri"""
import datetime
import random
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from contacts.models import Contact
from core.models import Company, Membership
from core.setup import create_company_defaults
from finance.models import Account, Category, Transaction
from invoices.models import Invoice, InvoiceLine
from products.models import Product


class Command(BaseCommand):
    help = "Demo kullanıcı (demo / Demo-Sifre-2026!) ve örnek şirket verisi oluşturur."

    @transaction.atomic
    def handle(self, *args, **options):
        user, created = User.objects.get_or_create(username="demo", defaults={"email": "demo@example.com"})
        if created:
            user.set_password("Demo-Sifre-2026!")
            user.save()
        if Membership.objects.filter(user=user).exists():
            self.stdout.write("Demo veri zaten var.")
            return
        rng = random.Random(7)
        company = Company.objects.create(name="Anadolu Teknik Ltd. Şti.", tax_office="Kadıköy", tax_number="1234567890", phone="0216 555 00 00",
                                         email="info@anadoluteknik.example", address="Moda Cad. No:12\nKadıköy / İstanbul",
                                         iban="TR330006100519786457841326", invoice_note="Ödemelerinizi IBAN numaramıza fatura numarası ile yapınız.")
        Membership.objects.create(user=user, company=company, role=Membership.Role.OWNER)
        create_company_defaults(company)
        bank = Account.objects.create(company=company, kind=Account.Kind.BANK, name="İş Bankası TL", bank_name="Türkiye İş Bankası", opening_balance=Decimal("85000"))
        bank2 = Account.objects.create(company=company, kind=Account.Kind.BANK, name="Garanti TL", bank_name="Garanti BBVA", opening_balance=Decimal("22000"))
        cash = Account.objects.get(company=company, kind=Account.Kind.CASH)
        cash.opening_balance = Decimal("7500"); cash.save()

        customers = [Contact.objects.create(company=company, kind=Contact.Kind.CUSTOMER, name=n, code=f"M{i:03d}", city=c, phone=f"0532 {rng.randint(100,999)} {rng.randint(10,99)} {rng.randint(10,99)}",
                                            payment_term_days=rng.choice([15, 30, 45]), tax_office="Merkez", tax_number=str(rng.randint(10**9, 10**10 - 1)))
                     for i, (n, c) in enumerate([("Boğaziçi Yapı A.Ş.", "İstanbul"), ("Ege Otomasyon Ltd.", "İzmir"), ("Kapadokya Otelcilik", "Nevşehir"),
                                                 ("Marmara Gıda San.", "Bursa"), ("Akdeniz Lojistik", "Mersin"), ("Başkent Hastanesi", "Ankara")], 1)]
        suppliers = [Contact.objects.create(company=company, kind=Contact.Kind.SUPPLIER, name=n, code=f"T{i:03d}", city=c, payment_term_days=30)
                     for i, (n, c) in enumerate([("Volt Elektrik Malzeme", "İstanbul"), ("Kablo Dünyası", "Ankara"), ("Ofis Market", "İstanbul"), ("Hızlı Kargo", "İstanbul")], 1)]
        products = [Product.objects.create(company=company, kind=k, code=c, name=n, unit=u, sale_price=Decimal(sp), purchase_price=Decimal(pp), vat_rate=Decimal("20"))
                    for k, c, n, u, sp, pp in [("product", "PNL-01", "Elektrik panosu 24 modül", "adet", "4850", "3100"), ("product", "KBL-25", "NYY kablo 3x2,5", "m", "42", "27"),
                                               ("service", "MNT-01", "Periyodik bakım hizmeti", "saat", "1200", "0"), ("service", "PRJ-01", "Elektrik projesi çizimi", "adet", "18500", "0"),
                                               ("product", "SAL-10", "Sigorta otomatik 16A", "adet", "185", "110")]]
        inc_cats = {c.name: c for c in Category.objects.filter(company=company, kind="income")}
        exp_cats = {c.name: c for c in Category.objects.filter(company=company, kind="expense")}
        today = timezone.localdate()

        def make_invoice(kind, contact, date, items, category):
            inv = Invoice.objects.create(company=company, kind=kind, contact=contact, category=category, issue_date=date,
                                         due_date=date + datetime.timedelta(days=contact.payment_term_days), created_by=user,
                                         number=Invoice.next_number(company, kind, date.year) if kind == "sales" else f"{contact.code}-{rng.randint(10000, 99999)}",
                                         doc_type=rng.choice(["e_invoice", "e_archive", "e_invoice"]))
            for p, q in items:
                InvoiceLine.objects.create(invoice=inv, product=p, description=p.name, quantity=Decimal(q), unit=p.unit,
                                           unit_price=p.sale_price if kind == "sales" else (p.purchase_price or Decimal("900")), vat_rate=p.vat_rate,
                                           discount_rate=Decimal(rng.choice([0, 0, 0, 5, 10])))
            inv.recalculate()
            return inv

        for back in range(11, -1, -1):
            month = (today.replace(day=1) - datetime.timedelta(days=back * 30)).replace(day=1)
            season = 1 + 0.35 * (month.month in (3, 4, 5, 9, 10, 11))
            for _ in range(int(rng.randint(3, 5) * season)):
                d = min(month + datetime.timedelta(days=rng.randint(0, 27)), today)
                items = [(p, (rng.choice([1, 2, 3]) if p.sale_price > 1000 else rng.choice([20, 50, 120])) if p.kind == "product" else rng.choice([1, 2, 4, 8]))
                         for p in rng.sample(products, rng.randint(1, 3))]
                cat = inc_cats["Hizmet Geliri"] if all(p.kind == "service" for p, _ in items) else inc_cats["Ürün Satışı"]
                inv = make_invoice("sales", rng.choice(customers), d, items, cat)
                if (inv.due_date < today - datetime.timedelta(days=5) and rng.random() < 0.93) or rng.random() < 0.25:
                    part = inv.total if rng.random() < 0.8 else (inv.total / 2).quantize(Decimal("0.01"))
                    Transaction.objects.create(company=company, kind="collection", account=rng.choice([bank, bank, bank2, cash]), contact=inv.contact, invoice=inv,
                                               date=min(inv.due_date, today), amount=part, description=f"{inv.number} tahsilatı", created_by=user)
                    inv.refresh_paid()
            for _ in range(rng.randint(2, 3)):
                d = min(month + datetime.timedelta(days=rng.randint(0, 27)), today)
                items = [(p, rng.choice([2, 4, 6]) if p.unit == "adet" and p.purchase_price > 1000 else rng.choice([20, 50, 100])) for p in rng.sample([p for p in products if p.kind == "product"], rng.randint(1, 2))]
                inv = make_invoice("purchase", rng.choice(suppliers[:2]), d, items, exp_cats["Mal Alımı"])
                if inv.due_date < today or rng.random() < 0.4:
                    Transaction.objects.create(company=company, kind="payment", account=bank, contact=inv.contact, invoice=inv,
                                               date=min(inv.due_date, today), amount=inv.total, description=f"{inv.number} ödemesi", created_by=user)
                    inv.refresh_paid()
            for cat, amt, acc in [("Kira", 18000, bank), ("Personel", 48000, bank), ("Elektrik/Su/Doğalgaz", rng.randint(2200, 4800), bank2),
                                  ("İnternet/Telefon", 1450, bank2), ("Ulaşım/Akaryakıt", rng.randint(3000, 7000), cash), ("Banka Masrafı", rng.randint(80, 400), bank)]:
                d = min(month + datetime.timedelta(days=rng.randint(1, 25)), today)
                Transaction.objects.create(company=company, kind="expense", account=acc, category=exp_cats[cat], date=d, amount=Decimal(amt), description=cat, created_by=user)
        self.stdout.write(self.style.SUCCESS("Demo veri hazır. Kullanıcı: demo / Demo-Sifre-2026!"))
