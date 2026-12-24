import uuid
from decimal import Decimal
from datetime import date
from pathlib import Path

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


# Lavozim pog'onalari — yuqoridan pastga. O'rindoshlik lavozimi asosiydan bir pog'ona past bo'ladi;
# eng quyi pog'ona (stajor-o'qituvchi) uchun o'rindoshlik ham stajor-o'qituvchi.
RANKS = ["professor", "dotsent", "katta", "assistent", "stajor"]


def lower_rank(position):
    """O'rindoshlik lavozimi: asosiydan bir pog'ona past, stajor uchun — stajor; lavozim yo'q bo'lsa — None."""
    if position not in RANKS:
        return None
    i = RANKS.index(position)
    return RANKS[min(i + 1, len(RANKS) - 1)]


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


class Approval(models.TextChoices):
    APPROVED = "approved", "Tasdiqlangan"
    PENDING = "pending", "Tasdiq kutilmoqda"
    REJECTED = "rejected", "Rad etilgan"


class User(AbstractUser):
    role = models.CharField("Rol", max_length=10, choices=Role.choices, default=Role.PO)
    approval = models.CharField("Ro'yxatdan o'tish holati", max_length=10, choices=Approval.choices,
                                default=Approval.APPROVED)
    rejection_reason = models.CharField("Rad etish sababi", max_length=300, blank=True)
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

    # Telegram bildirishnomalari
    telegram_chat_id = models.CharField("Telegram chat ID", max_length=32, blank=True, editable=False)
    telegram_link_token = models.CharField(max_length=64, blank=True, editable=False, db_index=True)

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
    def active_delegation(self):
        """Bugun amalda bo'lgan vakolat (PO mudir vazifasini bajaruvchi bo'lsa)."""
        if not hasattr(self, "_active_delegation"):
            self._active_delegation = None
            if self.pk and self.role == Role.PO:
                from django.utils import timezone

                today = timezone.localdate()
                self._active_delegation = self.delegations.filter(start_date__lte=today, end_date__gte=today).first()
        return self._active_delegation

    @property
    def is_acting_mudir(self):
        return self.active_delegation is not None

    @property
    def can_review(self):
        """To'liq mudir huquqlari: administrator, mudir yoki vakolat berilgan o'rinbosar."""
        return self.is_admin_role or self.is_mudir or self.is_acting_mudir

    @property
    def review_groups(self):
        """None — barcha yo'nalishlar; aks holda mas'ul bo'lgan yo'nalishlar ro'yxati."""
        if self.can_review:
            return None
        if not hasattr(self, "_review_groups"):
            self._review_groups = list(self.review_assignments.values_list("group", flat=True)) if self.pk else []
        return self._review_groups

    @property
    def is_group_reviewer(self):
        return not self.can_review and bool(self.review_groups)

    @property
    def can_review_any(self):
        return self.can_review or self.is_group_reviewer

    # ---- lavozimlar (asosiy + o'rindoshlik)
    def position_parts(self):
        """[(lavozim, stavka, belgi)] — asosiy shtat va ichki o'rindoshlik.

        O'rindoshlik lavozimi asosiydan bir pog'ona past, stajor uchun — stajor (lower_rank); asosiy lavozim
        o'zgarsa, o'rindoshlik ham avtomatik o'zgaradi."""
        if not self.position:
            return []
        parts = [(self.position, self.rate, "asosiy")]
        low = lower_rank(self.position)
        if self.pk and low:
            extras = getattr(self, "_prefetched_objects_cache", {}).get("extra_positions")
            for e in (extras if extras is not None else self.extra_positions.all()):
                parts.append((low, e.rate, "o'rindoshlik"))
        return parts

    @property
    def has_extra_post(self):
        return len(self.position_parts()) > 1

    @property
    def total_rate(self):
        from decimal import Decimal
        return sum((r for _, r, _ in self.position_parts()), Decimal(0)) or self.rate

    @property
    def position_label(self):
        """«Dotsent» yoki «Dotsent (1) + Katta o'qituvchi (0,5)»."""
        parts = self.position_parts()
        if len(parts) <= 1:
            return self.get_position_display()
        names = dict(Position.choices)

        def num(v):
            return f"{v.normalize():f}".replace(".", ",")
        main = f"{names.get(parts[0][0])} ({num(parts[0][1])})"
        extra = ", ".join(f"{names.get(p, p)} — o'rindosh ({num(r)})" for p, r, _ in parts[1:])
        return f"{main} + {extra}"

    PROFILE_FIELDS = [
        "last_name", "first_name", "middle_name", "email", "phone", "birth_date", "position", "hire_date", "photo",
    ]

    @property
    def legacy_education(self):
        """Eski profildagi «Tamomlagan OTM» yozuvi diplomlar bo'limiga hali o'tkazilmagan bo'lsa — matn."""
        if not self.education_institution or not self.pk or self.education_records.exists():
            return ""
        parts = [self.education_institution, str(self.graduation_year or ""), self.specialty]
        return ", ".join(p for p in parts if p)

    @property
    def profile_completeness(self):
        """Profil maydonlari + kamida bitta diplom (Hujjatlarim → Ma'lumoti)."""
        filled = sum(1 for f in self.PROFILE_FIELDS if getattr(self, f))
        has_edu = bool(self.pk and (self.education_records.exists() or self.education_institution))
        return round((filled + has_edu) * 100 / (len(self.PROFILE_FIELDS) + 1))


