"""Finite decimal literals for WSF Script, without changing model precision."""
from decimal import Decimal
import math


def number(value, *, precision=None):
    # WSF rejects tokens such as 3e-12 and 32-bit-overflowing integer literals.
    # Expanding the already rounded decimal preserves accumulated balances;
    # integers outside signed 32-bit range get a trailing .0 so WSF parses them as double.
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError('AFSIM requires a finite numeric literal')
    text = str(value) if precision is None else format(value, f'.{precision}g')
    formatted = format(Decimal(text), 'f')
    if '.' not in formatted and abs(Decimal(formatted)) > 2147483647:
        formatted += '.0'
    return formatted
