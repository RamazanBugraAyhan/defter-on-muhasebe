#!/usr/bin/env bash
# Defter: PythonAnywhere kurulum / güncelleme betiği.
# Kullanım (PythonAnywhere Bash konsolunda, proje klasörünün içinde):  bash pythonanywhere-kurulum.sh
# Tekrar çalıştırmak güvenlidir: var olan .env dosyasına ve veritabanına dokunmaz.
set -euo pipefail

PROJE="$(cd "$(dirname "$0")" && pwd)"
KULLANICI="$(whoami)"
PY="${PY:-python3.12}"
VENV="$HOME/.virtualenvs/defter"
ADRES="$KULLANICI.pythonanywhere.com"

cd "$PROJE"

echo "1/5 Sanal ortam: $VENV"
if [ ! -x "$VENV/bin/python" ]; then
  "$PY" -m venv "$VENV"
fi
"$VENV/bin/python" -m pip install --quiet --upgrade pip
"$VENV/bin/python" -m pip install --quiet -r requirements.txt

echo "2/5 Gizli ayarlar (.env)"
if [ -f .env ]; then
  echo "    .env zaten var, değiştirilmedi."
else
  "$VENV/bin/python" - "$ADRES" <<'PYEOF'
import secrets, sys
from cryptography.fernet import Fernet
adres = sys.argv[1]
icerik = f"""# Canlı ortam ayarları. Bu dosyayı kimseyle paylaşmayın, GitHub'a göndermeyin.
DJANGO_DEBUG=0
DJANGO_SECRET_KEY={secrets.token_urlsafe(50)}
# DİKKAT: Bu anahtar kaybolursa şifreli alanlar ve yüklenen belgeler okunamaz. Güvenli bir yere yedekleyin.
FILE_ENCRYPTION_KEY={Fernet.generate_key().decode()}
DJANGO_ALLOWED_HOSTS={adres}
DJANGO_CSRF_TRUSTED_ORIGINS=https://{adres}
# HTTPS yönlendirmesini PythonAnywhere'in Web sekmesindeki "Force HTTPS" yapar.
DJANGO_SSL_REDIRECT=0
DJANGO_CLIENT_IP_HEADER=HTTP_X_REAL_IP
SESSION_IDLE_MINUTES=15
SESSION_MAX_HOURS=12
"""
with open(".env", "x", encoding="utf-8") as f:
    f.write(icerik)
PYEOF
  chmod 600 .env
  echo "    .env oluşturuldu (anahtarlar rastgele üretildi)."
fi

echo "3/5 Veritabanı tabloları"
"$VENV/bin/python" manage.py migrate --noinput

echo "4/5 Statik dosyalar"
"$VENV/bin/python" manage.py collectstatic --noinput --clear >/dev/null

echo "5/5 Ayar kontrolü"
"$VENV/bin/python" manage.py check --deploy --fail-level ERROR

cat <<MSG

Kurulum tamam. Web sekmesinde şunları girin:
  Source code ve Working directory : $PROJE
  Virtualenv                       : $VENV
  Static files  URL: /static/   Directory: $PROJE/staticfiles
  Security > Force HTTPS           : Açık
Sonra yeşil "Reload" düğmesine basın. Adres: https://$ADRES
MSG