# --------------------------------------------------------------------------- shaxsiy hujjatlar

def personal_doc_path(instance, filename):
    ext = Path(filename).suffix.lower()
    return f"personal/{instance.user_id}/{uuid.uuid4().hex}{ext}"


class PersonalDocument(models.Model):
    """Barcha shaxsiy hujjat yozuvlari uchun umumiy maydonlar."""

    file = models.FileField("Hujjat nusxasi (PDF yoki rasm)", upload_to=personal_doc_path, blank=True)
    original_filename = models.CharField(max_length=255, blank=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True

    @property
    def file_ext(self):
        return Path(self.file.name).suffix.lower().lstrip(".") if self.file else ""


class IdentityDocument(PersonalDocument):
    """Shaxsni tasdiqlovchi hujjat (ID karta yoki pasport) nusxasi. Faqat egasi va administrator ko'radi."""

    class DocType(models.TextChoices):
        ID_CARD = "id_karta", "ID karta"
        PASSPORT = "pasport", "Biometrik pasport"

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="identity_document")
    doc_type = models.CharField("Hujjat turi", max_length=10, choices=DocType.choices, default=DocType.ID_CARD)
    issue_date = models.DateField("Berilgan sana", null=True, blank=True)
    expiry_date = models.DateField("Amal qilish muddati", null=True, blank=True)

    class Meta:
        verbose_name = "Shaxsni tasdiqlovchi hujjat"
        verbose_name_plural = "Shaxsni tasdiqlovchi hujjatlar"

    def __str__(self):
        return f"{self.user} — {self.get_doc_type_display()}"


class EducationRecord(PersonalDocument):
    """Ma'lumoti va ilmiy darajasi: bakalavr, magistr, PhD, DSc."""

    class Level(models.TextChoices):
        BACHELOR = "bakalavr", "Bakalavr"
        SPECIALIST = "mutaxassis", "Mutaxassis (5 yillik oliy ma'lumot)"
        MASTER = "magistr", "Magistr"
        PHD = "phd", "Falsafa doktori (PhD)"
        DSC = "dsc", "Fan doktori (DSc)"

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="education_records")
    level = models.CharField("Daraja", max_length=12, choices=Level.choices)
    institution = models.CharField("Qayerda (OTM yoki ilmiy kengash)", max_length=300)
    specialty = models.CharField("Mutaxassislik / ixtisoslik", max_length=300, blank=True)
    date = models.DateField("Qachon (diplom berilgan sana)")
    doc_number = models.CharField("Diplom raqami", max_length=60, blank=True)

    class Meta:
        ordering = ["date"]
        verbose_name = "Ma'lumoti / ilmiy darajasi"
        verbose_name_plural = "Ma'lumoti va ilmiy darajalari"

    def __str__(self):
        return f"{self.get_level_display()} — {self.institution}"


