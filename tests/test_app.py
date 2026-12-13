import datetime
import shutil
import tempfile
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from contacts.models import Contact
from contacts.services import balance_of, statement
from core.models import AuditLog, Company, Membership
from core.setup import create_company_defaults
from finance.models import Account, Category, Transaction
from invoices.models import Invoice, InvoiceLine
from products.models import Product
from reports import services as rs

PASSWORD = "Guclu-Sifre-2026!"
TMP_MEDIA = tempfile.mkdtemp()
TODAY = timezone.localdate()


def make_company(name, user, role=Membership.Role.OWNER):
    c = Company.objects.create(name=name)
    Membership.objects.create(user=user, company=c, role=role)
    create_company_defaults(c)
    return c


@override_settings(PROTECTED_MEDIA_ROOT=TMP_MEDIA)
class Base(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TMP_MEDIA, ignore_errors=True)

    def setUp(self):
        cache.clear()
        self.alice = User.objects.create_user("alice", "a@example.com", PASSWORD)
        self.bob = User.objects.create_user("bob", "b@example.com", PASSWORD)
        self.ca = make_company("A Ltd", self.alice)
        self.cb = make_company("B Ltd", self.bob)
        self.cust = Contact.objects.create(company=self.ca, kind="customer", name="Müşteri 1", payment_term_days=30)
        self.supp = Contact.objects.create(company=self.ca, kind="supplier", name="Tedarikçi 1")
        self.bank = Account.objects.create(company=self.ca, kind="bank", name="Banka", opening_balance=Decimal("1000"))

    def cat(self, company, kind):
        return Category.objects.filter(company=company, kind=kind).first()

    def invoice(self, kind="sales", contact=None, lines=(("Ürün", "2", "100", "0", "20"),), company=None, issue=None, due=None):
        company = company or self.ca
        contact = contact or (self.cust if kind == "sales" else self.supp)
        inv = Invoice.objects.create(company=company, kind=kind, contact=contact, number=f"N{Invoice.objects.count() + 1}",
                                     category=self.cat(company, "income" if kind == "sales" else "expense"),
                                     issue_date=issue or TODAY, due_date=due)
        for d, q, p, disc, vat in lines:
            InvoiceLine.objects.create(invoice=inv, description=d, quantity=Decimal(q), unit_price=Decimal(p), discount_rate=Decimal(disc), vat_rate=Decimal(vat))
        inv.recalculate()
        return inv

    def invoice_post(self, **over):
        data = {"kind": "sales", "doc_type": "paper", "number": "", "ettn": "", "contact": self.cust.pk, "category": self.cat(self.ca, "income").pk,
                "issue_date": TODAY.isoformat(), "due_date": "", "description": "", "notes": "",
                "lines-TOTAL_FORMS": "2", "lines-INITIAL_FORMS": "0", "lines-MIN_NUM_FORMS": "1", "lines-MAX_NUM_FORMS": "1000",
                "lines-0-description": "Pano", "lines-0-quantity": "3", "lines-0-unit": "adet", "lines-0-unit_price": "1000", "lines-0-discount_rate": "10", "lines-0-vat_rate": "20",
                "lines-1-description": "Kablo", "lines-1-quantity": "10", "lines-1-unit": "m", "lines-1-unit_price": "25.50", "lines-1-discount_rate": "0", "lines-1-vat_rate": "10"}
        data.update(over)
        return self.client.post(reverse("invoices:create", args=["satis" if data["kind"] == "sales" else "alis"]), data)


class AuthTests(Base):
    def test_argon2(self):
        self.assertTrue(self.alice.password.startswith("argon2"))

    def test_login_required_everywhere(self):
        for url in [reverse("reports:dashboard"), reverse("invoices:list", args=["satis"]), reverse("contacts:list"),
                    reverse("finance:accounts"), reverse("reports:center"), reverse("core:members")]:
            r = self.client.get(url)
            self.assertEqual(r.status_code, 302, url)
            self.assertIn(reverse("accounts:login"), r["Location"])

    def test_register_creates_company_owner_and_defaults(self):
        r = self.client.post(reverse("accounts:register"), {"company_name": "Yeni Şirket", "username": "yeni", "email": "y@example.com",
                                                            "password1": PASSWORD, "password2": PASSWORD})
        self.assertRedirects(r, reverse("reports:dashboard"))
        m = Membership.objects.get(user__username="yeni")
        self.assertEqual(m.role, "owner")
        self.assertTrue(Category.objects.filter(company=m.company).exists())
        self.assertTrue(Account.objects.filter(company=m.company, kind="cash").exists())

    def test_lockout(self):
        for _ in range(5):
            self.client.post(reverse("accounts:login"), {"username": "alice", "password": "yanlis"})
        r = self.client.post(reverse("accounts:login"), {"username": "alice", "password": PASSWORD})
        self.assertContains(r, "Çok fazla başarısız deneme")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_security_headers(self):
        r = self.client.get(reverse("accounts:login"))
        self.assertIn("default-src 'self'", r["Content-Security-Policy"])
        self.assertEqual(r["X-Frame-Options"], "DENY")


