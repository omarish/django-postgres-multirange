from __future__ import annotations

from django.db.backends.postgresql.psycopg_any import Range

try:
    from psycopg.types.multirange import Multirange
except ImportError as exc:  # pragma: no cover
    raise ImportError(
        "django-postgres-multirange requires psycopg 3. Install it with "
        "`pip install 'psycopg[binary]'`."
    ) from exc


def is_range_pair(value: object) -> bool:
    """Return True if value looks like a single (lower, upper) range pair."""
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        return False
    # Serialized range objects are dicts; a two-dict list is a multirange.
    if isinstance(value[0], dict) or isinstance(value[1], dict):
        return False
    return not isinstance(value[0], (list, tuple, Range, Multirange)) and not isinstance(
        value[1], (list, tuple, Range, Multirange)
    )


def is_range_value(value: object) -> bool:
    """Return True if value is a Range or a (lower, upper) pair."""
    return isinstance(value, Range) or is_range_pair(value)