class AcademicTitleRecord(PersonalDocument):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="title_records")
    title = models.CharField("Ilmiy unvon", max_length=10,
                             choices=[c for c in AcademicTitle.choices if c[0]])
    issued_by = models.CharField("Kim tomonidan berilgan", max_length=300, default="OAK")
    date = models.DateField("Qachon berilgan")
    doc_number = models.CharField("Attestat raqami", max_length=60, blank=True)

    class Meta:
        ordering = ["date"]
        verbose_name = "Ilmiy unvon"
        verbose_name_plural = "Ilmiy unvonlar"

    def __str__(self):
        return f"{self.get_title_display()} ({self.date:%Y})"


class QualificationCourse(PersonalDocument):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="qualification_courses")
    name = models.CharField("Kurs nomi / yo'nalishi", max_length=300)
    organization = models.CharField("Qayerda o'tagan (tashkilot)", max_length=300)
    start_date = models.DateField("Boshlanish sanasi")
    end_date = models.DateField("Tugash sanasi")
    hours = models.PositiveSmallIntegerField("Hajmi (soat)", null=True, blank=True)
    certificate_number = models.CharField("Sertifikat raqami", max_length=60, blank=True)

    class Meta:
        ordering = ["-end_date"]
        verbose_name = "Malaka oshirish"
        verbose_name_plural = "Malaka oshirish kurslari"

    def __str__(self):
        return self.name


class LanguageCertificate(PersonalDocument):
    LANGUAGES = [
        ("ingliz", "Ingliz tili"), ("rus", "Rus tili"), ("nemis", "Nemis tili"), ("fransuz", "Fransuz tili"),
        ("koreys", "Koreys tili"), ("yapon", "Yapon tili"), ("xitoy", "Xitoy tili"), ("turk", "Turk tili"),
        ("arab", "Arab tili"), ("boshqa", "Boshqa til"),
    ]
    EXPIRING_DAYS = 90

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="language_certificates")
    language = models.CharField("Til", max_length=10, choices=LANGUAGES)
    certificate = models.CharField("Sertifikat turi", max_length=100,
                                   help_text="Masalan: IELTS, CEFR, TOEFL, TestDaF, TOPIK, Milliy sertifikat")
    level = models.CharField("Daraja yoki ball", max_length=30, help_text="Masalan: B2, C1, 6.5")
    issue_date = models.DateField("Qachon olingan")
    expiry_date = models.DateField("Amal qilish muddati (qachongacha)", null=True, blank=True,
                                   help_text="Muddatsiz bo'lsa bo'sh qoldiring")

    class Meta:
        ordering = ["-issue_date"]
        verbose_name = "Til sertifikati"
        verbose_name_plural = "Til sertifikatlari"

    def __str__(self):
        return f"{self.get_language_display()} — {self.certificate} {self.level}"

    @property
    def validity(self):
        """'muddatsiz' | 'amalda' | 'tugayapti' | 'tugagan'"""
        if not self.expiry_date:
            return "muddatsiz"
        today = date.today()
        if self.expiry_date < today:
            return "tugagan"
        if (self.expiry_date - today).days <= self.EXPIRING_DAYS:
            return "tugayapti"
        return "amalda"


