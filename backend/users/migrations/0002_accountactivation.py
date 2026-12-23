import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def create_activation_table(apps, schema_editor):
    from users.models import AccountActivation

    connection = schema_editor.connection
    existing = connection.introspection.table_names()
    model = AccountActivation
    if model._meta.db_table in existing:
        with connection.cursor() as cursor:
            columns = {
                column.name
                for column in connection.introspection.get_table_description(cursor, model._meta.db_table)
            }
        for field in model._meta.local_fields:
            if field.column not in columns:
                schema_editor.add_field(model, field)
        return
    schema_editor.create_model(model)


class Migration(migrations.Migration):

    dependencies = [
        ('users', '0001_initial'),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.CreateModel(
                    name='AccountActivation',
                    fields=[
                        ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                        ('token', models.CharField(max_length=64, unique=True)),
                        ('expires_at', models.DateTimeField()),
                        ('used_at', models.DateTimeField(blank=True, null=True)),
                        ('created_at', models.DateTimeField(auto_now_add=True)),
                        ('user', models.ForeignKey(
                            db_constraint=False,
                            on_delete=django.db.models.deletion.CASCADE,
                            related_name='activations',
                            to=settings.AUTH_USER_MODEL,
                        )),
                    ],
                    options={
                        'ordering': ['-created_at'],
                    },
                ),
            ],
            database_operations=[
                migrations.RunPython(create_activation_table, migrations.RunPython.noop),
            ],
        ),
    ]
