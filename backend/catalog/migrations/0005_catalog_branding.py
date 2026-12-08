from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('catalog', '0004_catalog_location'),
    ]

    operations = [
        migrations.AddField(
            model_name='storecatalogprofile',
            name='primary_color',
            field=models.CharField(
                blank=True,
                default='',
                help_text='لون أساسي للمعرض العام بصيغة #RRGGBB — فارغ = ثيم التطبيق',
                max_length=7,
            ),
        ),
        migrations.AddField(
            model_name='storecatalogprofile',
            name='home_layout',
            field=models.CharField(
                choices=[('categories', 'تصنيفات'), ('latest_products', 'أحدث المنتجات')],
                default='categories',
                help_text='تخطيط الصفحة الرئيسية للمعرض العام',
                max_length=20,
            ),
        ),
    ]
