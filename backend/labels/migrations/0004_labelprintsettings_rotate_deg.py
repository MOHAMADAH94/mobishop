from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('labels', '0003_international_size_defaults'),
    ]

    operations = [
        migrations.AddField(
            model_name='labelprintsettings',
            name='rotate_deg',
            field=models.PositiveSmallIntegerField(
                choices=[(0, '0°'), (90, '90°'), (270, '270°')],
                default=90,
                help_text='تدوير محتوى الطباعة/PDF للطابعات الحرارية ورول Gap (Xprinter)',
            ),
        ),
    ]
