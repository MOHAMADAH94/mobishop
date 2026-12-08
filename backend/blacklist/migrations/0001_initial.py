# Generated manually for shared stolen-device blacklist

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('stores', '0015_store_blacklist_enabled'),
    ]

    operations = [
        migrations.CreateModel(
            name='BlacklistedDevice',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('imei', models.CharField(db_index=True, max_length=20, unique=True)),
                ('phone_model', models.CharField(max_length=120, verbose_name='نوع الجوال')),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                (
                    'reported_by',
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name='blacklist_reports',
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    'store',
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name='blacklist_reports',
                        to='stores.store',
                    ),
                ),
            ],
            options={
                'verbose_name': 'جهاز في القائمة السوداء',
                'verbose_name_plural': 'القائمة السوداء',
                'ordering': ['-created_at'],
            },
        ),
    ]
