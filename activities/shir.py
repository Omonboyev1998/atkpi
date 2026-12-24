"""O'qituvchining shaxsiy ish rejasi (SHIR) — institut namunasi asosida Word fayl.

Shablon (docx_templates/shir.docx) institut shaklining o'zi: sarlavha, kelishuv imzolari, o'quv yuklamasi
jadvali va reyting jadvali saqlanadi. Faoliyat jadvallari lavozim normasi (stavka va individual reja hisobga
olingan) bo'yicha to'ldiriladi; «Amalda» ustunlari — tasdiqlangan ishlardan.
"""
import copy
import re
from collections import defaultdict
from decimal import Decimal
from io import BytesIO
from pathlib import Path

import docx
from django.conf import settings
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

from .models import Status
from .services import activities_for, fmt_num, user_progress

TEMPLATE = Path(__file__).resolve().parent / "docx_templates" / "shir.docx"
USTOZ = ("IL08", "IL09")      # namunada alohida «Ustoz-shogird ishlari» bo'limi
SHOW_UNIT = {"MHT"}           # namunadagidek «2 MHT»
DEFAULT_ORG = "ANDIJON  DAVLAT TEXNIKA  INSTITUTI"
DEFAULT_KAFEDRA = "AXBOROT TEXNOLOGIYALARI"
ZERO = Decimal(0)


# --------------------------------------------------------------------------- ma'lumotlar

def typo(text):
    """Oddiy apostrofni o'zbek imlosidagi belgilarga almashtiradi: o' → oʻ, g' → gʻ, qolgani → ʼ."""
    text = re.sub(r"([oOgG])['‘’`]", "\\1ʻ", str(text))
    return re.sub(r"['’`]", "ʼ", text)


def _f(v):
    """Hujjat uchun son: 26.5 → «26,5»."""
    return (fmt_num(v) or "").replace(".", ",")


def _num(v):
    return _f(v) or "0"


def _plan_text(value, unit):
    if not value:
        return "-"
    return f"{_f(value)} {unit}" if unit in SHOW_UNIT else _f(value)


def _dates(items):
    if not items:
        return ""
    ds = sorted(a.date for a in items)
    text = ", ".join(d.strftime("%d.%m") for d in ds[:3])
    return text + (f" (+{len(ds) - 3})" if len(ds) > 3 else "")


def collect(user, year, post=0):
    """Har bir faoliyat turi bo'yicha reja (yillarga bo'lingan) va bajarilish.

    post — shtat tartib raqami: 0 asosiy, 1 ichki o'rindoshlik (alohida reja, alohida hujjat)."""
    from .services import post_plans

    y1, y2 = year.start_date.year, year.end_date.year
    posts = post_plans(user, year)
    if posts:
        p = posts[min(post, len(posts) - 1)]
        source = [(r["category"], r["plan"], r["acts"], r["done"]) for r in p["rows"]]
        overall = p["overall"]
    else:  # lavozim kiritilmagan — eski yo'l (reja bo'sh)
        progress = user_progress(user, year)
        done = defaultdict(list)
        for a in (activities_for(user, year).filter(status=Status.APPROVED)
                  .select_related("category").order_by("date")):
            done[a.category_id].append(a)
        source = [(r.category, r.plan, done.get(r.category.id, []), r.done) for r in progress["rows"]]
        overall = progress["overall"]
    rows = []
    for cat, plan, acts, total_done in source:
        plan = plan or ZERO
        first = plan // 2                      # kuzgi (1-yil) — yarmi, qolgani bahorgi (2-yil)
        second = plan - first
        by_year = {y1: [a for a in acts if a.date.year == y1], y2: [a for a in acts if a.date.year != y1]}
        qty = {y: sum((a.quantity for a in items), ZERO) for y, items in by_year.items()}
        total_done = total_done or ZERO
        in_plan = min(total_done, plan) if plan else ZERO
        extra = total_done - in_plan
        rows.append({
            "cat": cat, "plan": plan, "plan_y": {y1: first, y2: second}, "acts": by_year, "qty": qty,
            "done": total_done, "in_plan": in_plan, "extra": extra, "points": cat.points,
        })
    return {"y1": y1, "y2": y2, "rows": rows, "overall": overall}