class IsolationTests(Base):
    """Bir şirketin kullanıcısı başka şirketin hiçbir kaydına erişemez."""

    def test_cannot_access_other_company_records(self):
        other_contact = Contact.objects.create(company=self.cb, kind="customer", name="Gizli")
        other_inv = self.invoice(company=self.cb, contact=other_contact)
        other_acc = Account.objects.create(company=self.cb, name="Gizli banka")
        self.client.force_login(self.alice)
        for url in [reverse("contacts:detail", args=[other_contact.pk]), reverse("contacts:edit", args=[other_contact.pk]),
                    reverse("invoices:detail", args=[other_inv.pk]), reverse("invoices:edit", args=[other_inv.pk]),
                    reverse("invoices:print", args=[other_inv.pk]), reverse("finance:account_edit", args=[other_acc.pk])]:
            self.assertEqual(self.client.get(url).status_code, 404, url)
        self.assertEqual(self.client.post(reverse("invoices:pay", args=[other_inv.pk]), {"amount": "1"}).status_code, 404)

    def test_lists_only_show_own(self):
        Contact.objects.create(company=self.cb, kind="customer", name="BOB-GIZLI")
        self.client.force_login(self.alice)
        r = self.client.get(reverse("contacts:list"))
        self.assertContains(r, "Müşteri 1")
        self.assertNotContains(r, "BOB-GIZLI")

    def test_cannot_use_other_company_contact_in_invoice(self):
        other = Contact.objects.create(company=self.cb, kind="customer", name="X")
        self.client.force_login(self.alice)
        r = self.invoice_post(contact=other.pk)
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Invoice.objects.exists())

    def test_switch_only_to_own_company(self):
        self.client.force_login(self.alice)
        self.assertEqual(self.client.post(reverse("core:switch", args=[self.cb.pk])).status_code, 404)


class RoleTests(Base):
    def setUp(self):
        super().setUp()
        self.viewer = User.objects.create_user("viewer", "v@example.com", PASSWORD)
        Membership.objects.create(user=self.viewer, company=self.ca, role="viewer")
        self.acc = User.objects.create_user("muhasebe", "m@example.com", PASSWORD)
        Membership.objects.create(user=self.acc, company=self.ca, role="accountant")

    def test_viewer_can_read_not_write(self):
        self.client.force_login(self.viewer)
        self.assertEqual(self.client.get(reverse("invoices:list", args=["satis"])).status_code, 200)
        self.assertEqual(self.client.get(reverse("invoices:create", args=["satis"])).status_code, 403)
        self.assertEqual(self.invoice_post().status_code, 403)
        self.assertEqual(self.client.get(reverse("contacts:create")).status_code, 403)

    def test_accountant_can_write_but_not_manage_users(self):
        self.client.force_login(self.acc)
        self.assertEqual(self.client.get(reverse("invoices:create", args=["satis"])).status_code, 200)
        self.assertEqual(self.client.get(reverse("core:members")).status_code, 403)
        self.assertEqual(self.client.get(reverse("core:settings")).status_code, 403)

    def test_owner_adds_member_and_last_owner_protected(self):
        self.client.force_login(self.alice)
        r = self.client.post(reverse("core:members"), {"username": "yeni", "email": "n@example.com", "password": PASSWORD, "role": "viewer"})
        self.assertRedirects(r, reverse("core:members"))
        self.assertTrue(Membership.objects.filter(user__username="yeni", company=self.ca, role="viewer").exists())
        own = Membership.objects.get(user=self.alice, company=self.ca)
        self.client.post(reverse("core:member_role", args=[own.pk]), {"role": "viewer"})
        own.refresh_from_db()
        self.assertEqual(own.role, "owner")


