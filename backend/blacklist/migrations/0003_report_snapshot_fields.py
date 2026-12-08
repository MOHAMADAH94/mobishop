from django.db import migrations, models


def backfill_snapshots(apps, schema_editor):
    Device = apps.get_model('blacklist', 'BlacklistedDevice')
    for row in Device.objects.select_related('store', 'reported_by').all():
        row.store_name = row.store.name if row.store_id else ''
        row.reporter_username = row.reported_by.username if row.reported_by_id else ''
        row.save(update_fields=['store_name', 'reporter_username'])


class Migration(migrations.Migration):

    dependencies = [
        ('blacklist', '0002_keep_reports_when_store_deleted'),
    ]

    operations = [
        migrations.AddField(
            model_name='blacklisteddevice',
            name='store_name',
            field=models.CharField(blank=True, max_length=200),
        ),
        migrations.AddField(
            model_name='blacklisteddevice',
            name='reporter_username',
            field=models.CharField(blank=True, max_length=150),
        ),
        migrations.RunPython(backfill_snapshots, migrations.RunPython.noop),
    ]
