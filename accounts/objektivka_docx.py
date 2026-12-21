"""Ma'lumotnoma (obyektivka, 3.5-shakl) — namunaga mos .docx fayl yasash.

Matnlar lotinda saqlanadi; kirill varianti avtomatik o'giriladi (o'zbek lotin → kirill qoidalari).
"""
import re
from io import BytesIO

from django.conf import settings
from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Emu, Pt

# --------------------------------------------------------------------------- lotin → kirill

_APOS = "ʻʼ‘’`´ʹ"
_PAIRS = [
    ("o'", "ў"), ("g'", "ғ"), ("sh", "ш"), ("ch", "ч"), ("yo", "ё"), ("yu", "ю"), ("ya", "я"),
]
_SINGLE = {
    "a": "а", "b": "б", "d": "д", "e": "е", "f": "ф", "g": "г", "h": "ҳ", "i": "и", "j": "ж", "k": "к",
    "l": "л", "m": "м", "n": "н", "o": "о", "p": "п", "q": "қ", "r": "р", "s": "с", "t": "т", "u": "у",
    "v": "в", "x": "х", "y": "й", "z": "з", "c": "с", "w": "в", "'": "ъ",
}
_WORD_START = {"ye": "е", "e": "э"}
_SPECIAL = [  # rus tilidan o'zlashgan qo'shimchalar
    (re.compile(r"tsiya", re.I), "ция"), (re.compile(r"tsion", re.I), "цион"),
    (re.compile(r"(?<=[aeiou])ts(?=[aeiou])", re.I), "ц"),
]


def _case(src, dst):
    if src.isupper() and (len(src) == 1 or src[1:].isupper() or len(src) > 1 and src[1] == "'"):
        return dst.upper()
    if src[0].isupper():
        return dst[0].upper() + dst[1:]
    return dst


_KEEP = re.compile(r"\b(PhD|DSc|ORCID|Scopus|IELTS|TOEFL|CEFR|IT)\b")


def to_cyrillic(text):
    """O'zbek lotin yozuvidagi matnni kirillga o'giradi (raqam, belgilar va PhD/DSc kabi atamalar o'zgarmaydi)."""
    if not text:
        return text
    parts = _KEEP.split(text)
    if len(parts) > 1:
        return "".join(p if i % 2 else _to_cyrillic(p) for i, p in enumerate(parts))
    return _to_cyrillic(text)


def _to_cyrillic(text):
    if not text:
        return text
    for ch in _APOS:
        text = text.replace(ch, "'")

    def special(m, repl):
        return _case(m.group(0), repl)

    for rx, repl in _SPECIAL:
        text = rx.sub(lambda m, r=repl: special(m, r), text)

    out, i, n = [], 0, len(text)
    while i < n:
        ch = text[i]
        low2 = text[i:i + 2].lower()
        prev = text[i - 1] if i else " "
        start = not prev.isalpha() and prev != "'"
        if low2 == "ye":
            # so'z boshida yoki unlidan keyin «е», undoshdan keyin «ъе» (obyekt → объект)
            hard = not start and prev.lower() in "bdfgjklmnpqrstvxz"
            out.append(("ъ" if hard else "") + _case(text[i:i + 2], "е")); i += 2; continue
        if low2 in ("yo", "yu", "ya") and text[i + 2:i + 3] == "'":
            # «yo'q», «Yo'ldoshev»: y + o' → й + ў
            out.append(_case(ch, "й")); i += 1; continue
        if start and ch.lower() == "e":
            out.append(_case(ch, "э")); i += 1; continue
        for lat, cyr in _PAIRS:
            if low2 == lat:
                out.append(_case(text[i:i + 2], cyr)); i += 2; break
        else:
            lc = ch.lower()
            if lc in _SINGLE:
                # «s'h» kabi ajratuvchi tutuq belgisi
                if ch == "'":
                    nxt = text[i + 1:i + 2]
                    out.append("Ъ" if prev.isupper() and nxt.isupper() else "ъ")
                else:
                    out.append(_case(ch, _SINGLE[lc]))
            else:
                out.append(ch)
            i += 1
    return "".join(out)


def _passthrough(text):
    if not text:
        return text
    for ch in _APOS:
        text = text.replace(ch, "ʻ" if ch in "ʻ‘`" else "ʼ")
    # o' va g' uchun to'g'ri belgi
    return re.sub(r"(?<=[oOgG])'", "ʻ", text).replace("'", "ʼ")