class InvoiceTests(Base):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.alice)

    def test_create_with_lines_and_totals(self):
        r = self.invoice_post()
        inv = Invoice.objects.get()
        self.assertRedirects(r, reverse("invoices:detail", args=[inv.pk]))
        # 3*1000=3000, %10 isk=300 -> 2700, KDV %20=540 ; 10*25.5=255, KDV %10=25.50
        self.assertEqual(inv.subtotal, Decimal("3255.00"))
        self.assertEqual(inv.discount_total, Decimal("300.00"))
        self.assertEqual(inv.vat_total, Decimal("565.50"))
        self.assertEqual(inv.total, Decimal("3520.50"))
        self.assertEqual(inv.number, f"SF{TODAY.year}000001")
        self.assertEqual(inv.due_date, TODAY + datetime.timedelta(days=30))
        self.assertEqual(len(inv.vat_breakdown), 2)

    def test_auto_numbers_increment(self):
        self.invoice_post()
        self.invoice_post()
        self.assertEqual(sorted(Invoice.objects.values_list("number", flat=True)), [f"SF{TODAY.year}000001", f"SF{TODAY.year}000002"])

    def test_requires_at_least_one_line(self):
        r = self.invoice_post(**{"lines-TOTAL_FORMS": "1", "lines-0-description": "", "lines-0-unit_price": ""})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Invoice.objects.exists())

    def test_supplier_not_allowed_on_sales_invoice(self):
        r = self.invoice_post(contact=self.supp.pk)
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Invoice.objects.exists())

    def test_partial_then_full_payment(self):
        inv = self.invoice()  # 240
        r = self.client.post(reverse("invoices:pay", args=[inv.pk]), {"account": self.bank.pk, "date": TODAY.isoformat(), "amount": "100", "method": "transfer"})
        inv.refresh_from_db()
        self.assertEqual(inv.paid_amount, Decimal("100"))
        self.assertEqual(inv.payment_state, "partial")
        r = self.client.post(reverse("invoices:pay", args=[inv.pk]), {"account": self.bank.pk, "date": TODAY.isoformat(), "amount": "140", "method": "cash"})
        self.assertIn("odendi=1", r["Location"])
        inv.refresh_from_db()
        self.assertEqual(inv.payment_state, "paid")
        self.assertEqual(self.bank.balance(), Decimal("1240.00"))

    def test_overpayment_rejected(self):
        inv = self.invoice()
        self.client.post(reverse("invoices:pay", args=[inv.pk]), {"account": self.bank.pk, "date": TODAY.isoformat(), "amount": "999", "method": "transfer"})
        inv.refresh_from_db()
        self.assertEqual(inv.paid_amount, 0)

    def test_paid_invoice_cannot_be_cancelled_or_deleted(self):
        inv = self.invoice()
        Transaction.objects.create(company=self.ca, kind="collection", account=self.bank, contact=self.cust, invoice=inv, amount=Decimal("10"))
        inv.refresh_paid()
        self.client.post(reverse("invoices:cancel", args=[inv.pk]))
        self.client.post(reverse("invoices:delete", args=[inv.pk]))
        inv.refresh_from_db()
        self.assertEqual(inv.status, "active")

    def test_cancelled_excluded_from_balance(self):
        inv = self.invoice()
        self.assertEqual(balance_of(self.cust), Decimal("240.00"))
        self.client.post(reverse("invoices:cancel", args=[inv.pk]))
        self.assertEqual(balance_of(self.cust), Decimal("0.00"))

    def test_delete_payment_reopens_invoice(self):
        inv = self.invoice()
        t = Transaction.objects.create(company=self.ca, kind="collection", account=self.bank, contact=self.cust, invoice=inv, amount=inv.total)
        inv.refresh_paid()
        self.client.post(reverse("finance:transaction_delete", args=[t.pk]))
        inv.refresh_from_db()
        self.assertEqual(inv.paid_amount, 0)

    def test_file_upload_encrypted(self):
        f = SimpleUploadedFile("f.pdf", b"%PDF-1.4 test", content_type="application/pdf")
        self.invoice_post(file=f)
        inv = Invoice.objects.get()
        with open(f"{TMP_MEDIA}/{inv.attachment}", "rb") as fh:
            self.assertNotIn(b"%PDF", fh.read())
        self.assertEqual(self.client.get(reverse("invoices:file", args=[inv.pk])).content, b"%PDF-1.4 test")

    def test_fake_file_rejected(self):
        f = SimpleUploadedFile("f.pdf", b"<script>", content_type="application/pdf")
        self.assertContains(self.invoice_post(file=f), "uyuşmuyor")

    def test_pages_render(self):
        inv = self.invoice()
        for url in [reverse("reports:dashboard"), reverse("reports:center"), reverse("invoices:list", args=["satis"]), reverse("invoices:detail", args=[inv.pk]),
                    reverse("invoices:print", args=[inv.pk]), reverse("invoices:create", args=["alis"]), reverse("contacts:detail", args=[self.cust.pk]),
                    reverse("contacts:print", args=[self.cust.pk]), reverse("finance:transactions"), reverse("finance:accounts"), reverse("products:list"),
                    reverse("finance:categories"), reverse("core:members"), reverse("core:audit"), reverse("finance:transaction_create", args=["expense"])]:
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_csv_export_escapes_formulas(self):
        bad = Contact.objects.create(company=self.ca, kind="customer", name="=HYPERLINK(1)")
        self.invoice(contact=bad)
        body = self.client.get(reverse("invoices:export", args=["satis"])).content.decode()
        self.assertIn("'=HYPERLINK(1)", body)


