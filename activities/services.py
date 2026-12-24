"""Reja bajarilishini hisoblash.

Har bir o'qituvchi va faoliyat turi uchun reja quyidagi tartibda aniqlanadi:
  1. Mudir belgilagan individual reja (IndividualNorm) bo'lsa — o'shasi;
  2. aks holda lavozim normasi (PlanNorm) × stavka; natija butun songa yaxlitlanadi
     (0.5 dan yuqorisi yuqoriga), lekin norma bor bo'lsa kamida 1;
  3. ikkalasi ham bo'lmasa — reja yo'q.
"""
from collections import defaultdict
from datetime import date, timedelta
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
    plan_source: str = ""  # "norm" | "rate" | "multi" | "individual" | ""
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


def _rate_txt(r):
    return fmt_num(r).replace(".", ",")


def post_plan(norm, rate, individual=None):
    """Bitta shtat (asosiy yoki o'rindoshlik) rejasi: individual reja yoki norma × stavka (yaxlitlangan)."""
    if individual is not None:
        return individual.value if individual.value and individual.value > 0 else None
    if norm is None or not norm.value:
        return None
    return scale_by_rate(norm.value, rate)


def resolve_plan_parts(parts, individual):
    """Asosiy shtat + o'rindoshlik: har biri alohida reja (o'z normasi × stavkasi), jami — yig'indisi.

    parts — [(norm, stavka, lavozim nomi)]. Mudirning individual rejasi asosiy shtatga qo'llanadi."""
    if len(parts) <= 1:
        norm, rate = (parts[0][0], parts[0][1]) if parts else (None, ONE)
        return resolve_plan(norm, rate, individual)
    if all(n is None for n, _, _ in parts) and individual is None:
        return None, "", "", ""
    terms, total = [], Decimal(0)
    for i, (n, r, label) in enumerate(parts):
        v = post_plan(n, r, individual if i == 0 else None)
        total += v or 0
        kind = "asosiy" if i == 0 else "o'rindoshlik"
        how = "individual" if i == 0 and individual is not None else f"{fmt_num(n.value) if n and n.value else 0} × {_rate_txt(r)}"
        terms.append(f"{label} ({kind}): {how} → {fmt_num(v) or 0}")
    if total <= 0:
        return None, "0", "; ".join(terms), "multi"
    return total, fmt_num(total), "; ".join(terms) + f"; jami {fmt_num(total)}", (
        "individual" if individual is not None else "multi")


def post_plans(user, year):
    """Har bir shtat uchun alohida reja va unga taqsimlangan tasdiqlangan ishlar.

    Taqsimot (har bir faoliyat turi bo'yicha, sana tartibida): avval asosiy shtat rejasi to'ldiriladi,
    so'ng o'rindoshlik rejasi; hammasidan ortgani asosiy shtatga «rejadan tashqari» bo'lib yoziladi."""
    from accounts.models import Position

    parts = user.position_parts()
    if not parts or not year:
        return []
    names = dict(Position.choices)
    cats = active_categories()
    norms = defaultdict(dict)
    for n in PlanNorm.objects.filter(year=year, position__in=[p for p, _, _ in parts]):
        norms[n.position][n.category_id] = n
    overrides = {o.category_id: o for o in IndividualNorm.objects.filter(year=year, user=user)}
    acts = defaultdict(list)
    for a in (activities_for(user, year).filter(status=Status.APPROVED).select_related("category")
              .order_by("date", "pk")):
        acts[a.category_id].append(a)
    posts = [{"index": i, "position": p, "position_name": names.get(p, p), "rate": r, "is_main": i == 0,
              "rows": []} for i, (p, r, _) in enumerate(parts)]
    for cat in cats:
        plans = [post_plan(norms[p].get(cat.id), r, overrides.get(cat.id) if i == 0 else None)
                 for i, (p, r, _) in enumerate(parts)]
        caps = [v or Decimal(0) for v in plans]
        assigned = [[] for _ in parts]
        for a in acts.get(cat.id, []):
            for i in range(len(parts)):
                if caps[i] > 0:
                    assigned[i].append(a)
                    caps[i] -= a.quantity
                    break
            else:
                assigned[0].append(a)
        for i, post in enumerate(posts):
            done = sum((a.quantity for a in assigned[i]), Decimal(0))
            plan = plans[i]
            post["rows"].append({"category": cat, "plan": plan, "acts": assigned[i], "done": done,
                                 "percent": min(100, int(round(done / plan * 100))) if plan else None})
    for post in posts:
        post["overall"] = _avg([r["percent"] for r in post["rows"]])
    return posts


