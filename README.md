# Defter: Güvenli Ön Muhasebe, Fatura Takip ve Gelir-Gider Analizi

Django ile yazılmış, çok şirketli ve çok kullanıcılı bir ön muhasebe web uygulaması.

## Modüller (1. aşama)

- **Şirket ve roller:** bir kullanıcı birden çok şirkette olabilir. Roller: Yönetici (her şey), Muhasebeci (kayıt girer), Sadece görüntüleme.
- **Cari hesaplar:** müşteri / tedarikçi kartları, açılış bakiyesi, vade günü, güncel bakiye, tarih aralıklı **hesap ekstresi** (ekranda, Excel ve yazdırılabilir PDF).
- **Ürün ve hizmetler:** kod, birim, alış/satış fiyatı, KDV. Faturada seçince fiyat ve KDV otomatik dolar.
- **Satış ve alış faturaları:** kalem kalem (miktar, birim fiyat, iskonto, KDV), otomatik numara (SF2026000001), vade, belge tipi (kağıt / e-Fatura / e-Arşiv, ETTN alanı), PDF/JPG/XML belge ekleme, iptal, **yazdırılabilir A4 fatura çıktısı**.
- **Tahsilat ve ödeme:** faturaya bağlı kısmi veya tam ödeme, fatura durumu (Bekliyor / Kısmi / Ödendi / Vadesi geçti).
- **Kasa ve bankalar:** kasa, banka, kredi kartı hesapları, güncel bakiyeler, hesaplar arası virman.
- **Para hareketleri:** tahsilat, ödeme, masraf, diğer gelir; filtreleme ve Excel'e aktarma.
- **Genel durum ekranı:** Kasa + Alacak − Borç = Net durum denklemi, 12 aylık satış/gider/kâr grafiği, nakit akışı, vade yaşlandırma, vadesi gelen tahsilat ve ödemeler, gider dağılımı, en çok satış yapılan müşteriler.
- **Raporlar:** dönemsel kâr-zarar, KDV özeti (hesaplanan / indirilecek / ödenecek), alacak ve borç yaşlandırma, müşteri ve tedarikçi sıralaması.
- **İşlem kayıtları:** kim, ne zaman, hangi IP'den ne yaptı (değiştirilemez).

## Güvenlik

| Tehdit | Önlem |
|---|---|
| Şifre sızıntısı | Argon2 hash, en az 10 karakter, yaygın şifreler reddedilir |
| Kaba kuvvet | Kullanıcı adı + IP başına 5 hatalı denemede 15 dk kilit |
| Şirketler arası erişim (IDOR) | Tüm sorgular aktif şirkete göre süzülür, başka şirketin kaydı 404 döner |
| Yetki aşımı | Rol kontrolü her görünümde (görüntüleyici yazamaz, muhasebeci kullanıcı yönetemez); son yönetici kaldırılamaz |
| Hassas veri | Vergi/TC no, IBAN ve özel notlar veritabanında Fernet (AES + HMAC) ile şifreli |
| Dosyalar | Şifreli, web kökü dışında, rastgele adla; uzantı + dosya imzası + boyut kontrolü |
| SQL injection / XSS / CSRF | Django ORM, otomatik kaçış, sıkı CSP (satır içi script ve stil yok), CSRF token |
| Clickjacking, önbellek | `X-Frame-Options: DENY`, oturum açıkken `Cache-Control: no-store` |
| CSV enjeksiyonu | `= + - @` ile başlayan hücreler etkisizleştirilir |
| Veri tutarlılığı | Fazla tahsilat engellenir, ödemesi olan fatura silinemez/iptal edilemez, toplam ödenenin altına inemez |

## Kod haritası (nerede ne var?)

