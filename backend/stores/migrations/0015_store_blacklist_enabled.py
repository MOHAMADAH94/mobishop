# Generated manually for blacklist feature flag

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('stores', '0014_ai_assistant_support_and_flag'),
    ]

    operations = [
        migrations.AddField(
            model_name='store',
            name='blacklist_enabled',
            field=models.BooleanField(
                default=False,
                help_text='تفعيل خدمة القائمة السوداء (أجهزة مشبوهة/مسروقة) — يتحكم بها مدير النظام فقط',
            ),
        ),
    ]