# --------------------------------------------------------------------------- ma'lumotlarni yig'ish

MONTHS = ["yanvar", "fevral", "mart", "aprel", "may", "iyun", "iyul", "avgust", "sentyabr", "oktyabr",
          "noyabr", "dekabr"]


def _since(d):
    return f"{d.year} yil {d.day:02d} {MONTHS[d.month - 1]}dan:"


def _genitive(name):
    return f"{name}ning"


def collect(user):
    """Ma'lumotnoma uchun matnlar (lotinda) va yetishmayotgan maydonlar ro'yxati."""
    from .models import EducationRecord, Objektivka

    obj = Objektivka.objects.filter(user=user).first() or Objektivka(user=user)
    missing = []

    full_name = " ".join(x for x in [user.last_name, user.first_name, user.middle_name] if x).strip()
    if not (user.last_name and user.first_name and user.middle_name):
        missing.append("Familiya, ism va otasining ismi (Profil)")

    post = obj.current_post.strip()
    if not post:
        parts = [settings.ORG_NAME, settings.KAFEDRA_NAME if settings.KAFEDRA_NAME != "Kafedra" else ""]
        pos = (user.get_position_display() or "").lower()
        post = " ".join(p for p in parts if p).strip()
        post = f"{post} {pos}".strip() if pos else post
        if not obj.current_post.strip() and not pos:
            missing.append("Hozirgi lavozim")
    since = obj.post_since or user.hire_date
    if not since:
        missing.append("Shu lavozimda qachondan")

    edu = list(EducationRecord.objects.filter(user=user).order_by("date"))
    level_name = {"bakalavr": "bakalavriat", "mutaxassis": "oliy ma'lumot", "magistr": "magistratura"}
    graduated = [f"{e.date.year} yil {e.institution} ({level_name[e.level]})" for e in edu if e.level in level_name]
    if not graduated and user.education_institution:
        graduated = [f"{user.graduation_year or ''} yil {user.education_institution}".strip()]
    if not graduated:
        missing.append("Tamomlagan OTM (Hujjatlarim → Ma'lumoti)")
    basic = [e for e in edu if e.level in ("bakalavr", "mutaxassis")]
    specialty = (basic[-1].specialty if basic and basic[-1].specialty else "") or user.specialty
    if not specialty:
        missing.append("Ma'lumoti bo'yicha mutaxassisligi")

    branch = obj.science_branch.strip()
    deg_label = {"phd": "falsafa doktori (PhD)", "dsc": "fan doktori (DSc)"}
    degrees = [f"{branch + ' bo‘yicha ' if branch else ''}{deg_label[e.level]} ({e.date.year})"
               for e in edu if e.level in deg_label]
    if not degrees and user.academic_degree:
        degrees = [user.get_academic_degree_display()]
    titles = [f"{t.get_title_display().lower()} ({t.date.year})" for t in user.title_records.all()]
    if not titles and user.academic_title:
        titles = [user.get_academic_title_display().lower()]

    languages = obj.languages.strip()
    if not languages:
        langs = []
        for c in user.language_certificates.all():
            name = c.get_language_display().lower()
            if name not in langs:
                langs.append(name)
        languages = ", ".join(langs)

    for label, value in [("Tug'ilgan sana (Profil)", user.birth_date), ("Tug'ilgan joyi", obj.birth_place),
                         ("Millati", obj.nationality)]:
        if not value:
            missing.append(label)

    work = list(user.work_history.all())
    if not work:
        missing.append("Mehnat faoliyati")
    relatives = sorted(user.relatives.all(), key=lambda r: r.sort_key)
    if not relatives:
        missing.append("Yaqin qarindoshlar")

    rel_rows = []
    for r in relatives:
        name = r.full_name
        if r.maiden_name:
            parts = name.split(" ", 1)
            name = f"{parts[0]} ({r.maiden_name}) {parts[1]}" if len(parts) == 2 else f"{name} ({r.maiden_name})"
        if r.death_year:
            job = f"{r.death_year} yilda vafot etgan ({r.workplace})" if r.workplace else f"{r.death_year} yilda vafot etgan"
            home = job
        else:
            job, home = r.workplace, r.residence
        rel_rows.append([r.get_kinship_display(), name, f"{r.birth_year} yil,\n{r.birth_place}", job, home])

    return {
        "full_name": full_name or user.username,
        "since": _since(since) if since else "",
        "post": post,
        "birth_year": user.birth_date.strftime("%d.%m.%Y") if user.birth_date else "",
        "birth_place": obj.birth_place,
        "nationality": obj.nationality,
        "party": obj.party or "yo'q",
        "education_level": obj.get_education_level_display(),
        "graduated": graduated,
        "specialty": specialty,
        "degrees": degrees or ["yo'q"],
        "titles": titles or ["yo'q"],
        "languages": languages or "yo'q",
        "awards": obj.state_awards or "yo'q",
        "deputy": obj.deputy or "yo'q",
        "work": [(w.period, w.text) for w in work],
        "relatives": rel_rows,
        "photo": user.photo if user.photo else None,
    }, missing


