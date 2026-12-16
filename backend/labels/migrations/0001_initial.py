import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ('stores', '0017_store_label_printing_enabled'),
    ]

    operations = [
        migrations.CreateModel(
            name='LabelTemplate',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(max_length=120)),
                ('kind', models.CharField(
                    choices=[
                        ('small', 'ملصق صغير'),
                        ('standard', 'ملصق منتج قياسي'),
                        ('device', 'ملصق جهاز'),
                        ('price', 'ملصق سعر'),
                        ('custom', 'مخصص'),
                    ],
                    default='standard',
                    max_length=20,
                )),
                ('width_mm', models.DecimalField(decimal_places=2, max_digits=6)),
                ('height_mm', models.DecimalField(decimal_places=2, max_digits=6)),
                ('fields', models.JSONField(default=list)),
                ('is_system', models.BooleanField(default=False, help_text='قالب افتراضي أُنشئ للنظام — يمكن تعديله لكل متجر')),
                ('is_active', models.BooleanField(default=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('store', models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name='label_templates',
                    to='stores.store',
                )),
            ],
            options={'ordering': ['kind', 'name']},
        ),
        migrations.CreateModel(
            name='LabelPrintSettings',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('width_mm', models.DecimalField(decimal_places=2, default=50, max_digits=6)),
                ('height_mm', models.DecimalField(decimal_places=2, default=30, max_digits=6)),
                ('dpi', models.PositiveSmallIntegerField(choices=[(203, '203 DPI'), (300, '300 DPI')], default=203)),
                ('media_type', models.CharField(
                    choices=[
                        ('gap', 'Gap'),
                        ('black_mark', 'Black Mark'),
                        ('continuous', 'Continuous'),
                    ],
                    default='gap',
                    max_length=20,
                )),
                ('orientation', models.CharField(
                    choices=[('portrait', 'عمودي'), ('landscape', 'أفقي')],
                    default='portrait',
                    max_length=20,
                )),
                ('margin_mm', models.DecimalField(decimal_places=2, default=1, max_digits=5)),
                ('offset_x_mm', models.DecimalField(decimal_places=2, default=0, max_digits=5)),
                ('offset_y_mm', models.DecimalField(decimal_places=2, default=0, max_digits=5)),
                ('show_price_by_default', models.BooleanField(default=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('default_template', models.ForeignKey(
                    blank=True,
                    null=True,
                    on_delete=django.db.models.deletion.SET_NULL,
                    related_name='+',
                    to='labels.labeltemplate',
                )),
                ('store', models.OneToOneField(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name='label_print_settings',
                    to='stores.store',
                )),
            ],
            options={
                'verbose_name': 'إعدادات طباعة الملصقات',
                'verbose_name_plural': 'إعدادات طباعة الملصقات',
            },
        ),
        migrations.AddIndex(
            model_name='labeltemplate',
            index=models.Index(fields=['store', 'is_active'], name='labels_labe_store_i_7c1a0d_idx'),
        ),
    ]
