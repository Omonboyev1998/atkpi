from decimal import Decimal

from django.db import migrations


def fill(apps, schema_editor):
    from activities.catalog import POINTS

    Category = apps.get_model("activities", "Category")
    for cat in Category.objects.all():
        if cat.code in POINTS and cat.points == 1:
            cat.points = Decimal(str(POINTS[cat.code]))
            cat.save(update_fields=["points"])


class Migration(migrations.Migration):
    dependencies = [("activities", "0009_reports_kpi")]
    operations = [migrations.RunPython(fill, migrations.RunPython.noop)]