def section(rows, name):
    if name == "oquv":
        return [r for r in rows if r["cat"].group == "oquv"]
    if name == "ilmiy":
        return [r for r in rows if r["cat"].group == "ilmiy" and r["cat"].code not in USTOZ]
    if name == "ustoz":
        return [r for r in rows if r["cat"].code in USTOZ]
    return [r for r in rows if r["cat"].group == "manaviy"]


def points_table(data):
    """Namunadagi «To'plagan reyting ballari» jadvali uchun qiymatlar."""
    cols = ["oquv", "ilmiy", "ustoz"]
    out = {k: {c: ZERO for c in cols} for k in ("reja", "amalda", "qoshimcha")}
    for c in cols:
        for r in section(data["rows"], c):
            p = r["points"]
            out["reja"][c] += r["plan"] * p
            out["amalda"][c] += r["in_plan"] * p
            out["qoshimcha"][c] += r["extra"] * p
    for k in out:
        out[k]["jami"] = sum(out[k][c] for c in cols)
    out["jami"] = {c: out["amalda"][c] + out["qoshimcha"][c] for c in cols + ["jami"]}
    return out


# --------------------------------------------------------------------------- docx yordamchilari

def _set_tc(tc, text):
    """Katakdagi matnni almashtiradi: birinchi abzats va birinchi run formati saqlanadi."""
    ps = tc.findall(qn("w:p"))
    p = ps[0]
    for extra in ps[1:]:
        tc.remove(extra)
    runs = p.findall(qn("w:r"))
    rpr = runs[0].find(qn("w:rPr")) if runs else None
    if rpr is None:
        ppr = p.find(qn("w:pPr"))
        mark = ppr.find(qn("w:rPr")) if ppr is not None else None
        rpr = mark
    for child in list(p):
        if child.tag != qn("w:pPr"):
            p.remove(child)
    lines = str(text).split("\n")
    for i, line in enumerate(lines):
        r = OxmlElement("w:r")
        if rpr is not None:
            r.append(copy.deepcopy(rpr))
        t = OxmlElement("w:t")
        t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
        t.text = line
        r.append(t)
        if i < len(lines) - 1:
            r.append(OxmlElement("w:br"))
        p.append(r)


def _fill_rows(table, header, proto_size, items, fill):
    tbl = table._tbl
    protos = tbl.tr_lst[header:header + proto_size]
    anchor = protos[-1]
    for item in items:
        new = [copy.deepcopy(tr) for tr in protos]
        fill(new, item)
        for tr in new:
            anchor.addnext(tr)
            anchor = tr
    for tr in protos:
        tbl.remove(tr)


def _replace_tokens(doc, values):
    for t in doc.element.body.iter(qn("w:t")):
        if t.text and "{" in t.text:
            for k, v in values.items():
                t.text = t.text.replace("{" + k + "}", v)


# --------------------------------------------------------------------------- yasash