class FinanceTests(Base):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.alice)

    def test_expense_and_transfer(self):
        cash = Account.objects.get(company=self.ca, kind="cash")
        r = self.client.post(reverse("finance:transaction_create", args=["expense"]), {"kind": "expense", "account": self.bank.pk, "category": self.cat(self.ca, "expense").pk,
                                                                                         "date": TODAY.isoformat(), "amount": "200", "method": "transfer"})
        self.assertRedirects(r, reverse("finance:transactions"))
        self.client.post(reverse("finance:transfer"), {"source": self.bank.pk, "target": cash.pk, "date": TODAY.isoformat(), "amount": "300"})
        self.assertEqual(self.bank.balance(), Decimal("500.00"))
        self.assertEqual(cash.balance(), Decimal("300.00"))

    def test_expense_needs_expense_category(self):
        r = self.client.post(reverse("finance:transaction_create", args=["expense"]), {"kind": "expense", "account": self.bank.pk, "category": self.cat(self.ca, "income").pk,
                                                                                         "date": TODAY.isoformat(), "amount": "200", "method": "transfer"})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Transaction.objects.exists())

    def test_collection_against_wrong_invoice_rejected(self):
        other = Contact.objects.create(company=self.ca, kind="customer", name="Diğer")
        inv = self.invoice(contact=other)
        r = self.client.post(reverse("finance:transaction_create", args=["collection"]), {"kind": "collection", "account": self.bank.pk, "contact": self.cust.pk, "invoice": inv.pk,
                                                                                            "date": TODAY.isoformat(), "amount": "10", "method": "cash"})
        self.assertContains(r, "Fatura seçilen cariye ait değil")

    def test_iban_validation(self):
        r = self.client.post(reverse("finance:account_create"), {"kind": "bank", "name": "X", "iban": "TR000000000000000000000000", "opening_balance": "0", "is_active": "on"})
        self.assertContains(r, "rakam hatalı")
        r = self.client.post(reverse("finance:account_create"), {"kind": "bank", "name": "X", "iban": "TR33 0006 1005 1978 6457 8413 26", "opening_balance": "0", "is_active": "on"})
        self.assertRedirects(r, reverse("finance:accounts"))
        with connection.cursor() as c:
            c.execute("SELECT iban FROM finance_account WHERE name='X'")
            self.assertNotIn("TR33", c.fetchone()[0])


class LedgerTests(Base):
    def test_balance_and_statement(self):
        self.cust.opening_balance = Decimal("50")
        self.cust.save()
        self.invoice(issue=TODAY - datetime.timedelta(days=10))  # 240
        Transaction.objects.create(company=self.ca, kind="collection", account=self.bank, contact=self.cust, amount=Decimal("90"), date=TODAY - datetime.timedelta(days=5))
        self.assertEqual(balance_of(self.cust), Decimal("200.00"))
        st = statement(self.cust)
        self.assertEqual(st["opening"], Decimal("50.00"))
        self.assertEqual([r["balance"] for r in st["rows"]], [Decimal("290.00"), Decimal("200.00")])
        st2 = statement(self.cust, start=TODAY - datetime.timedelta(days=7))
        self.assertEqual(st2["opening"], Decimal("290.00"))
        self.assertEqual(len(st2["rows"]), 1)

    def test_supplier_balance_negative(self):
        self.invoice(kind="purchase")  # 240 borç
        self.assertEqual(balance_of(self.supp), Decimal("-240.00"))


