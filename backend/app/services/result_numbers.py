"""Keep wire values exact across JSON, JavaScript and spreadsheet exports."""
from decimal import Decimal
import math

MAX_SAFE_INTEGER = 2**53 - 1


def json_number(value):
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value if abs(value) <= MAX_SAFE_INTEGER else str(value)
    if isinstance(value, Decimal):
        if not value.is_finite():
            return str(value)
        if value == value.to_integral():
            return json_number(int(value))
        candidate = float(value)
        # JSON's shortest float spelling must reconstruct the original decimal.
        if math.isfinite(candidate) and abs(value) <= MAX_SAFE_INTEGER and Decimal(str(candidate)) == value:
            return candidate
        return format(value, 'f')
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    return value