def sync_degree_and_title(user):
    """Yuklangan diplom va attestatlarga qarab profildagi ilmiy daraja/unvonni yangilaydi."""
    changed = []
    levels = set(user.education_records.values_list("level", flat=True))
    degree = "dsc" if "dsc" in levels else ("phd" if "phd" in levels else None)
    if degree and user.academic_degree != degree:
        user.academic_degree = degree
        changed.append("academic_degree")
    latest = user.title_records.order_by("-date").first()
    if latest and user.academic_title != latest.title:
        user.academic_title = latest.title
        changed.append("academic_title")
    if changed:
        user.save(update_fields=changed)
    return changed


# --------------------------------------------------------------------------- Ma'lumotnoma (obyektivka)

class Objektivka(models.Model):
    """Ma'lumotnoma (3.5-shakl) uchun profilda yo'q qo'shimcha ma'lumotlar."""

    class EducationLevel(models.TextChoices):
        HIGHER = "oliy", "oliy"
        INCOMPLETE = "oliy_t", "oliy (tugallanmagan)"
        SPECIAL = "orta_maxsus", "o'rta maxsus"
        SECONDARY = "orta", "o'rta"

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="objektivka")
    current_post = models.CharField(
        "Hozirgi ish joyi va lavozimi (to'liq)", max_length=400, blank=True,
        help_text="Qisqartirishsiz, masalan: «Andijon davlat texnika instituti Axborot texnologiyalari kafedrasi "
                  "dotsenti». Bo'sh qolsa, tashkilot, kafedra va lavozimingizdan tuziladi.")
    post_since = models.DateField("Shu lavozimda qachondan", null=True, blank=True,
                                  help_text="Bo'sh qolsa, kafedraga ishga kirgan sana olinadi")
    birth_place = models.CharField("Tug'ilgan joyi", max_length=300, blank=True,
                                   help_text="To'liq: «Andijon viloyati, Asaka tumani»")
    nationality = models.CharField("Millati", max_length=60, blank=True)
    party = models.CharField("Partiyaviyligi", max_length=200, blank=True, default="yo'q",
                             help_text="Partiya a'zosi bo'lsangiz — nomini to'liq yozing, aks holda «yo'q»")
    education_level = models.CharField("Ma'lumoti", max_length=12, choices=EducationLevel.choices,
                                       default=EducationLevel.HIGHER)
    science_branch = models.CharField(
        "Ilmiy daraja fan sohasi", max_length=120, blank=True,
        help_text="Masalan: «texnika fanlari» → «texnika fanlari bo'yicha falsafa doktori (PhD) (2021)»")
    languages = models.CharField("Qaysi chet tillarini biladi", max_length=200, blank=True,
                                 help_text="Faqat mukammal biladiganlaringiz, masalan: «rus, ingliz». "
                                           "Bo'sh qolsa, til sertifikatlaridan olinadi.")
    state_awards = models.CharField("Davlat mukofotlari", max_length=400, blank=True, default="yo'q")
    deputy = models.CharField("Deputatlik yoki saylanadigan organlar a'zoligi", max_length=400, blank=True,
                              default="yo'q")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Ma'lumotnoma"
        verbose_name_plural = "Ma'lumotnomalar"

    def __str__(self):
        return f"Ma'lumotnoma: {self.user}"


