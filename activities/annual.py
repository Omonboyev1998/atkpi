"""Yillik hisobot: shaxsiy ish reja (Word), uning bajarilishi va asoslari (tasdiqlovchi hujjatlar) ZIP'da."""
import re
import tempfile
import zipfile
from collections import Counter
from io import BytesIO
from pathlib import PurePosixPath

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from accounts.decorators import role_required
from accounts.models import Role, User

from . import pdf, shir
from .context_processors import get_selected_year
from .models import Status
from .services import activities_for, kafedra_progress, rating, teachers_queryset, user_progress

SECTIONS = [("oquv", "1_Oquv-uslubiy ishlar"), ("ilmiy", "2_Ilmiy-tadqiqot ishlari"),
            ("ustoz", "3_Ustoz-shogird ishlari"), ("manaviy", "4_Manaviy-marifiy ishlar")]
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def safe(name, limit=70):
    name = re.sub(r"[ʻʼ'‘’`\"]", "", str(name))
    name = re.sub(r"[^\w .,()-]+", " ", name)
    name = re.sub(r"\s+", " ", name).strip(" .")
    return (name[:limit].rstrip(" .") or "fayl")


def short(user):
    return safe(f"{user.last_name or user.username} {user.first_name[:1] + '.' if user.first_name else ''}", 40)


def _section_of(cat):
    if cat.code in shir.USTOZ:
        return "ustoz"
    return cat.group


def _can_see(viewer, teacher):
    return viewer.pk == teacher.pk or viewer.can_review


def _get_year(request):
    year = get_selected_year(request)
    if not year:
        raise PermissionDenied("O'quv yili tanlanmagan")
    return year


# --------------------------------------------------------------------------- Word: shaxsiy ish reja

@login_required
def shir_download(request, pk=None):
    teacher = request.user if pk is None else get_object_or_404(User, pk=pk)
    if not _can_see(request.user, teacher):
        raise PermissionDenied
    year = _get_year(request)
    actual = request.GET.get("tur") == "hisobot"
    post = int(request.GET["post"]) if request.GET.get("post", "").isdigit() else 0
    post = min(post, max(len(teacher.position_parts()) - 1, 0))
    return FileResponse(shir.build(teacher, year, with_actual=actual, post=post), as_attachment=True,
                        filename=shir.filename(teacher, year, actual, post), content_type=DOCX)


# --------------------------------------------------------------------------- ZIP

def _list_xlsx(teacher, year, entries):
    wb = Workbook()
    ws = wb.active
    ws.title = "Ishlar"
    head = ["№", "Bo'lim", "Faoliyat turi", "Nomi / mavzusi", "Sana", "Miqdor", "Ball", "Muallif",
            "Hammualliflar", "Nashr / tadbir joyi", "Havola", "Asos (ZIP ichidagi fayl)"]
    ws.append([f"{teacher.full_name} — {year.name} o'quv yili: tasdiqlangan ishlar va asoslari"])
    ws["A1"].font = Font(bold=True, size=12)
    ws.append([])
    ws.append(head)
    for c in ws[3]:
        c.font = Font(bold=True)
        c.fill = PatternFill("solid", fgColor="E8EEF9")
        c.alignment = Alignment(wrap_text=True, vertical="center")
    for i, (a, path) in enumerate(entries, start=1):
        co = ", ".join(u.short_name for u in a.co_users.all())
        if a.co_authors:
            co = ", ".join(x for x in [co, a.co_authors] if x)
        ws.append([i, dict(SECTIONS)[_section_of(a.category)].split("_", 1)[1], a.category.short_name, a.title,
                   a.date, float(a.quantity), float(a.quantity * a.category.points), a.user.short_name, co,
                   a.source, a.link, path or "fayl yuklanmagan"])
        ws.cell(row=ws.max_row, column=5).number_format = "DD.MM.YYYY"
    for col, w in enumerate([5, 16, 30, 50, 11, 8, 7, 18, 24, 28, 30, 50], start=1):
        ws.column_dimensions[get_column_letter(col)].width = w
    for row in ws.iter_rows(min_row=4):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = "A4"
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _copy_file(zf, field, arcname):
    try:
        field.open("rb")
        with field, zf.open(arcname, "w") as out:
            while chunk := field.read(1024 * 256):
                out.write(chunk)
        return True
    except Exception:  # noqa: BLE001 — bitta fayl o'qilmasa butun arxiv to'xtamasin
        return False


