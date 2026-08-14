"""psycopg adapters that mirror Django's Range dumper behavior."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from psycopg import adapters
from psycopg.postgres import types as pg_types
from psycopg.types.multirange import MultirangeDumper

# Imported via .utils for its friendly "requires psycopg 3" error.
from .utils import Multirange

if TYPE_CHECKING:
    from psycopg.adapt import PyFormat
    from psycopg.types.multirange import BaseMultirangeDumper


def _multirange_oids() -> tuple[int, int]:
    return pg_types["tsmultirange"].oid, pg_types["tstzmultirange"].oid


class DjangoMultirangeDumper(MultirangeDumper):
    """Dump naive-datetime multiranges as tstzmultirange, like Django does for ranges."""

    def upgrade(self, obj: Multirange[Any], format: PyFormat) -> BaseMultirangeDumper:
        dumper = super().upgrade(obj, format)
        tsmultirange_oid, tstzmultirange_oid = _multirange_oids()
        if dumper is not self and getattr(dumper, "oid", None) == tsmultirange_oid:
            dumper.oid = tstzmultirange_oid
        return dumper


def register_dumpers() -> None:
    adapters.register_dumper(Multirange, DjangoMultirangeDumper)
