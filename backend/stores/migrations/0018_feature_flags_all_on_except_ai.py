from django.db import migrations, models


def apply_feature_defaults(apps, schema_editor):
    Store = apps.get_model('stores', 'Store')
    Store.objects.all().update(
        catalog_enabled=True,
        store_app_enabled=True,
        blacklist_enabled=True,
        compat_enabled=True,
        label_printing_enabled=True,
        ai_assistant_enabled=False,
    )


class Migration(migrations.Migration):

    dependencies = [
        ('stores', '0017_store_label_printing_enabled'),
    ]

    operations = [
        migrations.AlterField(
            model_name='store',
            name='catalog_enabled',
            field=models.BooleanField(
                default=True,
                help_text='تفعيل ميزة store catalog المتجر — يتحكم بها مدير النظام فقط',
            ),
        ),
        migrations.AlterField(
            model_name='store',
            name='store_app_enabled',
            field=models.BooleanField(
                default=True,
                help_text='تفعيل ميزة تطبيق متجرك (Android APK) — يتحكم بها مدير النظام فقط',
            ),
        ),
        migrations.AlterField(
            model_name='store',
            name='ai_assistant_enabled',
            field=models.BooleanField(
                default=False,
                help_text='تفعيل مساعد موبي شوب الذكي (ai_smart_assistant) — يتحكم بها مدير النظام',
            ),
        ),
        migrations.AlterField(
            model_name='store',
            name='blacklist_enabled',
            field=models.BooleanField(
                default=True,
                help_text='تفعيل خدمة القائمة السوداء (أجهزة مشبوهة/مسروقة) — يتحكم بها مدير النظام فقط',
            ),
        ),
        migrations.AlterField(
            model_name='store',
            name='compat_enabled',
            field=models.BooleanField(
                default=True,
                help_text='تفعيل قسم التوافقات — يتحكم بها مدير النظام فقط',
            ),
        ),
        migrations.AlterField(
            model_name='store',
            name='label_printing_enabled',
            field=models.BooleanField(
                default=True,
                help_text='تفعيل مركز طباعة الملصقات الحرارية — يتحكم بها مدير النظام فقط',
            ),
        ),
        migrations.RunPython(apply_feature_defaults, migrations.RunPython.noop),
    ]
