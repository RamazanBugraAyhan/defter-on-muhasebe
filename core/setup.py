"""Yeni şirket açılırken yapılan hazırlık."""
from finance.models import Account, Category

from .models import Membership


def create_company_defaults(company):
    """Varsayılan gelir/gider kategorileri ve 'Merkez Kasa' hesabı."""
    Category.create_defaults(company)
    Account.objects.get_or_create(company=company, name="Merkez Kasa", defaults={"kind": Account.Kind.CASH})


def start_company(company, owner):
    """Şirketi oluşturan kullanıcıyı yönetici yapar ve varsayılanları ekler."""
    Membership.objects.create(user=owner, company=company, role=Membership.Role.OWNER)
    create_company_defaults(company)
