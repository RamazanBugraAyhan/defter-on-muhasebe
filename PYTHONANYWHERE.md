# Defter'i PythonAnywhere'de yayınlama

Ücretsiz "Beginner" hesabıyla uygulama `https://KULLANICIADIN.pythonanywhere.com` adresinde çalışır.
Toplam süre yaklaşık 15 dakika.

## 1. Hesap aç

1. https://www.pythonanywhere.com/registration/register/beginner/ adresine git.
2. Kullanıcı adı seç. Site adresin bu ad olur (ör. `bugra` → `bugra.pythonanywhere.com`).
3. E-postanı doğrula ve giriş yap.

## 2. Kodu indir ve kur

Üst menüden **Consoles** → **Bash**'i aç. Açılan siyah ekrana sırayla yapıştır:

```bash
git clone https://github.com/RamazanBugraAyhan/defter-on-muhasebe.git
```

```bash
cd ~/defter-on-muhasebe && bash pythonanywhere-kurulum.sh
```

Betik şunları yapar: sanal ortamı kurar, paketleri yükler, gizli anahtarları rastgele üreterek
`.env` dosyasını yazar, veritabanını oluşturur, statik dosyaları toplar ve ayarları kontrol eder.
Sonunda Web sekmesine gireceğin değerleri ekrana yazar.

> **Önemli:** `.env` içindeki `FILE_ENCRYPTION_KEY` kaybolursa şifreli alanlar (vergi no, IBAN) ve
> yüklenen belgeler bir daha açılamaz. Görmek için: `cat ~/defter-on-muhasebe/.env`
> Bu satırı parola yöneticine kaydet; kimseyle paylaşma, GitHub'a gönderme.

İstersen örnek verili demo hesabı da ekle (giriş: `demo` / `Demo-Sifre-2026!`):

```bash
~/.virtualenvs/defter/bin/python manage.py demo_veri
```

Bu şifre README'de herkese açık yazdığı için demo hesabına herkes girebilir. Gerçek veri girmeyeceksen sorun değil;
gireceksen siteden kendi hesabını aç ve demo hesabını kullanma.

## 3. Web uygulamasını oluştur

1. Üst menüden **Web** → **Add a new web app** → **Next**.
2. **Manual configuration** seç (Django seçeneğini seçme) → **Python 3.12** → **Next**.
3. Açılan sayfada şu alanları doldur (kurulum betiğinin sonunda da yazıyor):

| Bölüm | Alan | Değer |
|---|---|---|
| Code | Source code | `/home/KULLANICIADIN/defter-on-muhasebe` |
| Code | Working directory | `/home/KULLANICIADIN/defter-on-muhasebe` |
| Virtualenv | | `/home/KULLANICIADIN/.virtualenvs/defter` |
| Static files | URL / Directory | `/static/` → `/home/KULLANICIADIN/defter-on-muhasebe/staticfiles` |
| Security | Force HTTPS | **Enabled** |

4. **Code** bölümündeki **WSGI configuration file** bağlantısına tıkla. Dosyanın **tüm** içeriğini sil,
   yerine şunu yapıştır ve **Save**'e bas (kullanıcı adını değiştirmen gerekmez):

```python
import os
import sys

path = os.path.expanduser("~/defter-on-muhasebe")
if path not in sys.path:
    sys.path.insert(0, path)

os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"

from django.core.wsgi import get_wsgi_application
application = get_wsgi_application()
```

5. Web sekmesine dön, en üstteki yeşil **Reload** düğmesine bas.
6. `https://KULLANICIADIN.pythonanywhere.com` adresini aç.

## Kodu güncellemek

Bilgisayarında değişikliği GitHub'a gönderdikten sonra PythonAnywhere Bash konsolunda:

```bash
cd ~/defter-on-muhasebe && git pull && bash pythonanywhere-kurulum.sh
```

Ardından Web sekmesinde **Reload**.

## Bilmen gerekenler

- **Ücretsiz hesapta site 1 ay sonra durur.** Web sekmesindeki **"Run until 1 month from today"** düğmesine ayda bir bas.
- **Site açılmıyorsa:** Web sekmesindeki **Error log** bağlantısına bak; en alttaki satır hatayı söyler.
  "DisallowedHost" görürsen `.env` içindeki `DJANGO_ALLOWED_HOSTS` adresini kontrol et.
- **Sayfa stilsiz görünüyorsa:** Static files satırını ve `collectstatic` adımını kontrol et, sonra Reload.
- Veritabanı (`db.sqlite3`) ve şifreli belgeler (`protected_media/`) yalnızca sunucuda durur, GitHub'a gitmez.
  Yedek için **Files** sekmesinden indirebilirsin.
