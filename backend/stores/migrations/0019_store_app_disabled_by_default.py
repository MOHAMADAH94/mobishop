from django.db import migrations, models


def disable_store_app(apps, schema_editor):
    Store = apps.get_model('stores', 'Store')
    Store.objects.all().update(store_app_enabled=False)


class Migration(migrations.Migration):

    dependencies = [
        ('stores', '0018_feature_flags_all_on_except_ai'),
    ]

    operations = [
        migrations.AlterField(
            model_name='store',
            name='store_app_enabled',
            field=models.BooleanField(
                default=False,
                help_text='تفعيل ميزة تطبيق متجرك (Android APK) — يتحكم بها مدير النظام فقط',
            ),
        ),
        migrations.RunPython(disable_store_app, migrations.RunPython.noop),
    ]