def add_teacher(zf, teacher, year, prefix=""):
    root = PurePosixPath(prefix) if prefix else PurePosixPath()
    for post, _ in shir.posts_of(teacher):
        for actual in (True, False):
            zf.writestr(str(root / shir.filename(teacher, year, actual, post)),
                        shir.build(teacher, year, actual, post).getvalue())
    acts = list(activities_for(teacher, year).filter(status=Status.APPROVED)
                .select_related("category", "user").prefetch_related("co_users").order_by("category__order", "date"))
    progress = user_progress(teacher, year)
    zf.writestr(str(root / f"Reja_bajarilishi_{short(teacher).replace(' ', '_')}.pdf"),
                pdf.teacher_pdf(teacher, year, progress, acts).content)
    used = Counter()
    entries = []
    for a in acts:
        path = ""
        if a.file:
            ext = PurePosixPath(a.original_filename or a.file.name).suffix.lower()[:8] or ""
            folder = root / "Asoslar" / dict(SECTIONS)[_section_of(a.category)] / safe(
                f"{a.category.code} {a.category.short_name}", 60)
            base = safe(f"{a.date:%Y-%m-%d} {a.title}", 80)
            used[(str(folder), base)] += 1
            if used[(str(folder), base)] > 1:
                base += f" ({used[(str(folder), base)]})"
            arc = str(folder / f"{base}{ext}")
            if _copy_file(zf, a.file, arc):
                path = str(PurePosixPath(arc).relative_to(root)) if prefix else arc
            else:
                path = "fayl o'qilmadi"
        entries.append((a, path))
    zf.writestr(str(root / "Ishlar_royxati.xlsx"), _list_xlsx(teacher, year, entries))
    return len(acts), sum(1 for _, p in entries if p and not p.startswith("fayl"))


def _zip_response(fill, filename):
    tmp = tempfile.SpooledTemporaryFile(max_size=32 * 1024 * 1024)
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        fill(zf)
    tmp.seek(0)
    return FileResponse(tmp, as_attachment=True, filename=filename, content_type="application/zip")


@login_required
def teacher_zip(request, pk):
    teacher = get_object_or_404(User, pk=pk)
    if not _can_see(request.user, teacher):
        raise PermissionDenied
    year = _get_year(request)
    name = f"Yillik_hisobot_{year.start_date.year}-{year.end_date.year}_{short(teacher).replace(' ', '_')}.zip"
    return _zip_response(lambda zf: add_teacher(zf, teacher, year), name)


@role_required(Role.MUDIR)
def kafedra_zip(request):
    year = _get_year(request)
    teachers = sorted(teachers_queryset(), key=lambda u: (u.last_name, u.first_name))

    def fill(zf):
        cats, results = kafedra_progress(year, teachers)
        zf.writestr("Kafedra_reja_bajarilishi.pdf", pdf.kafedra_pdf(year, cats, results).content)
        rows, _ = rating(year)
        wb = Workbook()
        ws = wb.active
        ws.title = "Reyting"
        ws.append(["O'rin", "F.I.Sh.", "Lavozim", "Stavka", "Reja bajarilishi, %", "KPI ball", "Mumkin bo'lgan ball",
                   "KPI, %", "Tasdiqlangan ish turlari"])
        for c in ws[1]:
            c.font = Font(bold=True)
        for r in rows:
            u = r["user"]
            ws.append([r["rank"], u.full_name, u.position_label, float(u.total_rate), r["overall"],
                       float(r["score"]), float(r["max"]), r["kpi_pct"], r["approved"]])
        for col, w in enumerate([7, 36, 22, 8, 12, 10, 12, 8, 12], start=1):
            ws.column_dimensions[get_column_letter(col)].width = w
        buf = BytesIO()
        wb.save(buf)
        zf.writestr("Reyting.xlsx", buf.getvalue())
        for i, t in enumerate(teachers, start=1):
            add_teacher(zf, t, year, prefix=f"{i:02d}_{short(t)}")

    return _zip_response(fill, f"Kafedra_yillik_hisobot_{year.start_date.year}-{year.end_date.year}.zip")