| Klasör / dosya | Ne yapar |
|---|---|
| `config/settings.py` | Tüm ayarlar: Argon2, oturum süresi, çerez güvenliği, giriş kilidi limitleri, katman (middleware) sırası |
| `config/middleware.py` | CSP, Permissions-Policy ve `no-store` güvenlik başlıkları |
| `accounts/` | Giriş, kayıt, çıkış. `ratelimit.py` kaba kuvvet kilidi, `middleware.py` oturum zaman aşımı |
| `core/models.py` | Şirket, üyelik (rol) ve işlem kaydı (AuditLog) tabloları |
| `core/middleware.py` + `core/permissions.py` | Aktif şirketi belirler ve her görünümde rol kontrolü yapar (şirket izolasyonu) |
| `core/crypto.py` | Fernet ile şifreli veritabanı alanı ve şifreli dosya saklama |
| `core/audit.py` | `log_action`: kim, ne zaman, hangi IP'den ne yaptı |
| `core/crud.py` | Ortak ekle/düzenle/sil akışı (başka şirketin kaydına 404) |
| `core/fields.py` | Seçim kutularındaki "Diğer (kendim yazacağım)" seçeneği |
| `contacts/` | Cari kartları; `services.py` bakiye ve ekstre hesabı |
| `products/` | Ürün ve hizmetler |
| `invoices/` | Satış/alış faturaları, kalemler, tahsilat/ödeme, belge yükleme (`forms.py` dosya imzası kontrolü) |
| `finance/` | Kasa/banka hesapları, para hareketleri, virman, kategoriler |
| `reports/services.py` | Kâr-zarar, KDV, yaşlandırma, aylık grafik verileri |
| `templates/`, `static/` | Ekranlar, stil (CSS) ve animasyonlar (GSAP) |
| `tests/test_app.py` | Güvenlik ve hesaplama testleri (44 test) |

## Kurulum (Windows)

```bat
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
python manage.py migrate
python manage.py demo_veri
python manage.py runserver
```

macOS/Linux'ta `source venv/bin/activate` ve `cp .env.example .env` kullanın.
http://127.0.0.1:8000 adresini açın. Demo kullanıcı: **demo / Demo-Sifre-2026!**

## Telefondan açma (aynı Wi-Fi)

1. Telefon ve bilgisayar aynı Wi-Fi ağında olsun.
2. Bir kereliğine `guvenlik-duvari-izni.bat` dosyasına sağ tıklayıp **Yönetici olarak çalıştır** deyin. Bu, 8000 numaralı porta yalnızca aynı ağdaki cihazlardan bağlantı izni verir.
3. `telefonda-ac.bat` dosyasına çift tıklayın (veya `python manage.py telefon`). Ekranda yazan `http://192.168.x.x:8000` adresini telefonun tarayıcısında açın.

Bilgisayarın yerel ağ adresi geliştirme modunda (`DJANGO_DEBUG=1`) otomatik olarak izinli adreslere eklenir; `.env` dosyasına IP yazmanız gerekmez.

## Testler

```bash
python manage.py test tests
```

## Tasarım

- Yazı tipleri (yerel, OFL lisanslı): **Bricolage Grotesque** başlıklar ve büyük rakamlar, **Instrument Sans** metin, **JetBrains Mono** tutar ve belge numaraları.
- Renk: mürekkep laciverti (#15233B) ve kaşe moru (#5A35C8); gelir yeşil, gider kırmızı.
- Hareket (GSAP 3): genel durumda denge denkleminin sırayla kurulması ve sayaçlar, ödeme tamamlanınca faturaya inen "TAHSİL EDİLDİ / ÖDENDİ" kaşesi, kayan bildirimler, fatura kalemlerinde canlı toplam animasyonu, sayfalar arası yumuşak geçiş. "Hareketi azalt" ayarı açık olan kullanıcılarda animasyonlar kapanır.
- Tasarım ilkeleri GitHub'daki frontend-design (Anthropic), Impeccable, UI UX Pro Max, GSAP skills ve LottieFiles Motion Design rehberlerinden alındı.

## Üretime alırken

PythonAnywhere'de ücretsiz yayınlama adımları: [PYTHONANYWHERE.md](PYTHONANYWHERE.md).


`.env` içinde `DJANGO_DEBUG=0`, güçlü `DJANGO_SECRET_KEY`, yedeklenmiş `FILE_ENCRYPTION_KEY`, doğru `DJANGO_ALLOWED_HOSTS`; PostgreSQL, gunicorn + HTTPS'li nginx, giriş kilidi için Redis önbelleği ve `collectstatic`.

## 2. aşama (planlanan)

Stok hareketleri, teklif ve faturaya çevirme, çek/senet takibi, döviz, tekrarlayan faturalar, e-Fatura entegratör bağlantısı.
