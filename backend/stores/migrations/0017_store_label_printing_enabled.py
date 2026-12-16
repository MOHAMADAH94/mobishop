from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('stores', '0016_store_compat_enabled'),
    ]

    operations = [
        migrations.AddField(
            model_name='store',
            name='label_printing_enabled',
            field=models.BooleanField(
                default=True,
                help_text='تفعيل مركز طباعة الملصقات الحرارية — يتحكم بها مدير النظام فقط',
            ),
        ),
    ]