class ReportTests(Base):
    def test_profit_loss_vat_aging(self):
        self.invoice(lines=(("A", "1", "1000", "0", "20"),))
        self.invoice(kind="purchase", lines=(("B", "1", "400", "0", "20"),))
        Transaction.objects.create(company=self.ca, kind="expense", account=self.bank, category=self.cat(self.ca, "expense"), amount=Decimal("100"))
        start = TODAY.replace(day=1)
        pl = rs.profit_loss(self.ca, start, TODAY)
        self.assertEqual(pl["income_total"], Decimal("1000.00"))
        self.assertEqual(pl["expense_total"], Decimal("500.00"))
        self.assertEqual(pl["net"], Decimal("500.00"))
        vat = rs.vat_report(self.ca, start, TODAY)
        self.assertEqual(vat["calculated"], Decimal("200.00"))
        self.assertEqual(vat["deductible"], Decimal("80.00"))
        self.assertEqual(vat["payable"], Decimal("120.00"))
        self.invoice(due=TODAY - datetime.timedelta(days=45))
        aging = rs.aging(self.ca, "sales")
        self.assertEqual(aging[2]["amount"], Decimal("240.00"))

    def test_dashboard_expense_bars_and_vat_label(self):
        """Gider çubukları toplam içindeki paya göre ve ondalık noktayla yazılır (tr yereli virgül koymasın)."""
        self.invoice(kind="purchase", lines=(("B", "1", "400", "0", "20"),))
        other = Category.objects.filter(company=self.ca, kind="expense").exclude(pk=self.cat(self.ca, "expense").pk).first()
        Transaction.objects.create(company=self.ca, kind="expense", account=self.bank, category=other, amount=Decimal("100"))
        self.client.force_login(self.alice)
        r = self.client.get(reverse("reports:dashboard"))
        self.assertContains(r, 'data-w="0.8"')
        self.assertContains(r, 'data-w="0.2"')
        self.assertContains(r, "KDV hariç")

    def test_month_starts_cross_year(self):
        self.assertEqual(rs.month_starts(datetime.date(2026, 2, 10), 3), [datetime.date(2025, 12, 1), datetime.date(2026, 1, 1), datetime.date(2026, 2, 1)])


class OtherOptionTests(Base):
    """'Diğer (kendim yazacağım)' seçeneği yeni kayıt oluşturur."""

    def setUp(self):
        super().setUp()
        self.client.force_login(self.alice)

    def test_invoice_with_new_category_and_new_contact(self):
        r = self.invoice_post(category="__new__", category__new="Danışmanlık Geliri", contact="__new__", contact__new="Yeni Müşteri AŞ")
        inv = Invoice.objects.get()
        self.assertRedirects(r, reverse("invoices:detail", args=[inv.pk]))
        self.assertEqual(inv.category.name, "Danışmanlık Geliri")
        self.assertEqual(inv.category.kind, "income")
        self.assertEqual(inv.category.company, self.ca)
        self.assertEqual(inv.contact.name, "Yeni Müşteri AŞ")
        self.assertEqual(inv.contact.kind, "customer")

    def test_existing_name_is_reused(self):
        self.invoice_post(contact="__new__", contact__new="müşteri 1")
        self.assertEqual(Invoice.objects.get().contact, self.cust)
        self.assertEqual(Contact.objects.filter(company=self.ca).count(), 2)

    def test_other_selected_but_empty(self):
        r = self.invoice_post(category="__new__", category__new="  ")
        self.assertContains(r, "lütfen yeni değeri yazın")
        self.assertFalse(Invoice.objects.exists())

    def test_expense_with_new_category_account_and_method(self):
        r = self.client.post(reverse("finance:transaction_create", args=["expense"]), {
            "kind": "expense", "account": "__new__", "account__new": "Cep Kasası", "category": "__new__", "category__new": "Yemek",
            "date": TODAY.isoformat(), "amount": "75", "method": "__new__", "method__new": "Yemek kartı"})
        self.assertRedirects(r, reverse("finance:transactions"))
        t = Transaction.objects.get()
        self.assertEqual(t.account.name, "Cep Kasası")
        self.assertEqual(t.account.kind, "cash")
        self.assertEqual(t.category.kind, "expense")
        self.assertEqual(t.method_label, "Yemek kartı")
        self.assertContains(self.client.get(reverse("finance:transactions")), "Yemek kartı")

    def test_product_custom_unit(self):
        r = self.client.post(reverse("products:create"), {"kind": "product", "code": "", "name": "Boya", "unit": "__new__", "unit__new": "koli",
                                                          "sale_price": "10", "purchase_price": "5", "vat_rate": "20", "is_active": "on"})
        self.assertRedirects(r, reverse("products:list"))
        self.assertEqual(Product.objects.get().unit, "koli")
        self.assertContains(self.client.get(reverse("products:create")), 'value="koli"')

    def test_other_company_ids_still_rejected(self):
        other_cat = self.cat(self.cb, "income")
        r = self.invoice_post(category=other_cat.pk)
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Invoice.objects.exists())


