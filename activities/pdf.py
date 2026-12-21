"""Rasmiy PDF hisobotlar (ReportLab). O'zbek harflari (oʻ, gʻ) uchun DejaVu shrifti ishlatiladi."""
from io import BytesIO
from pathlib import Path

from django.conf import settings
from django.http import HttpResponse
from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)

from accounts.models import Role, User

from .models import Group, Status
from .services import fmt_num

FONT_DIR = Path(__file__).resolve().parent / "fonts"
FONT, FONT_B = "DejaVu", "DejaVu-Bold"
_registered = False


def _fonts():
    global _registered
    if not _registered:
        pdfmetrics.registerFont(TTFont(FONT, str(FONT_DIR / "DejaVuSansCondensed.ttf")))
        pdfmetrics.registerFont(TTFont(FONT_B, str(FONT_DIR / "DejaVuSansCondensed-Bold.ttf")))
        pdfmetrics.registerFontFamily(FONT, normal=FONT, bold=FONT_B, italic=FONT, boldItalic=FONT_B)
        _registered = True


def _styles():
    _fonts()
    base = ParagraphStyle("base", fontName=FONT, fontSize=9.5, leading=12)
    return {
        "base": base,
        "small": ParagraphStyle("small", parent=base, fontSize=8, leading=10),
        "cell": ParagraphStyle("cell", parent=base, fontSize=8.5, leading=10.5),
        "cellb": ParagraphStyle("cellb", parent=base, fontName=FONT_B, fontSize=8.5, leading=10.5),
        "org": ParagraphStyle("org", parent=base, alignment=TA_CENTER, fontSize=10, leading=13),
        "title": ParagraphStyle("title", parent=base, fontName=FONT_B, alignment=TA_CENTER, fontSize=12.5,
                                leading=16, spaceBefore=4, spaceAfter=8),
        "h2": ParagraphStyle("h2", parent=base, fontName=FONT_B, fontSize=10.5, leading=13, spaceBefore=10,
                             spaceAfter=5),
    }


HEAD_BG = colors.HexColor("#E8EEF7")
GROUP_BG = colors.HexColor("#F3F0FF")
GRID = colors.HexColor("#9AA3B2")


def _table(data, widths, header_rows=1, group_rows=(), align_center_from=None):
    t = Table(data, colWidths=widths, repeatRows=header_rows)
    style = [
        ("FONT", (0, 0), (-1, -1), FONT, 8.5),
        ("GRID", (0, 0), (-1, -1), 0.4, GRID),
        ("BACKGROUND", (0, 0), (-1, header_rows - 1), HEAD_BG),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 2.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
    ]
    if align_center_from is not None:
        style.append(("ALIGN", (align_center_from, 0), (-1, -1), "CENTER"))
    for r in group_rows:
        style += [("SPAN", (0, r), (-1, r)), ("BACKGROUND", (0, r), (-1, r), GROUP_BG)]
    t.setStyle(TableStyle(style))
    return t


def _header(st, title):
    out = []
    org = " · ".join(x for x in [settings.ORG_NAME, settings.KAFEDRA_NAME] if x)
    if org:
        out.append(Paragraph(org, st["org"]))
    out.append(Paragraph(title, st["title"]))
    return out


def _footer(canvas, doc):
    canvas.saveState()
    canvas.setFont(FONT, 7.5)
    canvas.setFillColor(colors.HexColor("#6B7280"))
    w = doc.pagesize[0]
    canvas.drawString(doc.leftMargin, 10 * mm, f"{settings.SITE_TITLE} · {timezone.localtime():%d.%m.%Y %H:%M}")
    canvas.drawRightString(w - doc.rightMargin, 10 * mm, f"{doc.page}-bet")
    canvas.restoreState()


def _signatures(st, lines):
    rows = [[Paragraph(label, st["base"]), "_______________________", Paragraph(name, st["base"])]
            for label, name in lines]
    rows.append([Paragraph("Sana:", st["base"]), "«____» ______________ 20___ y.", ""])
    t = Table(rows, colWidths=[45 * mm, 60 * mm, 70 * mm])
    t.setStyle(TableStyle([("FONT", (0, 0), (-1, -1), FONT, 9.5), ("TOPPADDING", (0, 0), (-1, -1), 9),
                           ("VALIGN", (0, 0), (-1, -1), "BOTTOM")]))
    return KeepTogether([Spacer(1, 10 * mm), t])