def build(user, year, with_actual=True, post=0):
    data = collect(user, year, post)
    y1, y2 = data["y1"], data["y2"]
    doc = docx.Document(str(TEMPLATE))

    kafedra = re.sub(r"\s*kafedrasi\s*$", "", settings.KAFEDRA_NAME or "", flags=re.I).strip()
    if not kafedra or kafedra.lower() == "kafedra":
        kafedra = DEFAULT_KAFEDRA
    fio = " ".join(x for x in [user.last_name, user.first_name, user.middle_name] if x) or user.username
    # Har bir shtat — alohida hujjat: «dotsent (1 meʼyor)» yoki
    # «katta oʻqituvchi — ichki oʻrindoshlik (0,5 meʼyor)»
    from accounts.models import Position
    names = dict(Position.choices)
    parts = user.position_parts()
    if parts:
        pos, rate, _ = parts[min(post, len(parts) - 1)]
        lavozim = typo(names.get(pos, pos)).lower() + (" — ichki oʻrindoshlik" if post > 0 else "")
        stavka = _f(rate) or "1"
    else:
        lavozim, stavka = "lavozim koʻrsatilmagan", _f(user.rate) or "1"
    _replace_tokens(doc, {
        "TASHKILOT": (settings.ORG_NAME or DEFAULT_ORG).upper(),
        "KAFEDRA": kafedra.upper(),
        "YIL": f"{y1}-{y2}",
        "Y1": str(y1),
        "FISH": typo(fio).upper(),
        "LAVOZIM": lavozim,
        "STAVKA": stavka,
    })

    tables = doc.tables
    yrs = f"{y1}-{y2}"

    def act(r, y):
        return (_dates(r["acts"][y]), _num(r["qty"][y]) if r["acts"][y] else "") if with_actual else ("", "")

    # I. O'quv-uslubiy ishlar — bitta qator
    def fill_single(trs, item):
        i, r = item
        tcs = trs[0].tc_lst
        all_acts = r["acts"][y1] + r["acts"][y2]
        vals = [str(i), typo(r["cat"].name), yrs, _plan_text(r["plan"], r["cat"].unit),
                _dates(all_acts) if with_actual else "", _num(r["done"]) if with_actual and all_acts else ""]
        for tc, v in zip(tcs, vals):
            _set_tc(tc, v)

    # II va IV — juft qator (1-yil, 2-yil)
    def fill_pair(trs, item):
        i, r = item
        a, b = trs[0].tc_lst, trs[1].tc_lst
        unit = r["cat"].unit
        d1, q1 = act(r, y1)
        d2, q2 = act(r, y2)
        for tc, v in zip(a, [str(i), typo(r["cat"].name), str(y1), _plan_text(r["plan_y"][y1], unit), d1, q1]):
            _set_tc(tc, v)
        for tc, v in zip(b[2:], [str(y2), _plan_text(r["plan_y"][y2], unit), d2, q2]):
            _set_tc(tc, v)

    # III. Ustoz-shogird
    def fill_ustoz(trs, item):
        i, r = item
        tcs = trs[0].tc_lst
        all_acts = r["acts"][y1] + r["acts"][y2]
        place = (settings.ORG_NAME or DEFAULT_ORG.title().replace("  ", " ")) if r["cat"].code == "IL09" else ""
        vals = [str(i), typo(r["cat"].name), yrs, _dates(all_acts) if with_actual else "", place,
                _f(r["plan"]) or "-",
                (_num(r["in_plan"]) if all_acts else "") if with_actual else "",
                (_f(r["extra"]) if r["extra"] else "") if with_actual else "",
                (_num(r["done"] * r["points"]) if all_acts else "") if with_actual else ""]
        for tc, v in zip(tcs, vals):
            _set_tc(tc, v)

    _fill_rows(tables[1], 3, 1, list(enumerate(section(data["rows"], "oquv"), 1)), fill_single)
    _fill_rows(tables[3], 3, 2, list(enumerate(section(data["rows"], "ilmiy"), 1)), fill_pair)
    _fill_rows(tables[4], 2, 1, list(enumerate(section(data["rows"], "ustoz"), 1)), fill_ustoz)
    _fill_rows(tables[5], 3, 2, list(enumerate(section(data["rows"], "manaviy"), 1)), fill_pair)

    # Reyting ballari jadvali
    pts = points_table(data)
    order = ["oquv", "ilmiy", "ustoz", "jami"]
    rt = tables[6]._tbl.tr_lst
    keys = {1: "reja", 2: "amalda", 3: "qoshimcha", 5: "jami"}
    for ri, key in keys.items():
        if key != "reja" and not with_actual:
            continue
        tcs = rt[ri].tc_lst
        for tc, col in zip(tcs[2:], order):     # 0 — sarlavha, 1 — o'quv yuklama (qo'lda)
            _set_tc(tc, _num(pts[key][col]))

    doc.core_properties.author = fio
    doc.core_properties.title = f"Shaxsiy ish reja {y1}-{y2} — {fio}"
    buf = BytesIO()
    doc.save(buf)
    buf.seek(0)
    return buf


def filename(user, year, with_actual=True, post=0):
    initial = (user.first_name[:1] + ".") if user.first_name else ""
    name = re.sub(r"[^\w.-]", "", f"{initial}{user.last_name or user.username}")
    kind = "hisobot" if with_actual else "reja"
    suffix = "_orindoshlik" if post > 0 else ""
    return f"Shaxsiy_ish_{kind}_{year.start_date.year}-{year.end_date.year}_{name}{suffix}.docx"


def posts_of(user):
    """[(tartib raqami, sarlavha)] — yuklab olish menyusi uchun."""
    from accounts.models import Position
    names = dict(Position.choices)
    out = []
    for i, (p, r, _) in enumerate(user.position_parts()):
        out.append((i, f"{'Asosiy' if i == 0 else 'Oʻrindoshlik'}: {names.get(p, p)} ({_f(r)})"))
    return out or [(0, "Asosiy")]