class SessionTimeoutTests(Base):
    def _age_session(self, key, seconds):
        s = self.client.session
        s[key] = s[key] - seconds
        s.save()

    def test_idle_session_is_closed_and_logged(self):
        from django.conf import settings
        self.client.force_login(self.alice)
        self.assertEqual(self.client.get(reverse("reports:dashboard")).status_code, 200)
        self._age_session("_last_activity", settings.SESSION_IDLE_MINUTES * 60 + 5)
        r = self.client.get(reverse("invoices:list", args=["satis"]))
        self.assertEqual(r.status_code, 302)
        self.assertIn("zaman_asimi=1", r["Location"])
        self.assertIn("next=", r["Location"])
        self.assertTrue(AuditLog.objects.filter(user=self.alice, action="timeout").exists())
        # artık giriş gerekli
        self.assertEqual(self.client.get(reverse("reports:dashboard")).status_code, 302)
        login = self.client.get(r["Location"])
        self.assertContains(login, "oturumunuz kapatıldı")

    def test_activity_keeps_session_alive(self):
        from django.conf import settings
        self.client.force_login(self.alice)
        self.client.get(reverse("reports:dashboard"))
        self._age_session("_last_activity", settings.SESSION_IDLE_MINUTES * 60 - 30)
        r = self.client.post(reverse("accounts:keepalive"), HTTP_X_REQUESTED_WITH="fetch")
        self.assertEqual(r.status_code, 200)
        self._age_session("_last_activity", 60)
        self.assertEqual(self.client.get(reverse("reports:dashboard")).status_code, 200)

    def test_keepalive_after_expiry_returns_401(self):
        from django.conf import settings
        self.client.force_login(self.alice)
        self.client.get(reverse("reports:dashboard"))
        self._age_session("_last_activity", settings.SESSION_IDLE_MINUTES * 60 + 5)
        r = self.client.post(reverse("accounts:keepalive"), HTTP_X_REQUESTED_WITH="fetch")
        self.assertEqual(r.status_code, 401)
        self.assertTrue(r.json()["expired"])

    def test_absolute_max_session(self):
        from django.conf import settings
        self.client.force_login(self.alice)
        self.client.get(reverse("reports:dashboard"))
        self._age_session("_session_start", settings.SESSION_MAX_HOURS * 3600 + 5)
        r = self.client.get(reverse("reports:dashboard"))
        self.assertEqual(r.status_code, 302)
        self.assertIn("zaman_asimi=1", r["Location"])

    def test_warning_dialog_rendered_for_logged_in_user(self):
        self.client.force_login(self.alice)
        r = self.client.get(reverse("reports:dashboard"))
        self.assertContains(r, 'id="timeout-dialog"')
        self.assertContains(r, "Oturumu uzat")


class ClientIpTests(TestCase):
    """Ters proxy arkasında (ör. PythonAnywhere) ziyaretçi IP'si yalnızca ayarlanan başlıktan okunur."""

    def setUp(self):
        from django.test import RequestFactory
        self.rf = RequestFactory()

    def test_header_ignored_when_not_configured(self):
        from core.audit import client_ip
        req = self.rf.get("/", REMOTE_ADDR="10.0.0.1", HTTP_X_REAL_IP="1.2.3.4")
        self.assertEqual(client_ip(req), "10.0.0.1")

    @override_settings(CLIENT_IP_HEADER="HTTP_X_REAL_IP")
    def test_configured_header_used(self):
        from core.audit import client_ip
        req = self.rf.get("/", REMOTE_ADDR="10.0.0.1", HTTP_X_REAL_IP="1.2.3.4")
        self.assertEqual(client_ip(req), "1.2.3.4")

    @override_settings(CLIENT_IP_HEADER="HTTP_X_REAL_IP")
    def test_invalid_header_falls_back(self):
        from core.audit import client_ip
        req = self.rf.get("/", REMOTE_ADDR="10.0.0.1", HTTP_X_REAL_IP="<script>")
        self.assertEqual(client_ip(req), "10.0.0.1")


