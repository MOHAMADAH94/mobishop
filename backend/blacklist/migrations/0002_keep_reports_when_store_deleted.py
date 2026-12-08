import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('blacklist', '0001_initial'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('stores', '0016_store_compat_enabled'),
    ]

    operations = [
        migrations.AlterField(
            model_name='blacklisteddevice',
            name='store',
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name='blacklist_reports',
                to='stores.store',
            ),
        ),
        migrations.AlterField(
            model_name='blacklisteddevice',
            name='reported_by',
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name='blacklist_reports',
                to=settings.AUTH_USER_MODEL,
            ),
        ),
    ]
