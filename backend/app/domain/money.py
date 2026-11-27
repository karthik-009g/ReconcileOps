"""Exact signed integer paise. Never use floating-point money."""
import re
from collections.abc import Iterable

MIN_MINOR = -(2**63)
MAX_MINOR = 2**63 - 1
_CANONICAL = re.compile(r"(?:0|-?[1-9][0-9]*)", re.ASCII)


class MoneyError(ValueError):
    pass


def checked_minor(value: int) -> int:
    if type(value) is not int or not MIN_MINOR <= value <= MAX_MINOR:
        raise MoneyError("amount outside signed int64 or not an integer")
    return value


def parse_minor(value: str) -> int:
    if not isinstance(value, str) or len(value) > 20 or _CANONICAL.fullmatch(value) is None:
        raise MoneyError("amount must be a canonical signed integer-paise string")
    return checked_minor(int(value))


def minor_string(value: int) -> str:
    return str(checked_minor(value))


def sum_minor(values: Iterable[int]) -> int:
    # Intermediate Python integers are unbounded. Check each fact, then the final
    # sum; rejecting an intermediate partial sum would make order matter.
    return checked_minor(sum(checked_minor(v) for v in values))


def difference_minor(observed: int, computed: int) -> int:
    return checked_minor(checked_minor(observed) - checked_minor(computed))