# --------------------------------------------------------------------------- docx

FONT = "Times New Roman"


def _set_font(run, size=11, bold=False, italic=False):
    run.font.name = FONT
    run.font.size = Pt(size)
    run.bold = bold
    run.italic = italic
    rpr = run._element.get_or_add_rPr()
    fonts = rpr.find(qn("w:rFonts"))
    if fonts is None:
        fonts = OxmlElement("w:rFonts")
        rpr.append(fonts)
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        fonts.set(qn(attr), FONT)


def _para(container, text="", size=11, bold=False, align=None, space_after=0, italic=False, keep=False):
    p = container.add_paragraph()
    pf = p.paragraph_format
    pf.space_before = Pt(0)
    pf.space_after = Pt(space_after)
    pf.line_spacing = 1.0
    if keep:
        pf.keep_with_next = True
    if align:
        p.alignment = align
    lines = str(text).split("\n")
    for i, line in enumerate(lines):
        r = p.add_run(line)
        _set_font(r, size, bold, italic)
        if i < len(lines) - 1:
            r.add_break(WD_BREAK.LINE)
    return p


def _cell_text(cell, text, size=11, bold=False, align=None):
    cell.paragraphs[0]._element.getparent().remove(cell.paragraphs[0]._element)
    return _para(cell, text, size, bold, align)


def _no_borders(table):
    tbl_pr = table._element.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "nil")
        borders.append(el)
    tbl_pr.append(borders)


def _all_borders(table):
    tbl_pr = table._element.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), "4")
        el.set(qn("w:color"), "000000")
        borders.append(el)
    tbl_pr.append(borders)


def _cell_border(cell):
    tc_pr = cell._element.get_or_add_tcPr()
    borders = OxmlElement("w:tcBorders")
    for edge in ("top", "left", "bottom", "right"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), "6")
        el.set(qn("w:color"), "000000")
        borders.append(el)
    tc_pr.append(borders)


def _widths(table, widths):
    table.autofit = False
    tbl_pr = table._element.tblPr
    layout = tbl_pr.find(qn("w:tblLayout"))
    if layout is None:
        layout = OxmlElement("w:tblLayout")
        tbl_pr.append(layout)
    layout.set(qn("w:type"), "fixed")
    tbl_w = tbl_pr.find(qn("w:tblW"))
    if tbl_w is None:
        tbl_w = OxmlElement("w:tblW")
        tbl_pr.append(tbl_w)
    tbl_w.set(qn("w:w"), str(int(sum(Emu(w).twips for w in widths))))
    tbl_w.set(qn("w:type"), "dxa")
    grid = table._element.find(qn("w:tblGrid"))
    for col, w in zip(grid.findall(qn("w:gridCol")), widths):
        col.set(qn("w:w"), str(int(Emu(w).twips)))
    for row in table.rows:
        for cell, w in zip(row.cells, widths):
            cell.width = w


def _cell_margins(table, left=Cm(0.05), right=Cm(0.1)):
    tbl_pr = table._element.tblPr
    mar = OxmlElement("w:tblCellMar")
    for edge, val in (("top", Cm(0)), ("left", left), ("bottom", Cm(0)), ("right", right)):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:w"), str(int(Emu(val).twips)))
        el.set(qn("w:type"), "dxa")
        mar.append(el)
    tbl_pr.append(mar)


_TBLPR_ORDER = ["tblStyle", "tblpPr", "tblOverlap", "bidiVisual", "tblStyleRowBandSize", "tblStyleColBandSize",
                "tblW", "jc", "tblCellSpacing", "tblInd", "tblBorders", "shd", "tblLayout", "tblCellMar", "tblLook",
                "tblCaption", "tblDescription"]


