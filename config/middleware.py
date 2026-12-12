class SecurityHeadersMiddleware:
    """Her yanıta Content-Security-Policy ve ek güvenlik başlıkları ekler."""

    # Sıkı CSP: yalnızca kendi sunucumuzdan script/stil/font; satır içi script yok (XSS'e karşı).
    CSP = (
        "default-src 'self'; "
        "script-src 'self'; "
        "style-src 'self'; "
        "img-src 'self' data:; "
        "font-src 'self'; "
        "object-src 'none'; "
        "base-uri 'self'; "
        "form-action 'self'; "
        "frame-ancestors 'none'"
    )

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response.setdefault("Content-Security-Policy", self.CSP)
        response.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            # Giriş yapılmışken finansal sayfalar tarayıcı önbelleğinde tutulmasın
            response.setdefault("Cache-Control", "no-store")
        return response