class WorkHistory(models.Model):
    """Mehnat faoliyati qatori: «2001-2003 yy. - ... o'qituvchisi»."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="work_history")
    start_year = models.PositiveSmallIntegerField("Boshlangan yil")
    end_year = models.PositiveSmallIntegerField("Tugagan yil", null=True, blank=True,
                                                help_text="Hozir ham shu yerda bo'lsangiz — bo'sh qoldiring")
    text = models.CharField("Ish (o'qish) joyi va lavozimi", max_length=400,
                            help_text="To'liq, qisqartirishsiz: «… universiteti … kafedrasi o'qituvchisi»")

    class Meta:
        ordering = ["start_year", "end_year", "pk"]
        verbose_name = "Mehnat faoliyati"
        verbose_name_plural = "Mehnat faoliyati"

    def __str__(self):
        return f"{self.period} - {self.text}"

    @property
    def period(self):
        if self.end_year is None:
            return f"{self.start_year} y. - h.v."
        if self.end_year == self.start_year:
            return f"{self.start_year} y."
        return f"{self.start_year}-{self.end_year} yy."


class Relative(models.Model):
    """Yaqin qarindosh (ma'lumotnomaning orqa tomoni)."""

    class Kinship(models.TextChoices):
        FATHER = "otasi", "Otasi"
        MOTHER = "onasi", "Onasi"
        BROTHER_OLD = "akasi", "Akasi"
        SISTER_OLD = "opasi", "Opasi"
        BROTHER_YOUNG = "ukasi", "Ukasi"
        SISTER_YOUNG = "singlisi", "Singlisi"
        SPOUSE = "turmush", "Turmush o'rtog'i"
        SON = "ogli", "O'g'li"
        DAUGHTER = "qizi", "Qizi"
        FATHER_IN_LAW = "qaynota", "Qaynotasi"
        MOTHER_IN_LAW = "qaynona", "Qaynonasi"

    ORDER = {"otasi": 0, "onasi": 1, "akasi": 2, "opasi": 2, "ukasi": 2, "singlisi": 2, "turmush": 3,
             "ogli": 4, "qizi": 4, "qaynota": 5, "qaynona": 6}

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="relatives")
    kinship = models.CharField("Qarindoshligi", max_length=10, choices=Kinship.choices)
    full_name = models.CharField("Familiyasi, ismi va otasining ismi", max_length=200)
    maiden_name = models.CharField("Turmushga chiqishdan oldingi familiyasi", max_length=100, blank=True)
    birth_year = models.PositiveSmallIntegerField("Tug'ilgan yili")
    birth_place = models.CharField("Tug'ilgan joyi", max_length=300,
                                   help_text="To'liq: «Farg'ona viloyati, Qo'qon shahri»")
    workplace = models.CharField(
        "Ish joyi va lavozimi", max_length=400,
        help_text="To'liq. Pensiyada bo'lsa: «Pensiyada (50-maktab o'qituvchisi)». Vafot etgan bo'lsa — "
                  "oldingi lavozimi, yil quyida.")
    residence = models.CharField("Turar joyi", max_length=400, blank=True,
                                 help_text="To'liq: viloyat, tuman (shahar), mahalla/ko'cha, uy, xonadon")
    death_year = models.PositiveSmallIntegerField("Vafot etgan yili", null=True, blank=True)

    class Meta:
        verbose_name = "Yaqin qarindosh"
        verbose_name_plural = "Yaqin qarindoshlar"

    def __str__(self):
        return f"{self.get_kinship_display()}: {self.full_name}"

    @property
    def sort_key(self):
        return (self.ORDER.get(self.kinship, 9), self.birth_year or 0, self.pk or 0)


class ExtraPosition(models.Model):
    """Qo'shimcha lavozim/stavka: ichki o'rindoshlik (masalan, dotsent 1 + katta o'qituvchi 0,5).
    Reja har bir lavozim normasi × stavka yig'indisidan hisoblanadi."""

    class Kind(models.TextChoices):
        INTERNAL = "ichki", "Ichki o'rindoshlik"
        EXTRA = "qoshimcha", "Qo'shimcha stavka"

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="extra_positions")
    position = models.CharField("Lavozimi", max_length=20, choices=Position.choices)
    rate = models.DecimalField("Stavka", max_digits=3, decimal_places=2, default=Decimal("0.5"))
    kind = models.CharField("Turi", max_length=10, choices=Kind.choices, default=Kind.INTERNAL)

    class Meta:
        ordering = ["pk"]
        verbose_name = "Qo'shimcha lavozim"
        verbose_name_plural = "Qo'shimcha lavozimlar"

    def __str__(self):
        return f"{self.user}: {self.get_position_display()} ({self.rate})"
