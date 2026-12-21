"""Professor-o'qituvchilarni Excel fayldan ommaviy qo'shish.

Shablon ustunlari (1-qator — sarlavha):
  Familiya*, Ism*, Otasining ismi, Lavozim*, Rol, Stavka, Ilmiy daraja, Ilmiy unvon, Telefon, Email, Login, Parol
Login bo'sh bo'lsa familiya va ismdan yasaladi; parol bo'sh bo'lsa tasodifiy yaratiladi.
"""
import re
import secrets
from decimal import Decimal, InvalidOperation
from io import BytesIO

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import transaction
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from .models import AcademicTitle, Degree, Position, Role, User

COLUMNS = [
    ("last_name", "Familiya", True), ("first_name", "Ism", True), ("middle_name", "Otasining ismi", False),
    ("position", "Lavozim", True), ("role", "Rol", False), ("rate", "Stavka", False),
    ("academic_degree", "Ilmiy daraja", False), ("academic_title", "Ilmiy unvon", False),
    ("phone", "Telefon", False), ("email", "Email", False), ("username", "Login", False), ("password", "Parol", False),
]
MAX_ROWS = 300

_CYR = dict(zip("абвгдеёжзийклмнопрстуфхцчшщъыьэюяўқғҳ",
                ["a", "b", "v", "g", "d", "e", "yo", "j", "z", "i", "y", "k", "l", "m", "n", "o", "p", "r", "s", "t",
                 "u", "f", "x", "ts", "ch", "sh", "sh", "", "i", "", "e", "yu", "ya", "o", "q", "g", "h"]))


def _clean(s):
    """Qiymatni o'zgartirmasdan tozalaydi (faqat ortiqcha bo'shliqlar). Ism imlosi saqlanadi."""
    if isinstance(s, float) and s.is_integer():
        s = int(s)
    return " ".join(str(s or "").split())


def _key(s):
    """Solishtirish uchun: kichik harf, apostroflarsiz."""
    s = _clean(s).lower()
    for ch in "‘’`ʻʼ'*":
        s = s.replace(ch, "")
    return s.strip()


def slug_login(last, first):
    text = f"{last}.{first[:1]}".lower()
    text = "".join(_CYR.get(ch, ch) for ch in text)
    text = re.sub(r"[^a-z0-9.]", "", text)
    return text.strip(".") or "oqituvchi"


def unique_login(base, taken):
    login, n = base, 1
    while login in taken or User.objects.filter(username__iexact=login).exists():
        n += 1
        login = f"{base}{n}"
    taken.add(login)
    return login


def generate_password():
    alphabet = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKMNPQRSTUVWXYZ23456789"
    body = "".join(secrets.choice(alphabet) for _ in range(9))
    return f"{body[:4]}-{body[4:]}{secrets.choice('23456789')}"


def _position(v):
    k = _key(v)
    for value, prefix in ((Position.PROFESSOR, "professor"), (Position.DOTSENT, "dotsent"), (Position.KATTA, "katta"),
                          (Position.ASSISTENT, "assistent"), (Position.STAJOR, "stajor")):
        if k.startswith(prefix):
            return value
    return None


def _role(v):
    k = _key(v)
    if not k or k.startswith("professor-o") or k in ("po", "oqituvchi", "professor-oqituvchi"):
        return Role.PO
    if "mudir" in k:
        return Role.MUDIR
    return None


def _degree(v):
    k = _key(v)
    if not k or k in ("-", "yoq"):
        return ""
    if "dsc" in k or "fan doktori" in k:
        return Degree.DSC
    if "phd" in k or "falsafa" in k:
        return Degree.PHD
    return None


def _title(v):
    k = _key(v)
    if not k or k in ("-", "yoq"):
        return ""
    if k.startswith("dotsent"):
        return AcademicTitle.DOTSENT
    if k.startswith("professor"):
        return AcademicTitle.PROFESSOR
    if "ilmiy xodim" in k:
        return AcademicTitle.SENIOR_RESEARCHER
    return None


