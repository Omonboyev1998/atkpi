"""SHIR reja Excel faylini o'qib, faoliyat turlari va lavozim normalarini bazaga yozadi.

Fayl tuzilishi (2026-2027 namunasi):
  * sarlavha qatori: A="TR", B="Lavozim", C..AA = faoliyat turlari
  * keyingi qatorlar: B ustunida lavozim nomi, kataklarda reja ("1", "1*", "5 MHT", "+1", ...)
  * A ustunida "1*", "1**" bilan boshlangan qatorlar — izohlar
"""
import re
from decimal import Decimal, InvalidOperation

from django.db import transaction
from openpyxl import load_workbook

from accounts.models import Position

from .catalog import CATEGORY_DEFS, CHECKLISTS, POINTS
from .models import Category, PlanNorm

NUM_RE = re.compile(r"\d+(?:[.,]\d+)?")


def _norm_text(s):
    s = str(s).replace("‘", "'").replace("’", "'").replace("`", "'").replace("ʻ", "'").replace("ʼ", "'")
    return " ".join(s.split())


def match_position(label):
    t = _norm_text(label).lower()
    for key, prefix in (
        (Position.PROFESSOR, "professor"),
        (Position.DOTSENT, "dotsent"),
        (Position.KATTA, "katta"),
        (Position.ASSISTENT, "assistent"),
        (Position.STAJOR, "stajor"),
    ):
        if t.startswith(prefix):
            return key
    return None


def parse_norm(raw):
    """Katak qiymatidan (son, asl matn) juftligini qaytaradi. Bo'sh bo'lsa (None, "")."""
    if raw is None:
        return None, ""
    if isinstance(raw, (int, float)):
        val = Decimal(str(raw))
        return val, f"{val.normalize():f}"
    text = _norm_text(raw)
    if not text:
        return None, ""
    m = NUM_RE.search(text)
    value = None
    if m:
        try:
            value = Decimal(m.group(0).replace(",", "."))
        except InvalidOperation:
            value = None
    return value, text[:255]


def ensure_categories():
    """Katalogdagi 25 ta faoliyat turini yaratadi (mavjudlarini o'zgartirmaydi)."""
    cats = []
    for order, (code, group, short, unit, hint, name) in enumerate(CATEGORY_DEFS, start=1):
        cat, _ = Category.objects.get_or_create(
            code=code,
            defaults=dict(group=group, short_name=short, unit=unit, hint=hint, name=name, order=order,
                          checklist="\n".join(CHECKLISTS.get(code, [])), points=POINTS.get(code, 1)),
        )
        cats.append(cat)
    return cats


def read_shir(file):
    """Excelni o'qiydi: {'headers': [...], 'rows': {position: [raw,...]}, 'notes': [...]}"""
    wb = load_workbook(file, data_only=True, read_only=True)
    ws = wb.worksheets[0]
    rows = [list(r) for r in ws.iter_rows(values_only=True)]
    header_idx = None
    for i, r in enumerate(rows):
        if len(r) > 1 and r[1] and _norm_text(r[1]).lower() == "lavozim":
            header_idx = i
            break
    if header_idx is None:
        raise ValueError("Excel faylida 'Lavozim' sarlavhali qator topilmadi.")
    header = rows[header_idx]
    headers = [_norm_text(h) for h in header[2:] if h is not None and _norm_text(h)]
    ncols = len(headers)

    result = {"headers": headers, "rows": {}, "notes": []}
    for r in rows[header_idx + 1:]:
        if not r or all(c is None for c in r):
            continue
        # Izoh qatori: A yoki B ustunida "1*", "1**" belgisi, keyingi katakda matn.
        mark_idx = next((i for i in (0, 1) if i < len(r) and r[i] is not None
                         and re.fullmatch(r"\d+\*+", _norm_text(r[i]))), None)
        if mark_idx is not None:
            note = next((_norm_text(c) for c in r[mark_idx + 1:] if c is not None), "")
            result["notes"].append(f"{_norm_text(r[mark_idx])} — {note}")
            continue
        pos = match_position(r[1]) if len(r) > 1 and r[1] else None
        if pos:
            cells = list(r[2:2 + ncols]) + [None] * max(0, ncols - len(r[2:2 + ncols]))
            result["rows"][pos] = cells
    if not result["rows"]:
        raise ValueError("Excel faylida lavozim qatorlari (Professor, Dotsent, ...) topilmadi.")
    return result


@transaction.atomic
def import_shir(file, year, replace=True):
    """Excel rejasini `year` o'quv yiliga yozadi. Statistika lug'atini qaytaradi."""
    data = read_shir(file)
    cats = ensure_categories()
    headers = data["headers"]
    if len(headers) != len(cats):
        raise ValueError(
            f"Excelda {len(headers)} ta faoliyat ustuni bor, tizimda esa {len(cats)} ta. "
            "Ustunlar tartibi SHIR namunasidagidek bo'lishi kerak."
        )
    # Excel sarlavhasi rasmiy to'liq nom sifatida saqlanadi.
    for cat, title in zip(cats, headers):
        if cat.name != title[:500]:
            cat.name = title[:500]
            cat.save(update_fields=["name"])

    if replace:
        PlanNorm.objects.filter(year=year).delete()
    created = 0
    for pos, cells in data["rows"].items():
        for cat, raw in zip(cats, cells):
            value, text = parse_norm(raw)
            if value is None and not text:
                continue
            PlanNorm.objects.update_or_create(
                year=year, category=cat, position=pos, defaults={"value": value, "text": text}
            )
            created += 1
    if data["notes"]:
        year.notes = "\n".join(data["notes"])
        year.save(update_fields=["notes"])
    return {"norms": created, "positions": len(data["rows"]), "categories": len(cats), "notes": len(data["notes"])}
