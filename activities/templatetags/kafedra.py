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


@register.filter
def pct_color(p):
    if p is None:
        return "secondary"
    if p >= 100:
        return "success"
    if p >= 50:
        return "primary"
    if p > 0:
        return "warning"
    return "danger"


@register.filter
def status_color(status):
    return {"approved": "success", "rejected": "danger", "pending": "warning"}.get(status, "secondary")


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
