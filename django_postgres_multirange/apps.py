from __future__ import annotations

from typing import Any

from django.apps import AppConfig
from django.db.backends.signals import connection_created


def _register_on_connection(sender: Any, connection: Any, **kwargs: Any) -> None:
    if connection.vendor != "postgresql" or connection.connection is None:
        return
    from .adapters import DjangoMultirangeDumper
    from .utils import Multirange

    connection.connection.adapters.register_dumper(Multirange, DjangoMultirangeDumper)


class PostgresMultiRangeConfig(AppConfig):
    name = "django_postgres_multirange"
    verbose_name = "Django Postgres Multirange"
    default = True
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from .adapters import register_dumpers

        register_dumpers()
        connection_created.connect(_register_on_connection)
