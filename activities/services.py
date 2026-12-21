"""Reja bajarilishini hisoblash.

Har bir o'qituvchi va faoliyat turi uchun reja quyidagi tartibda aniqlanadi:
  1. Mudir belgilagan individual reja (IndividualNorm) bo'lsa — o'shasi;
  2. aks holda lavozim normasi (PlanNorm) × stavka; natija butun songa yaxlitlanadi
     (0.5 dan yuqorisi yuqoriga), lekin norma bor bo'lsa kamida 1;
  3. ikkalasi ham bo'lmasa — reja yo'q.
"""
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

from django.db.models import Count, F, Q, Sum

from accounts.models import Role, User

from .models import Activity, AcademicYear, Category, Group, IndividualNorm, PlanNorm, Status

ONE = Decimal(1)


def fmt_num(v):
    if v is None:
        return ""
    v = Decimal(v)
    return str(v.quantize(ONE)) if v == v.to_integral() else f"{v.normalize():f}"


def scale_by_rate(value, rate):
    """Lavozim normasini stavkaga moslaydi."""
    if value is None or value <= 0:
        return None
    rate = Decimal(rate) if rate is not None else ONE
    if rate <= 0 or rate == ONE:
        return value
    scaled = (value * rate).quantize(ONE, rounding=ROUND_HALF_UP)
    return max(scaled, ONE)


@dataclass
class Row:
    category: Category
    norm: PlanNorm | None
    plan: Decimal | None
    done: Decimal
    pending: int
    percent: int | None
    plan_display: str = ""
    plan_title: str = ""
    plan_source: str = ""  # "norm" | "rate" | "individual" | ""
    individual: IndividualNorm | None = None


@dataclass
class GroupBlock:
    code: str
    label: str
    rows: list = field(default_factory=list)
    percent: int | None = None


def _avg(values):
    values = [v for v in values if v is not None]
    return round(sum(values) / len(values)) if values else None


def resolve_plan(norm, rate, individual):
    """(plan, display, title, source) qaytaradi."""
    if individual is not None:
        plan = individual.value if individual.value and individual.value > 0 else None
        title = "Individual reja (mudir belgilagan)"
        if individual.comment:
            title += f": {individual.comment}"
        return plan, (fmt_num(plan) if plan else "0"), title, "individual"
    base = norm.value if norm and norm.value else None
    if norm is None:
        return None, "", "", ""
    plan = scale_by_rate(base, rate)
    if plan is not None and plan != base:
        title = f"Lavozim rejasi {norm.display}, {fmt_num(rate)} stavka bo'yicha"
        return plan, fmt_num(plan), title, "rate"
    return plan, norm.display, norm.text, "norm"


def _build_rows(categories, norms, done, pending, rate=ONE, overrides=None):
    overrides = overrides or {}
    rows = []
    for cat in categories:
        norm = norms.get(cat.id)
        ind = overrides.get(cat.id)
        plan, display, title, source = resolve_plan(norm, rate, ind)
        d = done.get(cat.id) or Decimal(0)
        pct = min(100, int(round(d / plan * 100))) if plan else None
        rows.append(Row(cat, norm, plan, d, pending.get(cat.id, 0), pct, display, title, source, ind))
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


def _aggregate(year, users):
    """Muallif va hammualliflik bo'yicha: {user_id: {category_id: done}}, {user_id: {category_id: pending}}.

    Hammuallifga ish to'liq miqdorda yoziladi (har bir muallif rejasiga).
    """
    done = defaultdict(lambda: defaultdict(Decimal))
    pending = defaultdict(lambda: defaultdict(int))
    own = Activity.objects.filter(year=year, user__in=users)
    for r in own.filter(status=Status.APPROVED).values("user", "category").annotate(s=Sum("quantity")):
        done[r["user"]][r["category"]] += r["s"]
    for r in own.filter(status=Status.PENDING).values("user", "category").annotate(c=Count("id")):
        pending[r["user"]][r["category"]] += r["c"]
    co = Activity.co_users.through.objects.filter(activity__year=year, user__in=users) \
        .exclude(activity__user_id=F("user_id"))
    for r in co.filter(activity__status=Status.APPROVED).values("user", "activity__category") \
            .annotate(s=Sum("activity__quantity")):
        done[r["user"]][r["activity__category"]] += r["s"]
    for r in co.filter(activity__status=Status.PENDING).values("user", "activity__category") \
            .annotate(c=Count("id")):
        pending[r["user"]][r["activity__category"]] += r["c"]
    return done, pending


def activities_for(user, year=None):
    """O'qituvchi muallif yoki hammuallif bo'lgan ishlar."""
    qs = Activity.objects.filter(Q(user=user) | Q(co_users=user)).distinct()
    if year:
        qs = qs.filter(year=year)
    return qs


def user_progress(user, year: AcademicYear | None):
    cats = active_categories()
    if not year:
        return _summary(_build_rows(cats, {}, {}, {}))
    norms = {}
    if user.position:
        norms = {n.category_id: n for n in PlanNorm.objects.filter(year=year, position=user.position)}
    overrides = {o.category_id: o for o in IndividualNorm.objects.filter(year=year, user=user)}
    done, pending = _aggregate(year, [user])
    return _summary(_build_rows(cats, norms, done[user.id], pending[user.id], user.rate, overrides))


def teachers_queryset():
    return User.objects.filter(is_active=True, role__in=[Role.MUDIR, Role.PO])


def kafedra_progress(year, users=None):
    """Har bir o'qituvchi uchun reja bajarilishi. (kategoriyalar, natijalar ro'yxati) qaytaradi."""
    users = list(users if users is not None else teachers_queryset())
    cats = active_categories()
    norms = defaultdict(dict)
    overrides = defaultdict(dict)
    done, pending = defaultdict(dict), defaultdict(dict)
    if year:
        for n in PlanNorm.objects.filter(year=year):
            norms[n.position][n.category_id] = n
        for o in IndividualNorm.objects.filter(year=year, user__in=users):
            overrides[o.user_id][o.category_id] = o
        done, pending = _aggregate(year, users)
    results = []
    for u in users:
        rows = _build_rows(cats, norms.get(u.position, {}), done[u.id], pending[u.id], u.rate, overrides[u.id])
        s = _summary(rows)
        s["user"] = u
        s["approved"] = sum(1 for r in rows if r.done)
        s["pending_total"] = sum(r.pending for r in rows)
        results.append(s)
    return cats, results