class AuditLogPageTests(Base):
    """Yönetici, üyelerin giriş / başarısız giriş / kilit kayıtlarını İşlem kayıtları sayfasında görür."""

    def _fail(self, username, n=1):
        for _ in range(n):
            self.client.post(reverse("accounts:login"), {"username": username, "password": "yanlis-sifre"})

    def test_failed_login_records_target_user(self):
        self._fail("alice")
        log = AuditLog.objects.get(action=AuditLog.Action.LOGIN_FAILED)
        self.assertEqual(log.user, self.alice)
        self.assertIsNone(log.company)

    def test_unknown_username_has_no_user(self):
        self._fail("yok-boyle-biri")
        self.assertIsNone(AuditLog.objects.get(action=AuditLog.Action.LOGIN_FAILED).user)

    def test_owner_sees_member_failed_and_locked_attempts(self):
        from django.conf import settings
        self._fail("alice", settings.LOGIN_MAX_ATTEMPTS + 1)
        self.client.force_login(self.alice)
        r = self.client.get(reverse("core:audit"))
        self.assertContains(r, "Başarısız giriş")
        self.assertContains(r, "Kilitli hesaba giriş denemesi")
        self.assertContains(r, "tag-alert")
        self.assertContains(r, "row-alert")

    def test_owner_sees_member_login(self):
        self.client.post(reverse("accounts:login"), {"username": "alice", "password": PASSWORD})
        self.client.get(reverse("reports:dashboard"))
        r = self.client.get(reverse("core:audit"))
        self.assertTrue(any(a.action == AuditLog.Action.LOGIN for a in r.context["items"]))

    def test_old_records_without_user_matched_by_username(self):
        AuditLog.objects.create(action=AuditLog.Action.LOGIN_FAILED, detail="kullanıcı adı: alice", ip_address="1.2.3.4")
        self.client.force_login(self.alice)
        r = self.client.get(reverse("core:audit"))
        self.assertContains(r, "1.2.3.4")

    def test_other_company_attempts_not_visible(self):
        self._fail("bob", 3)
        AuditLog.objects.create(action=AuditLog.Action.LOGIN_FAILED, detail="kullanıcı adı: bob", ip_address="9.9.9.9")
        AuditLog.objects.create(company=self.cb, user=self.bob, action=AuditLog.Action.CREATE, detail="gizli-b-kaydi")
        self._fail("yok-boyle-biri")
        self.client.force_login(self.alice)
        r = self.client.get(reverse("core:audit"))
        self.assertNotContains(r, "bob")
        self.assertNotContains(r, "9.9.9.9")
        self.assertNotContains(r, "gizli-b-kaydi")
        self.assertNotContains(r, "yok-boyle-biri")
        self.assertNotContains(r, "Başarısız giriş")


class PasswordRuleMessageTests(Base):
    """Zayıf şifre reddedilince kullanıcı nedenini şifre alanının altında ve formun üstünde görür."""

    def _register(self, password, password2=None, username="veli"):
        return self.client.post(reverse("accounts:register"), {
            "company_name": "Yeni Ltd", "username": username, "email": "veli@example.com",
            "password1": password, "password2": password if password2 is None else password2})

    def test_weak_numeric_password_shows_reasons_under_password_field(self):
        r = self._register("12345678")
        self.assertEqual(r.status_code, 200)
        self.assertFalse(User.objects.filter(username="veli").exists())
        errors = r.context["form"].errors
        self.assertNotIn("password2", errors)
        msgs = " ".join(errors["password1"])
        self.assertIn("En az 10 karakter", msgs)
        self.assertIn("çok yaygın", msgs)
        self.assertIn("yalnızca rakamlardan", msgs)
        self.assertContains(r, "Hesap oluşturulamadı.")
        self.assertContains(r, 'role="alert"')

    def test_password_similar_to_username(self):
        r = self._register("velikaya2026x", username="velikaya2026")
        self.assertIn("benziyor", " ".join(r.context["form"].errors["password1"]))

    def test_mismatch_shown_in_turkish(self):
        r = self._register("Guclu-Sifre-2026!", "Baska-Sifre-2026!")
        self.assertIn("aynısı değil", " ".join(r.context["form"].errors["password2"]))

    def test_rules_listed_before_submit(self):
        r = self.client.get(reverse("accounts:register"))
        self.assertContains(r, "data-pw-rules")
        self.assertContains(r, "En az 10 karakter")
        self.assertContains(r, "Yalnızca rakam olmamalı")
        self.assertContains(r, "password_rules.js")

    def test_strong_password_registers(self):
        r = self._register("Guclu-Sifre-2026!")
        self.assertEqual(r.status_code, 302)
        self.assertTrue(User.objects.filter(username="veli").exists())

    def test_password_change_shows_reasons(self):
        self.client.force_login(self.alice)
        r = self.client.get(reverse("accounts:password_change"))
        self.assertContains(r, "data-pw-rules")
        r = self.client.post(reverse("accounts:password_change"), {
            "old_password": PASSWORD, "new_password1": "12345678", "new_password2": "12345678"})
        self.assertEqual(r.status_code, 200)
        self.assertIn("çok yaygın", " ".join(r.context["form"].errors["new_password1"]))
        self.assertContains(r, "Şifre değiştirilemedi.")

    def test_password_change_wrong_old_password(self):
        self.client.force_login(self.alice)
        r = self.client.post(reverse("accounts:password_change"), {
            "old_password": "yanlis", "new_password1": "Yeni-Guclu-2026!", "new_password2": "Yeni-Guclu-2026!"})
        self.assertIn("Mevcut şifreniz yanlış", " ".join(r.context["form"].errors["old_password"]))


