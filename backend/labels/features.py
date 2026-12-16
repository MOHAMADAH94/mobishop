"""Feature gate for thermal label printing — mirrors catalog_enabled pattern."""


def is_label_printing_enabled(store) -> bool:
    if not store or not store.is_active:
        return False
    return bool(getattr(store, 'label_printing_enabled', True))
