from django.db import migrations


def fill(apps, schema_editor):
    from activities.catalog import CHECKLISTS

    Category = apps.get_model("activities", "Category")
    for cat in Category.objects.filter(checklist=""):
        items = CHECKLISTS.get(cat.code)
        if items:
            cat.checklist = "\n".join(items)
            cat.save(update_fields=["checklist"])


class Migration(migrations.Migration):
    dependencies = [("activities", "0005_review_workflow")]
    operations = [migrations.RunPython(fill, migrations.RunPython.noop)]
