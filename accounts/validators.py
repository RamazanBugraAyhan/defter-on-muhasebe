"""Şifre kuralları: Django'nun doğrulayıcıları, kullanıcıya anlaşılır Türkçe mesajlarla."""
from django.contrib.auth import password_validation as pv


class MinimumLengthValidator(pv.MinimumLengthValidator):
    def get_error_message(self):
        return f"Şifre çok kısa. En az {self.min_length} karakter olmalı."

    def get_help_text(self):
        return f"En az {self.min_length} karakter"


class CommonPasswordValidator(pv.CommonPasswordValidator):
    def get_error_message(self):
        return "Bu şifre çok yaygın (ör. 12345678, qwerty, password). Saldırganların ilk denediği şifrelerden biri."

    def get_help_text(self):
        return "Yaygın bir şifre olmamalı"


class NumericPasswordValidator(pv.NumericPasswordValidator):
    def get_error_message(self):
        return "Şifre yalnızca rakamlardan oluşamaz. Harf veya simge de ekleyin."

    def get_help_text(self):
        return "Yalnızca rakam olmamalı"


class UserAttributeSimilarityValidator(pv.UserAttributeSimilarityValidator):
    def get_error_message(self):
        return "Şifre kullanıcı adınıza veya e-posta adresinize çok benziyor."

    def get_help_text(self):
        return "Kullanıcı adınıza / e-postanıza benzememeli"