def _mudir_name():
    m = User.objects.filter(is_active=True, role=Role.MUDIR).order_by("pk").first()
    return m.short_name if m else ""


def _pct(v):
    return f"{v}%" if v is not None else "—"


def _response(buf, filename):
    resp = HttpResponse(buf.getvalue(), content_type="application/pdf")
    resp["Content-Disposition"] = f'inline; filename="{filename}"'
    return resp


# --------------------------------------------------------------------------- o'qituvchi hisoboti

def teacher_pdf(teacher, year, progress, activities):
    st = _styles()
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=14 * mm,
                            bottomMargin=16 * mm, title=f"{teacher.full_name} — {year} hisobot", author=settings.SITE_TITLE)
    story = _header(st, f"Professor-o'qituvchining {year or ''} o'quv yili shaxsiy ish rejasi<br/>bajarilishi to'g'risida "
                        "HISOBOT")

    degree = ", ".join(x for x in [teacher.get_academic_degree_display() if teacher.academic_degree else "",
                                   teacher.get_academic_title_display() if teacher.academic_title else ""] if x)
    info = [
        ["F.I.Sh.:", teacher.full_name, "Umumiy bajarilish:", _pct(progress["overall"])],
        ["Lavozimi:", teacher.get_position_display() or "—", "Stavka:", fmt_num(teacher.rate)],
        ["Ilmiy daraja / unvon:", degree or "—", "O'quv yili:", str(year or "—")],
    ]
    info = [[Paragraph(a, st["cellb"]), Paragraph(b, st["cell"]), Paragraph(c, st["cellb"]), Paragraph(d, st["cell"])]
            for a, b, c, d in info]
    t = Table(info, colWidths=[38 * mm, 72 * mm, 36 * mm, 34 * mm])
    t.setStyle(TableStyle([("FONT", (0, 0), (-1, -1), FONT, 9), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
    story += [t, Paragraph("1. Reja bajarilishi", st["h2"])]

    data = [[Paragraph(h, st["cellb"]) for h in ["№", "Faoliyat turi", "Birlik", "Reja", "Bajarildi", "%"]]]
    group_idx = []
    n = 0
    for g in progress["groups"]:
        group_idx.append(len(data))
        data.append([Paragraph(f"{g.label} — {_pct(g.percent)}", st["cellb"]), "", "", "", "", ""])
        for r in g.rows:
            n += 1
            data.append([str(n), Paragraph(r.category.name, st["cell"]), Paragraph(r.category.unit, st["cell"]),
                         Paragraph(r.plan_display or "—", st["cell"]), fmt_num(r.done) if r.done else "0",
                         _pct(r.percent)])
    story.append(_table(data, [9 * mm, 98 * mm, 18 * mm, 26 * mm, 18 * mm, 11 * mm], group_rows=group_idx,
                        align_center_from=2))

    approved = [a for a in activities if a.status == Status.APPROVED]
    story.append(Paragraph(f"2. Tasdiqlangan ishlar ro'yxati ({len(approved)} ta)", st["h2"]))
    if approved:
        data = [[Paragraph(h, st["cellb"]) for h in ["№", "Sana", "Faoliyat turi", "Nomi / mavzusi", "Joyi", "Miqdor"]]]
        for i, a in enumerate(approved, start=1):
            title = a.title + (" <i>(hammuallif)</i>" if a.user_id != teacher.pk else "")
            data.append([str(i), a.date.strftime("%d.%m.%Y"), Paragraph(a.category.short_name, st["cell"]),
                         Paragraph(title, st["cell"]), Paragraph(a.source or "—", st["cell"]), fmt_num(a.quantity)])
        story.append(_table(data, [9 * mm, 18 * mm, 36 * mm, 66 * mm, 34 * mm, 17 * mm]))
    else:
        story.append(Paragraph("Tasdiqlangan ishlar yo'q.", st["base"]))

    story.append(_signatures(st, [("Professor-o'qituvchi:", teacher.short_name), ("Kafedra mudiri:", _mudir_name())]))
    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    safe = "".join(ch for ch in (teacher.last_name or teacher.username) if ch.isalnum()) or "oqituvchi"
    return _response(buf, f"{safe}_{year or ''}_hisobot.pdf")


# --------------------------------------------------------------------------- kafedra hisoboti

def kafedra_pdf(year, cats, results):
    st = _styles()
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=14 * mm, rightMargin=14 * mm,
                            topMargin=12 * mm, bottomMargin=16 * mm, title=f"Kafedra hisoboti — {year}",
                            author=settings.SITE_TITLE)
    story = _header(st, f"Kafedra professor-o'qituvchilarining {year or ''} o'quv yili<br/>shaxsiy ish rejalari "
                        "bajarilishi to'g'risida HISOBOT")
    labels = [label for _, label in Group.choices]
    head = ["№", "F.I.Sh.", "Lavozim", "Stavka", *labels, "Umumiy", "Bajarilgan ish turlari"]
    data = [[Paragraph(h, st["cellb"]) for h in head]]
    overall_values = []
    for i, r in enumerate(results, start=1):
        u = r["user"]
        by_code = {g.code: g.percent for g in r["groups"]}
        data.append([str(i), Paragraph(u.full_name, st["cell"]), Paragraph(u.get_position_display() or "—", st["cell"]),
                     fmt_num(u.rate), *[_pct(by_code.get(code)) for code, _ in Group.choices],
                     _pct(r["overall"]), str(r["approved"])])
        if r["overall"] is not None:
            overall_values.append(r["overall"])
    avg = round(sum(overall_values) / len(overall_values)) if overall_values else None
    data.append(["", Paragraph("<b>Kafedra bo'yicha o'rtacha</b>", st["cell"]), "", "", "", "", "", _pct(avg), ""])
    t = _table(data, [9 * mm, 62 * mm, 32 * mm, 15 * mm, 30 * mm, 30 * mm, 34 * mm, 20 * mm, 30 * mm],
               align_center_from=3)
    t.setStyle(TableStyle([("BACKGROUND", (0, -1), (-1, -1), HEAD_BG), ("SPAN", (1, -1), (6, -1))]))
    story += [Paragraph("1. Professor-o'qituvchilar kesimida", st["h2"]), t]

    # Faoliyat turlari kesimida jami
    story.append(Paragraph("2. Faoliyat turlari kesimida (kafedra jami)", st["h2"]))
    data = [[Paragraph(h, st["cellb"]) for h in ["№", "Faoliyat turi", "Birlik", "Jami reja", "Jami bajarildi",
                                                  "Bajarilish", "Rejani bajarganlar"]]]
    group_idx = []
    n = 0
    for code, label in Group.choices:
        group_cats = [c for c in cats if c.group == code]
        if not group_cats:
            continue
        group_idx.append(len(data))
        data.append([Paragraph(label, st["cellb"]), "", "", "", "", "", ""])
        for c in group_cats:
            n += 1
            plan_sum = done_sum = 0
            with_plan = fulfilled = 0
            for r in results:
                row = next((x for x in r["rows"] if x.category.id == c.id), None)
                if not row:
                    continue
                done_sum += row.done or 0
                if row.plan:
                    plan_sum += row.plan
                    with_plan += 1
                    fulfilled += 1 if row.done >= row.plan else 0
            pct = f"{min(100, round(done_sum * 100 / plan_sum))}%" if plan_sum else "—"
            data.append([str(n), Paragraph(c.name, st["cell"]), Paragraph(c.unit, st["cell"]),
                         fmt_num(plan_sum) if plan_sum else "—", fmt_num(done_sum) if done_sum else "0", pct,
                         f"{fulfilled} / {with_plan}" if with_plan else "—"])
    story.append(_table(data, [9 * mm, 132 * mm, 20 * mm, 22 * mm, 26 * mm, 22 * mm, 30 * mm],
                        group_rows=group_idx, align_center_from=2))
    if year and year.notes:
        story.append(Spacer(1, 3 * mm))
        for line in year.notes.splitlines():
            story.append(Paragraph(line, st["small"]))
    story.append(_signatures(st, [("Kafedra mudiri:", _mudir_name())]))
    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return _response(buf, f"kafedra_hisobot_{year or ''}.pdf")
