"""Muhit o'zgaruvchilaridan birinchi administratorni yaratadi (agar u hali bo'lmasa).

DJANGO_SUPERUSER_USERNAME, DJANGO_SUPERUSER_PASSWORD, DJANGO_SUPERUSER_EMAIL (ixtiyoriy).
Mavjud foydalanuvchining paroli o'zgartirilmaydi — parolni tizim ichida almashtiring.
"""
import os

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from accounts.models import Role, User


class Command(BaseCommand):
    help = "Muhit o'zgaruvchilaridan administrator yaratadi (bor bo'lsa hech narsa qilmaydi)."

    def handle(self, *args, **opts):
        username = os.environ.get("DJANGO_SUPERUSER_USERNAME", "").strip()
        password = os.environ.get("DJANGO_SUPERUSER_PASSWORD", "")
        email = os.environ.get("DJANGO_SUPERUSER_EMAIL", "").strip()
        if not username or not password:
            raise CommandError("DJANGO_SUPERUSER_USERNAME va DJANGO_SUPERUSER_PASSWORD berilmagan.")
        if User.objects.filter(username=username).exists():
            self.stdout.write(f"'{username}' allaqachon mavjud — o'zgartirilmadi.")
            return
        user = User(username=username, email=email, role=Role.ADMIN, last_name="Administrator")
        try:
            validate_password(password, user)
        except ValidationError as e:
            raise CommandError("Administrator paroli talablarga javob bermaydi: " + " ".join(e.messages))
        user.set_password(password)
        user.save()
        self.stdout.write(self.style.SUCCESS(f"Administrator '{username}' yaratildi."))
