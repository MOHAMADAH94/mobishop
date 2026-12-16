"""Physical label page size helpers."""
from __future__ import annotations

from decimal import Decimal


def normalize_size(
    width_mm: Decimal | float | str,
    height_mm: Decimal | float | str,
) -> tuple[Decimal, Decimal]:
    """Return width/height as Decimals without altering the client's choice."""
    return Decimal(str(width_mm)), Decimal(str(height_mm))


def align_size_to_orientation(
    width_mm: Decimal | float | str,
    height_mm: Decimal | float | str,
    orientation: str | None,
) -> tuple[Decimal, Decimal]:
    """
    Optional helper when the client explicitly asks to match size to orientation.
    Does not run automatically on print — orientation remains a free choice.
    """
    w = Decimal(str(width_mm))
    h = Decimal(str(height_mm))
    orient = (orientation or '').lower()
    if orient == 'portrait' and w > h:
        return h, w
    if orient == 'landscape' and h > w:
        return h, w
    return w, h


# Backwards-compatible alias (no longer auto-swaps on its own)
def resolve_oriented_size(width_mm, height_mm, orientation=None):
    return normalize_size(width_mm, height_mm)