def _normalize(doc):
    """Word sxemasi talab qilgan tartibda tblPr elementlarini qayta joylaydi (aks holda Word xato beradi)."""
    for tbl_pr in doc.element.body.iter(qn("w:tblPr")):
        children = list(tbl_pr)
        seen = {}
        for el in children:
            tag = el.tag.split("}")[1]
            seen[tag] = el  # takrorlanganda oxirgisi qoladi
            tbl_pr.remove(el)
        for tag in _TBLPR_ORDER:
            if tag in seen:
                tbl_pr.append(seen[tag])


def _photo_bytes(photo):
    """Rasmni 3:4 nisbatda kesib JPEG qaytaradi; o'qib bo'lmasa — None."""
    try:
        from PIL import Image, ImageOps

        photo.open("rb")
        try:
            img = Image.open(photo)
            img = ImageOps.exif_transpose(img).convert("RGB")
        finally:
            photo.close()
        w, h = img.size
        if w / h > 0.75:
            nw = int(h * 0.75)
            img = img.crop(((w - nw) // 2, 0, (w - nw) // 2 + nw, h))
        else:
            nh = int(w / 0.75)
            img = img.crop((0, 0, w, min(h, nh)))
        img.thumbnail((450, 600))
        buf = BytesIO()
        img.save(buf, "JPEG", quality=90)
        buf.seek(0)
        return buf
    except Exception:  # noqa: BLE001 — rasm bo'lmasa ramka chiqadi
        return None


def build_docx(data, cyrillic=True):
    t = to_cyrillic if cyrillic else _passthrough
    doc = Document()
    sec = doc.sections[0]
    # Namunadagi sahifa o'lchami va chegaralari (A5, 14,8 × 21 sm)
    sec.orientation = WD_ORIENT.PORTRAIT
    sec.page_width, sec.page_height = Emu(5328920), Emu(7560945)
    sec.left_margin, sec.right_margin = Emu(810260), Emu(467995)
    sec.top_margin, sec.bottom_margin = Emu(720090), Emu(540000)
    width = sec.page_width - sec.left_margin - sec.right_margin
    half = int(width / 2)

    style = doc.styles["Normal"]
    style.font.name = FONT
    style.font.size = Pt(11)
    style.paragraph_format.space_after = Pt(0)
    style.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)

    _para(doc, t("3.5-shakl"), 10, True, WD_ALIGN_PARAGRAPH.RIGHT)
    _para(doc, t("MAʼLUMOTNOMA"), 14, True, WD_ALIGN_PARAGRAPH.CENTER, space_after=6)

    # Sarlavha: F.I.Sh., lavozim va 3×4 rasm
    head = doc.add_table(rows=1, cols=2)
    _no_borders(head)
    _cell_margins(head)
    photo_w = Cm(3.2)
    _widths(head, [width - photo_w, photo_w])
    left, right = head.rows[0].cells
    _cell_text(left, t(data["full_name"]), 14, True, WD_ALIGN_PARAGRAPH.CENTER)
    _para(left, "")
    if data["since"]:
        _para(left, t(data["since"]))
    _para(left, t(data["post"]), 11, True)
    right.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.TOP
    img = _photo_bytes(data["photo"]) if data["photo"] else None
    if img:
        p = right.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        p.add_run().add_picture(img, width=Cm(3), height=Cm(4))
    else:
        inner = right.add_table(rows=1, cols=1)
        _cell_border(inner.rows[0].cells[0])
        inner.rows[0].height = Cm(4)
        inner.alignment = WD_TABLE_ALIGNMENT.RIGHT
        _widths(inner, [Cm(3)])
        c = inner.rows[0].cells[0]
        c.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        _cell_text(c, t("3×4 sm\nrasm"), 9, False, WD_ALIGN_PARAGRAPH.CENTER)
        right.paragraphs[0]._element.getparent().remove(right.paragraphs[0]._element)
    _para(doc, "", 6)

    # Juft maydonlar
    pairs = [
        (("Tugʻilgan yili:", data["birth_year"]), ("Tugʻilgan joyi:", data["birth_place"])),
        (("Millati:", data["nationality"]), ("Partiyaviyligi:", data["party"])),
        (("Maʼlumoti:", data["education_level"]), ("Tamomlagan:", ";\n".join(data["graduated"]))),
        (("Maʼlumoti boʻyicha mutaxassisligi:", None), ("", data["specialty"])),
        (("Ilmiy darajasi:", "\n".join(data["degrees"])), ("Ilmiy unvoni:", "\n".join(data["titles"]))),
    ]
    grid = doc.add_table(rows=0, cols=2)
    _no_borders(grid)
    _cell_margins(grid)
    for (l_label, l_val), (r_label, r_val) in pairs:
        cells = grid.add_row().cells
        for cell, label, val in ((cells[0], l_label, l_val), (cells[1], r_label, r_val)):
            first = True
            if label:
                _cell_text(cell, t(label), 11, True)
                first = False
            if val is not None:
                if first:
                    _cell_text(cell, t(val) if val else "", 11)
                else:
                    _para(cell, t(val) if val else "")
            elif first:
                _cell_text(cell, "")
        for c in cells:
            c.paragraphs[-1].paragraph_format.space_after = Pt(7)
    _widths(grid, [half, width - half])

    for label, val in [("Qaysi chet tillarini biladi:", data["languages"]),
                       ("Davlat mukofotlari bilan taqdirlanganmi (qanaqa):", data["awards"]),
                       ("Xalq deputatlari respublika, viloyat, shahar va tuman Kengashi deputatimi yoki boshqa "
                        "saylanadigan organlarning aʼzosimi (toʻliq koʻrsatilishi lozim):", data["deputy"])]:
        _para(doc, t(label), 11, True, WD_ALIGN_PARAGRAPH.JUSTIFY, keep=True)
        _para(doc, t(val), space_after=4)

    _para(doc, t("MEHNAT FAOLIYATI"), 14, True, WD_ALIGN_PARAGRAPH.CENTER, space_after=6, keep=True)
    if data["work"]:
        wt = doc.add_table(rows=0, cols=2)
        _no_borders(wt)
        _cell_margins(wt)
        for period, text in data["work"]:
            c = wt.add_row().cells
            _cell_text(c[0], t(period) + " -")
            _cell_text(c[1], t(text), align=WD_ALIGN_PARAGRAPH.JUSTIFY)
        _widths(wt, [Cm(3.0), width - Cm(3.0)])

    # Orqa tomoni — yaqin qarindoshlar
    doc.add_page_break()
    _para(doc, t(f"{_genitive(data['full_name'])} yaqin qarindoshlari haqida"), 12, True, WD_ALIGN_PARAGRAPH.CENTER)
    _para(doc, t("MAʼLUMOT"), 12, True, WD_ALIGN_PARAGRAPH.CENTER, space_after=6)
    heads = ["Qarin-doshligi", "Familiyasi, ismi va otasining ismi", "Tugʻilgan yili va joyi",
             "Ish joyi va lavozimi", "Turar joyi"]
    rt = doc.add_table(rows=1, cols=5)
    _all_borders(rt)
    _cell_margins(rt, Cm(0.08), Cm(0.08))
    rt.alignment = WD_TABLE_ALIGNMENT.CENTER
    for cell, h in zip(rt.rows[0].cells, heads):
        cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        _cell_text(cell, t(h), 10, True, WD_ALIGN_PARAGRAPH.CENTER)
    for row in data["relatives"]:
        cells = rt.add_row().cells
        for i, (cell, val) in enumerate(zip(cells, row)):
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            _cell_text(cell, t(val), 10, i == 0, WD_ALIGN_PARAGRAPH.CENTER)
    # vafot etganlarda «ish joyi» va «turar joyi» birlashtiriladi (namunadagidek)
    for r_i, row in enumerate(data["relatives"], start=1):
        if row[3] == row[4] and "vafot" in row[3]:
            a, b = rt.rows[r_i].cells[3], rt.rows[r_i].cells[4]
            merged = a.merge(b)
            for p in merged.paragraphs[1:]:
                p._element.getparent().remove(p._element)
    _widths(rt, [Cm(1.95), Cm(2.35), Cm(2.0), Cm(2.45), width - Cm(8.75)])
    # sarlavha har sahifada takrorlanadi
    tr_pr = rt.rows[0]._tr.get_or_add_trPr()
    hdr = OxmlElement("w:tblHeader")
    hdr.set(qn("w:val"), "true")
    tr_pr.append(hdr)

    _normalize(doc)
    zoom = doc.settings.element.find(qn("w:zoom"))
    if zoom is not None and zoom.get(qn("w:percent")) is None:
        zoom.set(qn("w:percent"), "100")
    buf = BytesIO()
    doc.save(buf)
    buf.seek(0)
    return buf


def filename(data, cyrillic=True):
    name = to_cyrillic(data["full_name"]) if cyrillic else data["full_name"].replace("'", "").replace("ʻ", "")
    name = re.sub(r"[^\w .-]", "", name).strip() or "malumotnoma"
    return f"{name}.docx"
