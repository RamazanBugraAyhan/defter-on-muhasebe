from .models import Membership


class CompanyMiddleware:
    """Oturumdaki aktif şirketi ve kullanıcının o şirketteki rolünü request'e ekler.

    Şirket izolasyonunun temeli: tüm sorgular request.company ile süzülür ve şirket
    yalnızca kullanıcının üye olduğu şirketler arasından seçilebilir.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.company = None
        request.membership = None
        if request.user.is_authenticated:
            memberships = Membership.objects.filter(user=request.user).select_related("company")
            company_id = request.session.get("company_id")
            membership = None
            if company_id:
                membership = memberships.filter(company_id=company_id).first()
            if membership is None:
                membership = memberships.order_by("created_at").first()
                if membership:
                    request.session["company_id"] = membership.company_id
            if membership:
                request.membership = membership
                request.company = membership.company
        return self.get_response(request)
