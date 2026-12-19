from django.contrib.auth.models import AbstractUser
from django.db import models


class Role(models.TextChoices):
    ADMIN = "admin", "Administrator"
    MUDIR = "mudir", "Kafedra mudiri"
    PO = "po", "Professor-o'qituvchi"


class Position(models.TextChoices):
    """Lavozimlar — SHIR rejasidagi qatorlar bilan bir xil."""

    PROFESSOR = "professor", "Professor"
    DOTSENT = "dotsent", "Dotsent"
    KATTA = "katta", "Katta o'qituvchi"
    ASSISTENT = "assistent", "Assistent"
    STAJOR = "stajor", "Stajor-o'qituvchi"


class Degree(models.TextChoices):
    NONE = "", "Yo'q"
    PHD = "phd", "Falsafa doktori (PhD)"
    DSC = "dsc", "Fan doktori (DSc)"


class AcademicTitle(models.TextChoices):
    NONE = "", "Yo'q"
    DOTSENT = "dotsent", "Dotsent"
    PROFESSOR = "professor", "Professor"
    SENIOR_RESEARCHER = "kix", "Katta ilmiy xodim"


class EmploymentType(models.TextChoices):
    MAIN = "asosiy", "Asosiy shtat"
    INTERNAL = "ichki", "Ichki o'rindosh"
    EXTERNAL = "tashqi", "Tashqi o'rindosh"
    HOURLY = "soatbay", "Soatbay"


class Gender(models.TextChoices):
    MALE = "erkak", "Erkak"
    FEMALE = "ayol", "Ayol"


def user_photo_path(instance, filename):
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "jpg"
    return f"photos/{instance.username}.{ext}"


class User(AbstractUser):
    role = models.CharField("Rol", max_length=10, choices=Role.choices, default=Role.PO)
    middle_name = models.CharField("Otasining ismi", max_length=100, blank=True)

    # Ish joyi ma'lumotlari
    position = models.CharField("Lavozimi", max_length=20, choices=Position.choices, blank=True)
    employment_type = models.CharField(
        "Ishlash shakli", max_length=10, choices=EmploymentType.choices, default=EmploymentType.MAIN
    )
    rate = models.DecimalField("Stavka", max_digits=3, decimal_places=2, default=1)
    hire_date = models.DateField("Kafedraga ishga kirgan sana", null=True, blank=True)
    pedagogical_experience = models.PositiveSmallIntegerField("Pedagogik staji (yil)", null=True, blank=True)

    # Ilmiy daraja va unvon
    academic_degree = models.CharField("Ilmiy darajasi", max_length=5, choices=Degree.choices, blank=True)
    academic_title = models.CharField("Ilmiy unvoni", max_length=10, choices=AcademicTitle.choices, blank=True)
    science_field = models.CharField("Ixtisosligi (shifr va nomi)", max_length=255, blank=True)

    # Shaxsiy ma'lumotlar
    birth_date = models.DateField("Tug'ilgan sana", null=True, blank=True)
    gender = models.CharField("Jinsi", max_length=5, choices=Gender.choices, blank=True)
    phone = models.CharField("Telefon", max_length=30, blank=True)
    photo = models.ImageField("Rasm", upload_to=user_photo_path, blank=True)

    # Ma'lumoti
    education_institution = models.CharField("Tamomlagan OTM", max_length=255, blank=True)
    graduation_year = models.PositiveSmallIntegerField("Tamomlagan yili", null=True, blank=True)
    specialty = models.CharField("Diplom bo'yicha mutaxassisligi", max_length=255, blank=True)

    # Ilmiy profillar
    orcid = models.CharField("ORCID", max_length=40, blank=True)
    scopus_id = models.CharField("Scopus Author ID", max_length=40, blank=True)
    google_scholar = models.URLField("Google Scholar profili", blank=True)
    h_index = models.PositiveSmallIntegerField("h-indeks (Scopus)", default=0)
    scopus_citations = models.PositiveIntegerField("Iqtiboslar soni (Scopus)", default=0)

    bio = models.TextField("Qo'shimcha ma'lumot", blank=True)

    class Meta:
        ordering = ["last_name", "first_name"]
        verbose_name = "Foydalanuvchi"
        verbose_name_plural = "Foydalanuvchilar"

    def __str__(self):
        return self.full_name

    def save(self, *args, **kwargs):
        if self.is_superuser:
            self.role = Role.ADMIN
        if self.role == Role.ADMIN:
            # Administrator Django admin panelidan ham foydalana oladi.
            self.is_staff = True
            self.is_superuser = True
        super().save(*args, **kwargs)

    @property
    def full_name(self):
        name = " ".join(p for p in [self.last_name, self.first_name, self.middle_name] if p)
        return name or self.username

    @property
    def short_name(self):
        if not self.last_name:
            return self.username
        initials = "".join(f"{p[0]}." for p in [self.first_name, self.middle_name] if p)
        return f"{self.last_name} {initials}".strip()

    @property
    def is_admin_role(self):
        return self.is_superuser or self.role == Role.ADMIN

    @property
    def is_mudir(self):
        return self.role == Role.MUDIR

    @property
    def is_po(self):
        return self.role == Role.PO

    @property
    def is_teacher(self):
        """Mudir ham PO ham o'z ishlarini yuklaydi va rejaga ega."""
        return self.role in (Role.MUDIR, Role.PO)

    @property
    def can_review(self):
        return self.is_admin_role or self.is_mudir

    PROFILE_FIELDS = [
        "last_name", "first_name", "middle_name", "email", "phone", "birth_date", "position",
        "education_institution", "specialty", "hire_date", "photo",
    ]

    @property
    def profile_completeness(self):
        filled = sum(1 for f in self.PROFILE_FIELDS if getattr(self, f))
        return round(filled * 100 / len(self.PROFILE_FIELDS))
