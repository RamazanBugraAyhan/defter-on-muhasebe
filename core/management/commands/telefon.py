"""Uygulamayı aynı Wi-Fi'daki telefon/tabletten açılabilecek şekilde başlatır.

Kullanım: python manage.py telefon [--port 8000]
"""
import os

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Sunucuyu yerel ağa açık başlatır ve telefonda açılacak adresi yazar."

    def add_arguments(self, parser):
        parser.add_argument("--port", type=int, default=8000)

    def handle(self, *args, **opts):
        if not settings.DEBUG:
            raise CommandError(
                "Bu komut yalnızca geliştirme modunda çalışır. .env dosyasında DJANGO_DEBUG=1 olmalı."
            )
        port = opts["port"]
        addresses = settings.LAN_ADDRESSES
        if os.environ.get("RUN_MAIN") == "true":  # yeniden yükleyici alt süreci: tekrar yazma
            return call_command("runserver", f"0.0.0.0:{port}", use_reloader=True)
        line = "=" * 56
        self.stdout.write(line)
        if addresses:
            self.stdout.write("Telefonda (aynı Wi-Fi'da) şu adresi açın:\n")
            self.stdout.write(self.style.SUCCESS(f"    http://{addresses[0]}:{port}"))
            if len(addresses) > 1:
                others = ", ".join(f"http://{ip}:{port}" for ip in addresses[1:])
                self.stdout.write(f"\n(Açılmazsa diğer olası adresler: {others})")
            self.stdout.write(
                "\nÖnce bu adresi bilgisayarın kendi tarayıcısında deneyin."
                "\nBilgisayarda açılıp telefonda açılmıyorsa:"
                "\n  - 'guvenlik-duvari-izni.bat' dosyasına sağ tıklayıp 'Yönetici olarak çalıştır'"
                "\n  - Telefonda mobil veriyi kapatın, VPN varsa kapatın"
                "\n  - Misafir (Guest) Wi-Fi'da cihazlar birbirini göremez; ana ağa bağlanın"
            )
        else:
            self.stdout.write(self.style.WARNING(
                "Yerel ağ adresi bulunamadı. Bilgisayar Wi-Fi'a bağlı mı?"
            ))
        self.stdout.write(f"\nBu bilgisayarda: http://127.0.0.1:{port}")
        self.stdout.write(line)
        call_command("runserver", f"0.0.0.0:{port}", use_reloader=True)
