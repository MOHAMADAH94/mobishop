from django.db import migrations, models


def apply_hybrid_defaults(apps, schema_editor):
    LabelPrintSettings = apps.get_model('labels', 'LabelPrintSettings')
    LabelPrintSettings.objects.all().update(
        printer_profile='receipt_hybrid',
        width_mm=40,
        height_mm=30,
        media_type='gap',
        orientation='landscape',
        rotate_deg=90,
        margin_mm=1.2,
        dpi=203,
    )


class Migration(migrations.Migration):

    dependencies = [
        ('labels', '0004_labelprintsettings_rotate_deg'),
    ]

    operations = [
        migrations.AddField(
            model_name='labelprintsettings',
            name='printer_profile',
            field=models.CharField(
                choices=[
                    ('standard', 'طابعة ملصقات مخصصة'),
                    ('receipt_hybrid', 'طابعة فواتير + رول لصاقات'),
                ],
                default='receipt_hybrid',
                help_text='طابعة فواتير تقبل رول لصاقات صغير تحتاج ترتيب خاص (40×30 + Gap + تدوير)',
                max_length=20,
            ),
        ),
        migrations.RunPython(apply_hybrid_defaults, migrations.RunPython.noop),
    ]
