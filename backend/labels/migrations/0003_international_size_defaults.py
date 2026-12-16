from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('labels', '0002_portrait_defaults'),
    ]

    operations = [
        migrations.AlterField(
            model_name='labelprintsettings',
            name='width_mm',
            field=models.DecimalField(decimal_places=2, default=50, max_digits=6),
        ),
        migrations.AlterField(
            model_name='labelprintsettings',
            name='height_mm',
            field=models.DecimalField(decimal_places=2, default=30, max_digits=6),
        ),
        migrations.AlterField(
            model_name='labelprintsettings',
            name='orientation',
            field=models.CharField(
                choices=[('portrait', 'عمودي'), ('landscape', 'أفقي')],
                default='landscape',
                help_text='اختياري للعميل — لا يغيّر المقاس تلقائياً',
                max_length=20,
            ),
        ),
    ]
