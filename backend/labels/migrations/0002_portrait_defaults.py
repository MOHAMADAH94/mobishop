from decimal import Decimal

from django.db import migrations, models


def apply_portrait_defaults(apps, schema_editor):
    LabelPrintSettings = apps.get_model('labels', 'LabelPrintSettings')
    for row in LabelPrintSettings.objects.all():
        changed = []
        if row.orientation != 'portrait':
            row.orientation = 'portrait'
            changed.append('orientation')
        w = Decimal(row.width_mm)
        h = Decimal(row.height_mm)
        if w > h:
            row.width_mm = h
            row.height_mm = w
            changed.extend(['width_mm', 'height_mm'])
        if changed:
            row.save(update_fields=changed)


class Migration(migrations.Migration):

    dependencies = [
        ('labels', '0001_initial'),
    ]

    operations = [
        migrations.AlterField(
            model_name='labelprintsettings',
            name='width_mm',
            field=models.DecimalField(decimal_places=2, default=30, max_digits=6),
        ),
        migrations.AlterField(
            model_name='labelprintsettings',
            name='height_mm',
            field=models.DecimalField(decimal_places=2, default=40, max_digits=6),
        ),
        migrations.RunPython(apply_portrait_defaults, migrations.RunPython.noop),
    ]
