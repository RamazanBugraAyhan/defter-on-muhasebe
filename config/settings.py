"""Defter - Django ayarları.

Gizli değerler (SECRET_KEY, şifreleme anahtarı) koda yazılmaz; .env dosyasından
veya ortam değişkenlerinden okunur. Güvenlikle ilgili ayarlar aşağıda başlıklar halinde.
"""
import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_env_file(path: Path) -> None:
    """Basit .env okuyucu (ek bağımlılık gerektirmez)."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_env_file(BASE_DIR / ".env")

DEBUG = os.environ.get("DJANGO_DEBUG", "0") == "1"

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = "dev-only-insecure-key-change-me"
    else:
        raise ImproperlyConfigured("DJANGO_SECRET_KEY ortam değişkeni tanımlı değil.")

# Yüklenen fatura dosyalarını şifrelemek için Fernet anahtarı
FILE_ENCRYPTION_KEY = os.environ.get("FILE_ENCRYPTION_KEY", "")
if not FILE_ENCRYPTION_KEY:
    if DEBUG:
        # Sadece geliştirme için sabit anahtar
        FILE_ENCRYPTION_KEY = "ZGV2LW9ubHktZmlsZS1rZXktMzItYnl0ZXMtbG9uZyE="
    else:
        raise ImproperlyConfigured("FILE_ENCRYPTION_KEY ortam değişkeni tanımlı değil.")

ALLOWED_HOSTS = [h.strip() for h in os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if h.strip()]

# HTTPS ile yayınlanan adresler (ör. https://kullaniciadi.pythonanywhere.com).
# Ters proxy arkasında form gönderimlerinin CSRF kontrolünden geçmesi için gerekir.
CSRF_TRUSTED_ORIGINS = [o.strip() for o in os.environ.get("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",") if o.strip()]

# Ters proxy gerçek ziyaretçi IP'sini bir başlıkta iletiyorsa onun adı (ör. PythonAnywhere: HTTP_X_REAL_IP).
# Boşsa REMOTE_ADDR kullanılır. Yalnızca proxy'nin kendisinin yazdığı bir başlık girilmelidir.
CLIENT_IP_HEADER = os.environ.get("DJANGO_CLIENT_IP_HEADER", "").strip()


def _lan_addresses() -> list[str]:
    """Bu bilgisayarın yerel ağ (Wi-Fi/Ethernet) IPv4 adresleri; ilki internete çıkan asıl ağ kartıdır."""
    import ipaddress
    import socket

    primary = None
    try:
        # Paket gönderilmez; yalnızca hangi ağ kartının kullanılacağını öğrenir.
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            primary = s.getsockname()[0]
    except OSError:
        pass
    found = {primary} if primary else set()
    try:
        found.update(socket.gethostbyname_ex(socket.gethostname())[2])
    except OSError:
        pass

    def is_lan(ip):
        try:
            return ipaddress.ip_address(ip).is_private and not ip.startswith("127.")
        except ValueError:
            return False

    return [ip for ip in sorted(found, key=lambda a: (a != primary, a)) if is_lan(ip)]


# Geliştirme modunda telefondan aynı Wi-Fi üzerinden açılabilsin diye
# bilgisayarın yerel ağ adresleri otomatik eklenir (internete açılmaz).
LAN_ADDRESSES = _lan_addresses() if DEBUG else []
ALLOWED_HOSTS += [ip for ip in LAN_ADDRESSES if ip not in ALLOWED_HOSTS]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "core",
    "accounts",
    "contacts",
    "products",
    "invoices",
    "finance",
    "reports",
]

# Her istek bu katmanlardan yukarıdan aşağı sırayla geçer.
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",            # HTTPS yönlendirme, HSTS, nosniff
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",                # CSRF token kontrolü
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "accounts.middleware.SessionTimeoutMiddleware",             # boşta kalan oturumu kapatır
    "core.middleware.CompanyMiddleware",                        # aktif şirket + rol (şirket izolasyonu)
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",   # X-Frame-Options: DENY
    "config.middleware.SecurityHeadersMiddleware",              # CSP, Permissions-Policy, no-store
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "core.context_processors.company",
                "core.context_processors.asset_version",
                "accounts.context_processors.session_timeout",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}

# Şifreler Argon2 ile hash'lenir
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]

AUTH_PASSWORD_VALIDATORS = [
    # accounts/validators.py: Django'nun kuralları, Türkçe ve anlaşılır mesajlarla
    {"NAME": "accounts.validators.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "accounts.validators.NumericPasswordValidator"},
    {"NAME": "accounts.validators.CommonPasswordValidator"},
    {"NAME": "accounts.validators.UserAttributeSimilarityValidator"},
]

LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "reports:dashboard"
LOGOUT_REDIRECT_URL = "accounts:login"

# Giriş denemesi sınırı
LOGIN_MAX_ATTEMPTS = 5
LOGIN_LOCKOUT_SECONDS = 15 * 60

CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

# Oturum ve çerez güvenliği
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
# Oturum zaman aşımı: bu kadar dakika hiçbir işlem yapılmazsa oturum kapanır (.env: SESSION_IDLE_MINUTES).
SESSION_IDLE_MINUTES = max(2, min(240, int(os.environ.get("SESSION_IDLE_MINUTES", "15") or 15)))
# Etkin kullanılsa bile en fazla bu kadar saat sonra yeniden giriş istenir (.env: SESSION_MAX_HOURS).
SESSION_MAX_HOURS = max(1, min(72, int(os.environ.get("SESSION_MAX_HOURS", "12") or 12)))
SESSION_COOKIE_AGE = SESSION_IDLE_MINUTES * 60 + 120  # çerez de boşta kalınca kendiliğinden düşer
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
SESSION_SAVE_EVERY_REQUEST = True
CSRF_COOKIE_HTTPONLY = True
CSRF_COOKIE_SAMESITE = "Lax"
X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"

if not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_SSL_REDIRECT = os.environ.get("DJANGO_SSL_REDIRECT", "1") == "1"
    SECURE_HSTS_SECONDS = 60 * 60 * 24 * 30
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# Dosya yükleme sınırları
MAX_UPLOAD_SIZE = 5 * 1024 * 1024  # 5 MB
DATA_UPLOAD_MAX_MEMORY_SIZE = 6 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 6 * 1024 * 1024
# Şifreli dosyalar web kökünün dışında saklanır, sadece yetkili view ile indirilir
PROTECTED_MEDIA_ROOT = BASE_DIR / "protected_media"

LANGUAGE_CODE = "tr"
TIME_ZONE = "Europe/Istanbul"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "loggers": {"security": {"handlers": ["console"], "level": "INFO"}},
}
