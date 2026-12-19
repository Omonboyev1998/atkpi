"""Reja bajarilishini hisoblash."""
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal

from django.db.models import Count, Sum

from accounts.models import Role, User

from .models import Activity, AcademicYear, Category, Group, PlanNorm, Status


@dataclass
class Row:
    category: Category
    norm: PlanNorm | None
    plan: Decimal | None
    done: Decimal
    pending: int
    percent: int | None


@dataclass
class GroupBlock:
    code: str
    label: str
    rows: list = field(default_factory=list)
    percent: int | None = None


def _avg(values):
    values = [v for v in values if v is not None]
    return round(sum(values) / len(values)) if values else None


def _build_rows(categories, norms, done, pending):
    rows = []
    for cat in categories:
        norm = norms.get(cat.id)
        plan = norm.value if norm and norm.value else None  # 0 yoki bo'sh = reja yo'q
        d = done.get(cat.id) or Decimal(0)
        pct = min(100, int(round(d / plan * 100))) if plan else None
        rows.append(Row(cat, norm, plan, d, pending.get(cat.id, 0), pct))
    return rows


def group_rows(rows):
    blocks = {code: GroupBlock(code, label) for code, label in Group.choices}
    for r in rows:
        blocks[r.category.group].rows.append(r)
    for b in blocks.values():
        b.percent = _avg([r.percent for r in b.rows])
    return [b for b in blocks.values() if b.rows]


def _summary(rows):
    return {"rows": rows, "groups": group_rows(rows), "overall": _avg([r.percent for r in rows])}


def active_categories():
    return list(Category.objects.filter(is_active=True))


def user_progress(user, year: AcademicYear | None):
    cats = active_categories()
    if not year:
        return _summary(_build_rows(cats, {}, {}, {}))
    norms = {}
    if user.position:
        norms = {n.category_id: n for n in PlanNorm.objects.filter(year=year, position=user.position)}
    qs = Activity.objects.filter(user=user, year=year)
    done = {r["category"]: r["s"] for r in
            qs.filter(status=Status.APPROVED).values("category").annotate(s=Sum("quantity"))}
    pending = {r["category"]: r["c"] for r in
               qs.filter(status=Status.PENDING).values("category").annotate(c=Count("id"))}
    return _summary(_build_rows(cats, norms, done, pending))


def teachers_queryset():
    return User.objects.filter(is_active=True, role__in=[Role.MUDIR, Role.PO])


def kafedra_progress(year, users=None):
    """Har bir o'qituvchi uchun reja bajarilishi. (kategoriyalar, natijalar ro'yxati) qaytaradi."""
    users = list(users if users is not None else teachers_queryset())
    cats = active_categories()
    norms = defaultdict(dict)
    done = defaultdict(dict)
    pending = defaultdict(dict)
    if year:
        for n in PlanNorm.objects.filter(year=year):
            norms[n.position][n.category_id] = n
        base = Activity.objects.filter(year=year, user__in=users)
        for r in base.filter(status=Status.APPROVED).values("user", "category").annotate(s=Sum("quantity")):
            done[r["user"]][r["category"]] = r["s"]
        for r in base.filter(status=Status.PENDING).values("user", "category").annotate(c=Count("id")):
            pending[r["user"]][r["category"]] = r["c"]
    results = []
    for u in users:
        rows = _build_rows(cats, norms.get(u.position, {}), done[u.id], pending[u.id])
        s = _summary(rows)
        s["user"] = u
        s["approved"] = sum(1 for r in rows if r.done)
        s["pending_total"] = sum(r.pending for r in rows)
        results.append(s)
    return cats, results
