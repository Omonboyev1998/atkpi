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
        vals = [n, u.full_name, u.get_position_display(), res["overall"]]
        for i, v in enumerate(vals, start=1):
            ws.cell(row, i, v)
        col = len(fixed) + 1
        by_cat = {r.category.id: r for r in res["rows"]}
        for c in cats:
            r = by_cat.get(c.id)
            ws.cell(row, col, (r.norm.display if r and r.norm else None))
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
    ws.cell(2, 1, f"{teacher.get_position_display()} · {year or ''} o'quv yili · "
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
                r.norm.display if r.norm else None, _num(r.done) if r.done else None, r.percent, r.pending or None]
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