def plan_parts_for(user, norms_by_position):
    """Foydalanuvchi lavozimlari uchun [(norms_dict, stavka, nomi)]."""
    from accounts.models import Position

    names = dict(Position.choices)
    return [(norms_by_position.get(pos, {}), rate, names.get(pos, pos)) for pos, rate, _ in user.position_parts()]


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


def _build_rows(categories, parts, done, pending, overrides=None):
    """parts — [(norms_dict, stavka, lavozim nomi)]; bo'sh bo'lsa reja yo'q."""
    overrides = overrides or {}
    rows = []
    for cat in categories:
        cat_parts = [(norms.get(cat.id), rate, label) for norms, rate, label in parts]
        norm = cat_parts[0][0] if cat_parts else None
        ind = overrides.get(cat.id)
        plan, display, title, source = resolve_plan_parts(cat_parts, ind)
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
        return _summary(_build_rows(cats, [], {}, {}))
    positions = {p for p, _, _ in user.position_parts()}
    by_pos = defaultdict(dict)
    for n in PlanNorm.objects.filter(year=year, position__in=positions):
        by_pos[n.position][n.category_id] = n
    overrides = {o.category_id: o for o in IndividualNorm.objects.filter(year=year, user=user)}
    done, pending = _aggregate(year, [user])
    return _summary(_build_rows(cats, plan_parts_for(user, by_pos), done[user.id], pending[user.id], overrides))


def teachers_queryset():
    return User.objects.filter(is_active=True, role__in=[Role.MUDIR, Role.PO]).prefetch_related("extra_positions")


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
        rows = _build_rows(cats, plan_parts_for(u, norms), done[u.id], pending[u.id], overrides[u.id])
        s = _summary(rows)
        s["user"] = u
        s["approved"] = sum(1 for r in rows if r.done)
        s["pending_total"] = sum(r.pending for r in rows)
        results.append(s)
    return cats, results


# --------------------------------------------------------------------------- grafiklar uchun ma'lumot

MONTHS_UZ = ["Yan", "Fev", "Mar", "Apr", "May", "Iyun", "Iyul", "Avg", "Sen", "Okt", "Noy", "Dek"]


def _year_months(year):
    months = []
    y, m = year.start_date.year, year.start_date.month
    while (y, m) <= (year.end_date.year, year.end_date.month):
        months.append((y, m))
        m += 1
        if m == 13:
            y, m = y + 1, 1
    return months


def monthly_dynamics(year, user=None):
    """Oylar bo'yicha tasdiqlangan ishlar soni, yo'nalishlar kesimida.

    user berilsa — shu o'qituvchi (muallif yoki hammuallif), aks holda butun kafedra.
    """
    if not year:
        return None
    from django.db.models.functions import TruncMonth

    months = _year_months(year)
    qs = activities_for(user, year) if user is not None else Activity.objects.filter(year=year)
    qs = qs.filter(status=Status.APPROVED, date__gte=year.start_date, date__lte=year.end_date)
    counts = defaultdict(int)
    for r in (qs.order_by().annotate(m=TruncMonth("date")).values("m", "category__group")
              .annotate(c=Count("id", distinct=True))):
        counts[(r["m"].year, r["m"].month, r["category__group"])] += r["c"]
    labels = [f"{MONTHS_UZ[m - 1]} {str(y)[2:]}" for y, m in months]
    today = date.today()
    current = (today.year, today.month)
    # Hali kelmagan oylar 0 emas, bo'sh (null) — "ish bajarilmagan" deb o'qilmasin.
    series = [{"key": code, "label": label,
               "data": [counts[(y, m, code)] if (y, m) <= current else None for y, m in months]}
              for code, label in Group.choices]
    return {"labels": labels, "series": series}


