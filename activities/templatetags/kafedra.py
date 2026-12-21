from decimal import Decimal

from django import template

register = template.Library()


@register.filter
def num(value):
    """Decimal('2.00') -> '2', Decimal('2.50') -> '2.5'."""
    if value is None or value == "":
        return ""
    try:
        d = Decimal(value)
    except Exception:
        return value
    if d == d.to_integral():
        return str(d.quantize(Decimal(1)))
    return f"{d.normalize():f}"


# FlyonUI rang nomlari: success, primary, warning, error, neutral.
# To'liq klass nomlari pastda yozilgan, Tailwind ularni shu fayldan topadi:
# progress-success progress-primary progress-warning progress-error progress-neutral
# badge-success badge-primary badge-warning badge-error badge-neutral badge-info alert-info
# text-success text-primary text-warning text-error text-neutral

@register.filter
def pct_color(p):
    if p is None:
        return "neutral"
    if p >= 100:
        return "success"
    if p >= 50:
        return "primary"
    if p > 0:
        return "warning"
    return "error"


@register.filter
def status_color(status):
    return {"approved": "success", "rejected": "error", "pending": "warning", "revision": "info"}.get(status, "neutral")


@register.filter
def status_icon(status):
    return {
        "approved": "icon-[tabler--circle-check]",
        "rejected": "icon-[tabler--x]",
        "pending": "icon-[tabler--clock]",
        "revision": "icon-[tabler--arrow-back-up]",
    }.get(status, "")


@register.filter
def field(form, name):
    """Formadan maydonni nomi bo'yicha olish: {{ form|field:'phone' }}."""
    try:
        return form[name]
    except KeyError:
        return None


@register.filter
def get_item(d, key):
    try:
        return d.get(key)
    except AttributeError:
        return None
