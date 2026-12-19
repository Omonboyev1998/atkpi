from datetime import date
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from activities.models import AcademicYear
from activities.shir_import import ensure_categories, import_shir

DEFAULT_XLSX = Path(settings.BASE_DIR) / "data" / "SHIR_reja_2026-2027.xlsx"


class Command(BaseCommand):
    help = "Faoliyat turlarini yaratadi va SHIR Excel rejasini o'quv yiliga yuklaydi."

    def add_arguments(self, parser):
        parser.add_argument("--year", default="2026-2027", help="O'quv yili, masalan 2026-2027")
        parser.add_argument("--xlsx", default=str(DEFAULT_XLSX), help="SHIR reja Excel fayli")
        parser.add_argument("--keep", action="store_true",
                            help="Agar shu yil uchun reja allaqachon bo'lsa, qayta yuklamaslik")

    def handle(self, *args, **opts):
        name = opts["year"]
        try:
            y1, y2 = (int(x) for x in name.split("-"))
        except ValueError:
            raise CommandError("O'quv yili 2026-2027 ko'rinishida bo'lishi kerak.")
        year, created = AcademicYear.objects.get_or_create(
            name=name,
            defaults={"start_date": date(y1, 9, 1), "end_date": date(y2, 6, 30),
                      "is_current": not AcademicYear.objects.filter(is_current=True).exists()},
        )
        ensure_categories()
        if opts["keep"] and year.norms.exists():
            self.stdout.write(f"{name} uchun reja allaqachon bor — o'zgartirilmadi.")
            return
        path = Path(opts["xlsx"])
        if not path.exists():
            raise CommandError(f"Fayl topilmadi: {path}")
        with path.open("rb") as fh:
            stats = import_shir(fh, year)
        self.stdout.write(self.style.SUCCESS(
            f"{name}: {stats['categories']} ta faoliyat turi, {stats['positions']} ta lavozim, "
            f"{stats['norms']} ta reja normasi, {stats['notes']} ta izoh yuklandi."
        ))
