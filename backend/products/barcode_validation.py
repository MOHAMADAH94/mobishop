"""Barcode symbology helpers — validation only; does not invent GS1 identifiers."""
from __future__ import annotations

import re

SYM_CODE128 = 'CODE128'
SYM_EAN13 = 'EAN13'
SYM_UPCA = 'UPCA'
SYM_UNKNOWN = 'UNKNOWN'

_DIGITS = re.compile(r'^\d+$')


def ean13_check_digit(body12: str) -> str:
    """Compute EAN-13 check digit for a 12-digit body."""
    if len(body12) != 12 or not _DIGITS.match(body12):
        raise ValueError('EAN-13 body must be exactly 12 digits')
    total = 0
    for i, ch in enumerate(body12):
        n = int(ch)
        total += n * (1 if i % 2 == 0 else 3)
    return str((10 - (total % 10)) % 10)


def is_valid_ean13(code: str) -> bool:
    code = (code or '').strip()
    if len(code) != 13 or not _DIGITS.match(code):
        return False
    return ean13_check_digit(code[:12]) == code[12]


def is_valid_upca(code: str) -> bool:
    """UPC-A is 12 digits; check digit uses same weighting as EAN-13 on a leading 0."""
    code = (code or '').strip()
    if len(code) != 12 or not _DIGITS.match(code):
        return False
    return is_valid_ean13('0' + code)


def detect_symbology(code: str) -> str:
    code = (code or '').strip()
    if not code:
        return SYM_UNKNOWN
    if is_valid_ean13(code):
        return SYM_EAN13
    if is_valid_upca(code):
        return SYM_UPCA
    # Internal store codes and free-form values: render as Code 128
    return SYM_CODE128


def jsbarcode_format(code: str) -> str:
    """Map detected symbology to JsBarcode format name."""
    sym = detect_symbology(code)
    if sym == SYM_EAN13:
        return 'EAN13'
    if sym == SYM_UPCA:
        return 'UPC'
    return 'CODE128'


def validate_barcode_value(code: str) -> str:
    """
    Normalize and validate a barcode string for storage.
    - Empty allowed (cleared).
    - If 13 digits: must pass EAN-13 check digit.
    - If 12 digits and looks like UPC: must pass UPC-A check digit.
    - Otherwise accept as store Code 128 value (no GS1 claim).
    """
    value = (code or '').strip()
    if not value:
        return ''
    if len(value) > 100:
        raise ValueError('الباركود طويل جداً (الحد 100 حرفاً).')
    if len(value) == 13 and _DIGITS.match(value):
        if not is_valid_ean13(value):
            raise ValueError('رقم EAN-13 غير صالح (خانة التحقق خاطئة).')
        return value
    if len(value) == 12 and _DIGITS.match(value):
        if not is_valid_upca(value):
            raise ValueError('رقم UPC-A غير صالح (خانة التحقق خاطئة).')
        return value
    return value