class MemberManagementTests(Base):
    """Yöneticinin kullanıcı ekleme formu: şifre uyarıları, tekil e-posta, silinen kullanıcının adı yeniden kullanılabilir."""

    def setUp(self):
        super().setUp()
        self.client.force_login(self.alice)

    def _add(self, username="yeni", email="yeni@example.com", password=PASSWORD, role="viewer"):
        return self.client.post(reverse("core:members"), {"username": username, "email": email, "password": password, "role": role})

    def test_weak_password_error_visible_on_password_field(self):
        r = self._add(password="12345678")
        self.assertEqual(r.status_code, 200)
        self.assertFalse(User.objects.filter(username="yeni").exists())
        self.assertIn("çok yaygın", " ".join(r.context["form"].errors["password"]))
        self.assertContains(r, "çok yaygın")
        self.assertContains(r, "Kullanıcı eklenemedi.")
        self.assertContains(r, "data-pw-rules")
        self.assertContains(r, "password_rules.js")

    def test_duplicate_email_rejected_case_insensitive(self):
        r = self._add(email="A@Example.com")
        self.assertContains(r, "Bu e-posta adresiyle kayıtlı bir kullanıcı zaten var.")
        self.assertFalse(User.objects.filter(username="yeni").exists())

    def test_register_duplicate_email_rejected(self):
        self.client.logout()
        r = self.client.post(reverse("accounts:register"), {"company_name": "X", "username": "veli", "email": "B@EXAMPLE.com",
                                                            "password1": "Guclu-Sifre-2026!", "password2": "Guclu-Sifre-2026!"})
        self.assertContains(r, "Bu e-posta adresiyle kayıtlı bir kullanıcı zaten var.")

    def test_removed_member_deleted_and_name_reusable(self):
        self._add()
        user = User.objects.get(username="yeni")
        AuditLog.objects.create(company=self.ca, user=user, action=AuditLog.Action.CREATE, detail="yeni-kaydi")
        m = Membership.objects.get(user=user, company=self.ca)
        r = self.client.post(reverse("core:member_remove", args=[m.pk]), follow=True)
        self.assertContains(r, "silindi")
        self.assertFalse(User.objects.filter(username="yeni").exists())
        self.assertTrue(AuditLog.objects.filter(detail="yeni-kaydi", user__isnull=True).exists())  # kayıt korunur
        self.assertRedirects(self._add(), reverse("core:members"))  # aynı ad ve e-posta yeniden eklenebilir

    def test_member_of_other_company_only_removed(self):
        Membership.objects.create(user=self.bob, company=self.ca, role="viewer")
        m = Membership.objects.get(user=self.bob, company=self.ca)
        r = self.client.post(reverse("core:member_remove", args=[m.pk]), follow=True)
        self.assertContains(r, "hesabı silinmedi")
        self.assertTrue(User.objects.filter(pk=self.bob.pk).exists())
        self.assertTrue(Membership.objects.filter(user=self.bob, company=self.cb).exists())
        self.assertFalse(Membership.objects.filter(user=self.bob, company=self.ca).exists())

    def test_cannot_remove_member_of_other_company(self):
        m = Membership.objects.get(user=self.bob, company=self.cb)
        self.assertEqual(self.client.post(reverse("core:member_remove", args=[m.pk])).status_code, 404)
        self.assertTrue(User.objects.filter(pk=self.bob.pk).exists())