def group_comparison(results, user=None):
    """Yo'nalishlar bo'yicha kafedra o'rtacha foizi (va berilsa — o'qituvchining o'z foizi)."""
    labels, avg, mine = [], [], []
    own = next((r for r in results if user is not None and r["user"].pk == user.pk), None)
    for code, label in Group.choices:
        vals = [g.percent for r in results for g in r["groups"] if g.code == code and g.percent is not None]
        labels.append(label)
        avg.append(round(sum(vals) / len(vals)) if vals else None)
        if own is not None:
            mine.append(next((g.percent for g in own["groups"] if g.code == code), None))
    series = []
    if own is not None:
        series.append({"key": "me", "label": "Men", "data": mine})
    series.append({"key": "avg", "label": "Kafedra o'rtachasi", "data": avg})
    return {"labels": labels, "series": series}


# --------------------------------------------------------------------------- KPI ball va reyting

def kpi_scores(year, users, start=None, end=None):
    """{user_id: ball} — tasdiqlangan ishlar (muallif va hammuallif) bo'yicha: miqdor × faoliyat turi bali."""
    from django.db.models import DecimalField, ExpressionWrapper

    scores = defaultdict(Decimal)
    if not year:
        return scores
    own = Activity.objects.filter(year=year, status=Status.APPROVED, user__in=users)
    co = Activity.co_users.through.objects.filter(activity__year=year, activity__status=Status.APPROVED,
                                                  user__in=users).exclude(activity__user_id=F("user_id"))
    if start:
        own, co = own.filter(date__gte=start), co.filter(activity__date__gte=start)
    if end:
        own, co = own.filter(date__lte=end), co.filter(activity__date__lte=end)
    expr = ExpressionWrapper(F("quantity") * F("category__points"), output_field=DecimalField(max_digits=12, decimal_places=2))
    for r in own.values("user").annotate(s=Sum(expr)):
        scores[r["user"]] += r["s"] or 0
    expr_co = ExpressionWrapper(F("activity__quantity") * F("activity__category__points"),
                                output_field=DecimalField(max_digits=12, decimal_places=2))
    for r in co.values("user").annotate(s=Sum(expr_co)):
        scores[r["user"]] += r["s"] or 0
    return scores


def semester_bounds(year):
    """(1-semestr: boshi–31-yanvar, 2-semestr: 1-fevral–oxiri)"""
    split = date(year.end_date.year, 2, 1)
    return (year.start_date, split - timedelta(days=1)), (split, year.end_date)


def max_points(rows):
    """Reja to'liq bajarilsa to'planadigan ball: Σ reja × faoliyat turi bali."""
    return sum((r.plan * r.category.points for r in rows if r.plan), Decimal(0))


def rating(year):
    users = list(teachers_queryset())
    _, results = kafedra_progress(year, users)
    by_user = {r["user"].pk: r for r in results}
    (s1a, s1b), (s2a, s2b) = semester_bounds(year)
    total = kpi_scores(year, users)
    sem1 = kpi_scores(year, users, s1a, s1b)
    sem2 = kpi_scores(year, users, s2a, s2b)
    prev = AcademicYear.objects.filter(end_date__lt=year.start_date).order_by("-end_date").first()
    prev_scores = kpi_scores(prev, users) if prev else {}
    rows = []
    for u in users:
        score = total.get(u.pk, Decimal(0))
        mx = max_points(by_user[u.pk]["rows"])
        rows.append({"user": u, "score": score, "sem1": sem1.get(u.pk, Decimal(0)),
                     "sem2": sem2.get(u.pk, Decimal(0)), "prev": prev_scores.get(u.pk) if prev else None,
                     "overall": by_user[u.pk]["overall"], "max": mx,
                     "kpi_pct": min(100, int(round(score * 100 / mx))) if mx else None,
                     "approved": by_user[u.pk]["approved"]})
    rows.sort(key=lambda r: (-r["score"], -(r["overall"] or 0), r["user"].last_name))
    top = rows[0]["score"] if rows and rows[0]["score"] else Decimal(1)
    for i, r in enumerate(rows, start=1):
        r["rank"] = i
        r["bar"] = round(r["score"] * 100 / top) if top else 0
    return rows, prev
