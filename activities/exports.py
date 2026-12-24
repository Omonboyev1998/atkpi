"""Excel hisobotlar (openpyxl)."""
from io import BytesIO

from django.http import HttpResponse
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .models import Group

THIN = Side(style="thin", color="999999")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
HEAD_FILL = PatternFill("solid", fgColor="DCE6F1")
GROUP_FILL = {"oquv": "FFF2CC", "ilmiy": "E2EFDA", "manaviy": "FCE4D6"}
WRAP = Alignment(wrap_text=True, vertical="center", horizontal="center")


def _num(v):
    if v is None:
        return None
    return int(v) if v == int(v) else float(v)


def _response(wb, filename):
    buf = BytesIO()
    wb.save(buf)
    resp = HttpResponse(buf.getvalue(),
                        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    resp["Content-Disposition"] = f'attachment; filename="{filename}"'
    return resp


def kafedra_xlsx(year, cats, results):
    """SHIR shaklidagi jadval: har bir faoliyat turi uchun 'Reja' va 'Bajarildi' ustunlari."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Reja bajarilishi"
    ws.cell(1, 1, f"Kafedra professor-o'qituvchilarining {year or ''} o'quv yili rejasi bajarilishi").font = Font(
        bold=True, size=13)
    ws.cell(2, 1, f"Tuzilgan sana: {timezone.localdate():%d.%m.%Y}").font = Font(italic=True, color="666666")

    h1, h2 = 4, 5
    fixed = ["TR", "F.I.Sh.", "Lavozim", "Umumiy bajarilish, %"]
    for i, t in enumerate(fixed, start=1):
        ws.cell(h1, i, t)
        ws.merge_cells(start_row=h1, start_column=i, end_row=h2, end_column=i)
    col = len(fixed) + 1
    for c in cats:
        ws.cell(h1, col, c.name)
        ws.merge_cells(start_row=h1, start_column=col, end_row=h1, end_column=col + 1)
        ws.cell(h2, col, "Reja")
        ws.cell(h2, col + 1, "Bajarildi")
        fill = PatternFill("solid", fgColor=GROUP_FILL.get(c.group, "FFFFFF"))
        for cc in (col, col + 1):
            ws.cell(h1, cc).fill = fill
            ws.cell(h2, cc).fill = fill
            ws.column_dimensions[get_column_letter(cc)].width = 11
        col += 2
    last_col = col - 1
    for r in (h1, h2):
        for cc in range(1, last_col + 1):
            cell = ws.cell(r, cc)
            cell.alignment = WRAP
            cell.font = Font(bold=True, size=9)
            cell.border = BORDER
            if cc <= len(fixed):
                cell.fill = HEAD_FILL
    ws.row_dimensions[h1].height = 150

    row = h2 + 1
    for n, res in enumerate(results, start=1):
        u = res["user"]
        vals = [n, u.full_name, u.position_label, res["overall"]]
        for i, v in enumerate(vals, start=1):
            ws.cell(row, i, v)
        col = len(fixed) + 1
        by_cat = {r.category.id: r for r in res["rows"]}
        for c in cats:
            r = by_cat.get(c.id)
            ws.cell(row, col, (r.plan_display if r and r.plan_display else None))
            ws.cell(row, col + 1, _num(r.done) if r and r.done else None)
            if r and r.plan and r.done >= r.plan:
                ws.cell(row, col + 1).fill = PatternFill("solid", fgColor="C6EFCE")
            col += 2
        for cc in range(1, last_col + 1):
            cell = ws.cell(row, cc)
            cell.border = BORDER
            cell.alignment = Alignment(vertical="center", horizontal="left" if cc == 2 else "center",
                                       wrap_text=cc in (2, 3))
        row += 1

    ws.column_dimensions["A"].width = 5
    ws.column_dimensions["B"].width = 32
    ws.column_dimensions["C"].width = 16
    ws.column_dimensions["D"].width = 12
    ws.freeze_panes = ws.cell(h2 + 1, len(fixed) + 1)
    if year and year.notes:
        ws.cell(row + 1, 2, "Izohlar:").font = Font(bold=True)
        for i, line in enumerate(year.notes.splitlines(), start=row + 2):
            ws.cell(i, 2, line)
    return _response(wb, f"kafedra_reja_bajarilishi_{year or 'hammasi'}.xlsx")


def teacher_xlsx(teacher, year, progress, activities):
    wb = Workbook()
    ws = wb.active
    ws.title = "Reja"
    ws.cell(1, 1, teacher.full_name).font = Font(bold=True, size=13)
    ws.cell(2, 1, f"{teacher.position_label} · {year or ''} o'quv yili · "
                  f"umumiy bajarilish: {progress['overall'] if progress['overall'] is not None else '—'}%")
    heads = ["Yo'nalish", "Faoliyat turi", "Birlik", "Reja", "Bajarildi", "%", "Kutilmoqda"]
    for i, h in enumerate(heads, start=1):
        c = ws.cell(4, i, h)
        c.font = Font(bold=True)
        c.fill = HEAD_FILL
        c.border = BORDER
        c.alignment = WRAP
    labels = dict(Group.choices)
    row = 5
    for r in progress["rows"]:
        vals = [labels[r.category.group], r.category.name, r.category.unit,
                r.plan_display or None, _num(r.done) if r.done else None, r.percent, r.pending or None]
        for i, v in enumerate(vals, start=1):
            c = ws.cell(row, i, v)
            c.border = BORDER
            c.alignment = Alignment(wrap_text=True, vertical="center")
        row += 1
    for letter, w in zip("ABCDEFG", (22, 60, 10, 14, 11, 7, 11)):
        ws.column_dimensions[letter].width = w

    ws2 = wb.create_sheet("Bajarilgan ishlar")
    heads = ["Sana", "Faoliyat turi", "Nomi / mavzusi", "Joyi", "Miqdor", "Holati", "Havola"]
    for i, h in enumerate(heads, start=1):
        c = ws2.cell(1, i, h)
        c.font = Font(bold=True)
        c.fill = HEAD_FILL
        c.border = BORDER
    for n, a in enumerate(activities, start=2):
        vals = [a.date.strftime("%d.%m.%Y"), a.category.short_name, a.title, a.source, _num(a.quantity),
                a.get_status_display(), a.link]
        for i, v in enumerate(vals, start=1):
            c = ws2.cell(n, i, v)
            c.border = BORDER
            c.alignment = Alignment(wrap_text=True, vertical="top")
    for letter, w in zip("ABCDEFG", (11, 30, 50, 30, 8, 16, 30)):
        ws2.column_dimensions[letter].width = w
    safe = "".join(ch for ch in (teacher.last_name or teacher.username) if ch.isalnum()) or "oqituvchi"
    return _response(wb, f"{safe}_{year or ''}_reja.xlsx")


def staff_xlsx(users):
    """Kafedra tarkibi: har bir ta'lim bosqichi alohida bandda (bakalavr, magistr, 5 yillik mutaxassis, PhD, DSc)."""
    from accounts.models import EducationRecord

    levels = list(EducationRecord.Level.choices)
    wb = Workbook()
    ws = wb.active
    ws.title = "Kafedra tarkibi"
    base = ["№", "F.I.Sh.", "Tug'ilgan sana", "Lavozimi", "Jami stavka", "Ish staji (yil)", "Ilmiy darajasi",
            "Ilmiy unvoni"]
    tail = ["Oxirgi malaka oshirish", "Til sertifikatlari", "Telefon", "Ta'lim (eski yozuv, diplomga o'tkazilmagan)"]
    sub = ["OTM / kengash", "Yili", "Mutaxassislik"]
    ws.cell(1, 1, "Kafedra professor-o'qituvchilari tarkibi").font = Font(bold=True, size=13)
    ws.cell(2, 1, f"Tuzilgan: {timezone.localdate():%d.%m.%Y}").font = Font(italic=True, color="666666")
    r1, r2 = 4, 5
    col = 1
    for h in base:
        ws.cell(r1, col, h)
        ws.merge_cells(start_row=r1, start_column=col, end_row=r2, end_column=col)
        col += 1
    for _, label in levels:
        ws.cell(r1, col, label)
        ws.merge_cells(start_row=r1, start_column=col, end_row=r1, end_column=col + 2)
        for i, h in enumerate(sub):
            ws.cell(r2, col + i, h)
        col += 3
    for h in tail:
        ws.cell(r1, col, h)
        ws.merge_cells(start_row=r1, start_column=col, end_row=r2, end_column=col)
        col += 1
    last_col = col - 1
    for row in ws.iter_rows(min_row=r1, max_row=r2, max_col=last_col):
        for c in row:
            c.font = Font(bold=True)
            c.fill = HEAD_FILL
            c.alignment = WRAP
            c.border = BORDER

    row_i = r2 + 1
    for n, u in enumerate(users, start=1):
        edu = {code: [] for code, _ in levels}
        for e in u.education_records.all():
            edu[e.level].append(e)
        vals = [n, u.full_name, u.birth_date, u.position_label or "", _num(u.total_rate), u.pedagogical_experience,
                u.get_academic_degree_display(), u.get_academic_title_display()]
        for code, _ in levels:
            items = edu[code]
            vals += ["; ".join(e.institution for e in items) or None,
                     "; ".join(str(e.date.year) for e in items) or None,
                     "; ".join(e.specialty for e in items if e.specialty) or None]
        course = max(u.qualification_courses.all(), key=lambda c: c.end_date, default=None)
        vals.append(f"{course.end_date:%Y}, {course.organization}" if course else None)
        vals.append("; ".join(f"{c.get_language_display()} {c.level}" for c in u.language_certificates.all()) or None)
        vals.append(u.phone or None)
        vals.append(u.legacy_education or None)
        for ci, v in enumerate(vals, start=1):
            c = ws.cell(row_i, ci, v)
            c.border = BORDER
            c.alignment = Alignment(wrap_text=True, vertical="top")
        ws.cell(row_i, 3).number_format = "DD.MM.YYYY"
        row_i += 1
    widths = [5, 32, 12, 26, 8, 8, 16, 14] + [30, 7, 26] * len(levels) + [30, 26, 16, 34]
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = ws.cell(r2 + 1, 3)
    return _response(wb, f"kafedra_tarkibi_{timezone.localdate():%Y%m%d}.xlsx")
