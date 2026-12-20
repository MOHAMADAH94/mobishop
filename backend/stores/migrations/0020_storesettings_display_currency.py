from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('stores', '0019_store_app_disabled_by_default'),
    ]

    operations = [
        migrations.AddField(
            model_name='storesettings',
            name='display_currency',
            field=models.CharField(
                blank=True,
                default='',
                help_text='عملة عرض الأسعار. فارغ يعني العملة الأساسية. لا يغيّر الأسعار المحفوظة.',
                max_length=10,
            ),
        ),
    ]
