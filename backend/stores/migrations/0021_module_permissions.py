from django.db import migrations


MODULE_FROM_EXISTING = {
    'labels': {'products', 'products_read'},
    'blacklist': {'pos', 'sales', 'products', 'products_read'},
    'compat': {'products', 'products_read', 'repairs'},
    'cashbox': {'dashboard', 'sales', 'settings'},
}


def _grant_modules(permissions):
    current = list(permissions or [])
    if not current or '*' in current:
        return current
    present = set(current)
    for module, sources in MODULE_FROM_EXISTING.items():
        if module not in present and present.intersection(sources):
            current.append(module)
            present.add(module)
    return current


def grant_module_permissions(apps, schema_editor):
    Role = apps.get_model('stores', 'Role')
    StoreRolePermission = apps.get_model('stores', 'StoreRolePermission')

    for role in Role.objects.exclude(code='owner'):
        updated = _grant_modules(role.permissions)
        if updated != list(role.permissions or []):
            role.permissions = updated
            role.save(update_fields=['permissions'])

    for override in StoreRolePermission.objects.all():
        updated = _grant_modules(override.permissions)
        if updated != list(override.permissions or []):
            override.permissions = updated
            override.save(update_fields=['permissions'])


def revoke_module_permissions(apps, schema_editor):
    Role = apps.get_model('stores', 'Role')
    StoreRolePermission = apps.get_model('stores', 'StoreRolePermission')
    modules = set(MODULE_FROM_EXISTING) | {'catalog', 'store_app'}

    for model in (Role, StoreRolePermission):
        qs = model.objects.all()
        if model is Role:
            qs = qs.exclude(code='owner')
        for row in qs:
            current = [perm for perm in (row.permissions or []) if perm not in modules]
            if current != list(row.permissions or []):
                row.permissions = current
                row.save(update_fields=['permissions'])


class Migration(migrations.Migration):

    dependencies = [
        ('stores', '0020_storesettings_display_currency'),
    ]

    operations = [
        migrations.RunPython(grant_module_permissions, revoke_module_permissions),
    ]
