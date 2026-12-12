"""Fernet (AES-128-CBC + HMAC-SHA256) ile şifreleme yardımcıları."""
import uuid
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.db import models


def _fernet():
    return Fernet(settings.FILE_ENCRYPTION_KEY.encode())


def encrypt_bytes(data: bytes) -> bytes:
    return _fernet().encrypt(data)


def decrypt_bytes(token: bytes) -> bytes:
    return _fernet().decrypt(token)


def _safe_path(name: str) -> Path:
    """Dosya yolu korumalı klasörün dışına çıkamasın (../ ile yol atlatmaya karşı)."""
    root = Path(settings.PROTECTED_MEDIA_ROOT).resolve()
    path = (root / name).resolve()
    if root not in path.parents:
        raise FileNotFoundError(name)
    return path


def save_encrypted_file(uploaded_file) -> str:
    """Yüklenen dosyayı şifreleyip korumalı klasöre rastgele adla yazar."""
    root = Path(settings.PROTECTED_MEDIA_ROOT)
    root.mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4().hex}.enc"
    data = b"".join(uploaded_file.chunks())
    (root / name).write_bytes(encrypt_bytes(data))
    return name


def read_encrypted_file(name: str) -> bytes:
    return decrypt_bytes(_safe_path(name).read_bytes())


def delete_encrypted_file(name: str) -> None:
    if not name:
        return
    path = _safe_path(name)
    if path.exists():
        path.unlink()


class EncryptedTextField(models.TextField):
    """Veritabanında şifreli saklanan metin alanı (arama yapılamaz)."""

    def get_prep_value(self, value):
        value = super().get_prep_value(value)
        if value in (None, ""):
            return value
        return encrypt_bytes(value.encode("utf-8")).decode("ascii")

    def from_db_value(self, value, expression, connection):
        if value in (None, ""):
            return value
        try:
            return decrypt_bytes(value.encode("ascii")).decode("utf-8")
        except InvalidToken:
            return "[şifre çözülemedi]"
