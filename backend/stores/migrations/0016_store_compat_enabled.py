from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('stores', '0015_store_blacklist_enabled'),
    ]

    operations = [
        migrations.AddField(
            model_name='store',
            name='compat_enabled',
            field=models.BooleanField(
                default=False,
                help_text='تفعيل قسم التوافقات — يتحكم بها مدير النظام فقط',
            ),
        ),
    ]