def build_template():
    wb = Workbook()
    ws = wb.active
    ws.title = "O'qituvchilar"
    for i, (_, title, required) in enumerate(COLUMNS, start=1):
        c = ws.cell(1, i, title + ("*" if required else ""))
        c.font = Font(bold=True)
        c.fill = PatternFill("solid", fgColor="DCE6F1")
        ws.column_dimensions[c.column_letter].width = 18
    ws.append(["Aliyeva", "Dilnoza", "Shavkatovna", "Katta o'qituvchi", "Professor-o'qituvchi", 1, "", "",
               "+998901234567", "d.aliyeva@example.uz", "", ""])
    ws.append(["Karimov", "Akmal", "Rustamovich", "Dotsent", "Kafedra mudiri", 1, "PhD", "Dotsent", "", "", "", ""])
    lists = {
        "D": ["Professor", "Dotsent", "Katta o'qituvchi", "Assistent", "Stajor-o'qituvchi"],
        "E": ["Professor-o'qituvchi", "Kafedra mudiri"],
        "G": ["PhD", "DSc"],
        "H": ["Dotsent", "Professor", "Katta ilmiy xodim"],
    }
    for col, values in lists.items():
        dv = DataValidation(type="list", formula1='"' + ",".join(values) + '"', allow_blank=True)
        ws.add_data_validation(dv)
        dv.add(f"{col}2:{col}{MAX_ROWS + 1}")
    ws.freeze_panes = "A2"
    note = wb.create_sheet("Izoh")
    for line in [
        "* bilan belgilangan ustunlar majburiy.",
        "Login bo'sh bo'lsa familiya va ism bosh harfidan yasaladi (masalan: aliyeva.d).",
        "Parol bo'sh bo'lsa tasodifiy parol yaratiladi va natija sahifasida bir marta ko'rsatiladi.",
        "Rol bo'sh bo'lsa — Professor-o'qituvchi. Stavka bo'sh bo'lsa — 1.",
        "Namuna qatorlarni o'chirib, o'z ma'lumotlaringizni kiriting.",
    ]:
        note.append([line])
    note.column_dimensions["A"].width = 100
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def import_users(file):
    """Qatorlar natijasi ro'yxatini qaytaradi: {row, name, username, password, ok, message}."""
    try:
        wb = load_workbook(file, data_only=True, read_only=True)
    except Exception:
        raise ValueError("Faylni o'qib bo'lmadi. U .xlsx formatidagi Excel fayl ekanini tekshiring.")
    ws = wb.worksheets[0]
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        raise ValueError("Fayl bo'sh.")
    header = [_key(h) for h in rows[0]]
    index = {}
    for field, title, _ in COLUMNS:
        if _key(title) in header:
            index[field] = header.index(_key(title))
    missing = [title for field, title, req in COLUMNS if req and field not in index]
    if missing:
        raise ValueError("Sarlavhada ustunlar topilmadi: " + ", ".join(missing) + ". Shablondan foydalaning.")
    data_rows = [(n, r) for n, r in enumerate(rows[1:], start=2) if r and any(c not in (None, "") for c in r)]
    if len(data_rows) > MAX_ROWS:
        raise ValueError(f"Bir martada {MAX_ROWS} tadan ko'p qator yuklab bo'lmaydi.")

    results, taken = [], set()
    for n, r in data_rows:
        get = lambda f: _clean(r[index[f]]) if f in index and index[f] < len(r) and r[index[f]] is not None else ""
        last, first, middle = get("last_name"), get("first_name"), get("middle_name")
        res = {"row": n, "name": " ".join(x for x in [last, first, middle] if x), "username": "", "password": "",
               "ok": False, "message": ""}
        errors = []
        if not last or not first:
            errors.append("familiya va ism majburiy")
        position = _position(get("position"))
        if position is None:
            errors.append(f"lavozim noma'lum: «{get('position')}»")
        role = _role(get("role"))
        if role is None:
            errors.append(f"rol noma'lum: «{get('role')}»")
        rate = Decimal(1)
        if get("rate"):
            try:
                rate = Decimal(get("rate").replace(",", "."))
                if not (0 < rate <= 2):
                    raise InvalidOperation
            except InvalidOperation:
                errors.append(f"stavka noto'g'ri: «{get('rate')}»")
        degree, title = _degree(get("academic_degree")), _title(get("academic_title"))
        if degree is None:
            errors.append(f"ilmiy daraja noma'lum: «{get('academic_degree')}»")
        if title is None:
            errors.append(f"ilmiy unvon noma'lum: «{get('academic_title')}»")

        username = get("username")
        if username:
            if not re.fullmatch(r"[\w.@+-]{3,150}", username):
                errors.append("login faqat lotin harflari, raqamlar va . _ - belgilaridan iborat bo'lsin")
            elif username.lower() in taken or User.objects.filter(username__iexact=username).exists():
                errors.append(f"«{username}» logini band")
            else:
                taken.add(username.lower())
        password = get("password")
        user = User(username=username or "x", last_name=last, first_name=first, email=get("email"))
        if password:
            try:
                validate_password(password, user)
            except ValidationError as e:
                errors.append("parol: " + " ".join(e.messages))

        if errors:
            res["message"] = "; ".join(errors)
            results.append(res)
            continue
        username = username or unique_login(slug_login(last, first), taken)
        generated = not password
        password = password or generate_password()
        with transaction.atomic():
            u = User(username=username, last_name=last, first_name=first, middle_name=middle, position=position,
                     role=role, rate=rate, academic_degree=degree, academic_title=title, phone=get("phone"),
                     email=get("email"))
            u.set_password(password)
            u.save()
        res.update(ok=True, username=username, password=password if generated else "",
                   message="qo'shildi" + (" (parol yaratildi)" if generated else " (parol fayldan)"))
        results.append(res)
    return results
