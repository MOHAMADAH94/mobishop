"""Feature gate for stolen-device blacklist — mirrors catalog_enabled pattern."""


def is_blacklist_feature_enabled(store) -> bool:
    """Whether the store may use the shared IMEI blacklist."""
    if not store or not store.is_active:
        return False
    return bool(getattr(store, 'blacklist_enabled', False))
    # Future: return store.blacklist_enabled and plan_includes(store, 'blacklist')
