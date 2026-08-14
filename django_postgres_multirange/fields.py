from __future__ import annotations

import datetime
import json
from typing import TYPE_CHECKING, Any, ClassVar

from django.contrib.postgres import lookups
from django.contrib.postgres.fields.ranges import (
    CANONICAL_RANGE_BOUNDS,
    BigIntegerRangeField,
    DateRangeField,
    DateTimeRangeField,
    DecimalRangeField,
    IntegerRangeField,
    RangeField,
    RangeOperators,
)
from django.contrib.postgres.fields.utils import AttributeSetter
from django.contrib.postgres.utils import prefix_validation_error
from django.core import exceptions
from django.db import models
from django.db.backends.postgresql.psycopg_any import Range
from django.db.models.fields.mixins import CheckFieldDefaultMixin
from django.db.models.functions import Cast
from django.db.models.lookups import PostgresOperatorLookup
from django.utils.translation import gettext_lazy as _

from . import forms
from .utils import Multirange, is_range_value

if TYPE_CHECKING:
    from collections.abc import Sequence

    from django.db.backends.base.base import BaseDatabaseWrapper
    from django.db.models.sql.compiler import SQLCompiler

try:
    from django.contrib.postgres.utils import CheckPostgresInstalledMixin
except ImportError:  # Django < 6.0

    class CheckPostgresInstalledMixin:  # type: ignore[no-redef]
        pass


__all__ = [
    "MultiRangeField",
    "IntegerMultiRangeField",
    "BigIntegerMultiRangeField",
    "DecimalMultiRangeField",
    "DateTimeMultiRangeField",
    "DateMultiRangeField",
]


class MultiRangeField(CheckPostgresInstalledMixin, CheckFieldDefaultMixin, models.Field):
    """Base field for PostgreSQL multirange types.

    Python values are :class:`~psycopg.types.multirange.Multirange` objects
    (a mutable sequence of :class:`~psycopg.types.range.Range`). Lists of
    ranges or ``(lower, upper)`` pairs are accepted on assignment, matching
    :class:`~django.contrib.postgres.fields.RangeField`.
    """

    empty_strings_allowed = False
    default_error_messages = {
        "item_invalid": _("Range %(nth)s in the multirange did not validate:"),
    }
    _default_hint = ("list", "[]")
    range_field_class: ClassVar[type[RangeField]]
    form_field: ClassVar[type[forms.BaseMultiRangeField]]

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        if "default_bounds" in kwargs:
            raise TypeError(f"Cannot use 'default_bounds' with {self.__class__.__name__}.")
        self.range_field = self._make_range_field()
        self.base_field: models.Field = self.range_field.base_field
        super().__init__(*args, **kwargs)

    def _make_range_field(self) -> RangeField:
        return self.range_field_class()

    @property
    def model(self) -> type[models.Model]:
        try:
            return self.__dict__["model"]
        except KeyError:
            raise AttributeError(
                f"'{self.__class__.__name__}' object has no attribute 'model'"
            ) from None

    @model.setter
    def model(self, model: type[models.Model]) -> None:
        self.__dict__["model"] = model
        self.range_field.model = model

    @classmethod
    def _choices_is_value(cls, value: Any) -> bool:
        return isinstance(value, (list, tuple, Multirange)) or super()._choices_is_value(value)

    def set_attributes_from_name(self, name: str) -> None:
        super().set_attributes_from_name(name)
        self.range_field.set_attributes_from_name(name)

    def _placeholder_db_type(self, value: Any, connection: BaseDatabaseWrapper) -> str | None:
        # contains / overlap may pass a single Range; don't cast that to a
        # multirange or PostgreSQL will reject the range literal.
        if isinstance(value, Range):
            return self.range_field.db_type(connection)
        return self.db_type(connection)

    def get_placeholder(
        self, value: Any, compiler: SQLCompiler, connection: BaseDatabaseWrapper
    ) -> str:
        return f"%s::{self._placeholder_db_type(value, connection)}"

    def get_placeholder_sql(
        self, value: Any, compiler: SQLCompiler, connection: BaseDatabaseWrapper
    ) -> tuple[str, Sequence[Any]]:
        db_type = self._placeholder_db_type(value, connection)
        if hasattr(value, "as_sql"):
            sql, params = compiler.compile(value)
            return f"{sql}::{db_type}", params
        return f"%s::{db_type}", (value,)

    def get_prep_value(self, value: Any) -> Any:
        if value is None:
            return None
        return self._to_multirange(value, prep=True)

    def to_python(self, value: Any) -> Any:
        if value is None or isinstance(value, Multirange):
            return value
        if isinstance(value, str):
            try:
                value = json.loads(value)
            except json.JSONDecodeError:
                return value
        return self._to_multirange(value, prep=False)

    def _to_multirange(self, value: Any, *, prep: bool) -> Any:
        if isinstance(value, Multirange):
            items = list(value)
        elif isinstance(value, dict) or isinstance(value, Range) or is_range_value(value):
            items = [value]
        elif isinstance(value, (list, tuple)):
            items = list(value)
        else:
            return value
        return Multirange(self._convert_range(item, prep=prep) for item in items)

    def _range_to_python(self, value: Any) -> Any:
        if isinstance(value, dict):
            return self.range_field.to_python(json.dumps(value))
        return self.range_field.to_python(value)

    def _convert_range(self, value: Any, *, prep: bool) -> Any:
        if prep:
            value = (
                self._range_to_python(value)
                if isinstance(value, dict)
                else self.range_field.get_prep_value(value)
            )
            return self._prep_range_bounds(value)
        return self._range_to_python(value)

    def _prep_range_bounds(self, value: Any) -> Any:
        """Run each bound through the subtype field (e.g. make datetimes aware)."""
        if not isinstance(value, Range) or value.isempty:
            return value
        lower = value.lower
        upper = value.upper
        if lower is not None:
            lower = self.base_field.get_prep_value(lower)
        if upper is not None:
            upper = self.base_field.get_prep_value(upper)
        return self.range_field.range_type(lower, upper, value.bounds)

    def value_to_string(self, obj: Any) -> str | None:
        value = self.value_from_object(obj)
        if value is None:
            return None
        ranges = []
        for item in value:
            setter = AttributeSetter(self.range_field.attname, item)
            ranges.append(json.loads(self.range_field.value_to_string(setter)))
        return json.dumps(ranges)

    def validate(self, value: Any, model_instance: models.Model | None) -> None:
        super().validate(value, model_instance)
        if value is None:
            return
        for index, item in enumerate(value):
            try:
                self.range_field.validate(item, model_instance)
            except exceptions.ValidationError as error:
                raise prefix_validation_error(
                    error,
                    prefix=self.error_messages["item_invalid"],
                    code="item_invalid",
                    params={"nth": index + 1},
                ) from error

    def run_validators(self, value: Any) -> None:
        super().run_validators(value)
        if value is None:
            return
        for index, item in enumerate(value):
            try:
                self.range_field.run_validators(item)
            except exceptions.ValidationError as error:
                raise prefix_validation_error(
                    error,
                    prefix=self.error_messages["item_invalid"],
                    code="item_invalid",
                    params={"nth": index + 1},
                ) from error

    def formfield(self, **kwargs: Any) -> Any:
        kwargs.setdefault("form_class", self.form_field)
        return super().formfield(**kwargs)

    def deconstruct(self) -> tuple[str | None, str, list[Any], dict[str, Any]]:
        name, path, args, kwargs = super().deconstruct()
        if path.startswith("django_postgres_multirange.fields."):
            path = path.replace(
                "django_postgres_multirange.fields.", "django_postgres_multirange.", 1
            )
        return name, path, args, kwargs


class ContinuousMultiRangeField(MultiRangeField):
    """Multirange over a continuous subtype, with ``default_bounds`` support."""

    def __init__(
        self, *args: Any, default_bounds: str = CANONICAL_RANGE_BOUNDS, **kwargs: Any
    ) -> None:
        if default_bounds not in ("[)", "(]", "()", "[]"):
            raise ValueError("default_bounds must be one of '[)', '(]', '()', or '[]'.")
        self.default_bounds = default_bounds
        super().__init__(*args, **kwargs)

    def _make_range_field(self) -> RangeField:
        return self.range_field_class(default_bounds=self.default_bounds)

    def formfield(self, **kwargs: Any) -> Any:
        kwargs.setdefault("default_bounds", self.default_bounds)
        return super().formfield(**kwargs)

    def deconstruct(self) -> tuple[str | None, str, list[Any], dict[str, Any]]:
        name, path, args, kwargs = super().deconstruct()
        if self.default_bounds and self.default_bounds != CANONICAL_RANGE_BOUNDS:
            kwargs["default_bounds"] = self.default_bounds
        return name, path, args, kwargs


class IntegerMultiRangeField(MultiRangeField):
    range_field_class = IntegerRangeField
    form_field = forms.IntegerMultiRangeField

    def db_type(self, connection: BaseDatabaseWrapper) -> str:
        return "int4multirange"


class BigIntegerMultiRangeField(MultiRangeField):
    range_field_class = BigIntegerRangeField
    form_field = forms.IntegerMultiRangeField

    def db_type(self, connection: BaseDatabaseWrapper) -> str:
        return "int8multirange"


class DecimalMultiRangeField(ContinuousMultiRangeField):
    range_field_class = DecimalRangeField
    form_field = forms.DecimalMultiRangeField

    def db_type(self, connection: BaseDatabaseWrapper) -> str:
        return "nummultirange"


class DateTimeMultiRangeField(ContinuousMultiRangeField):
    range_field_class = DateTimeRangeField
    form_field = forms.DateTimeMultiRangeField

    def db_type(self, connection: BaseDatabaseWrapper) -> str:
        return "tstzmultirange"


class DateMultiRangeField(MultiRangeField):
    range_field_class = DateRangeField
    form_field = forms.DateMultiRangeField

    def db_type(self, connection: BaseDatabaseWrapper) -> str:
        return "datemultirange"


class MultiRangeContains(lookups.DataContains):
    def get_prep_lookup(self) -> Any:
        rhs = self.rhs
        if hasattr(rhs, "resolve_expression"):
            return rhs
        # A single Range is stored as a one-element multirange so the
        # parameter is dumped as `{[3,8)}` rather than `[3,8)`.
        if isinstance(rhs, (list, tuple, Range, Multirange)):
            return self.lhs.output_field.get_prep_value(rhs)
        return Cast(rhs, self.lhs.output_field.base_field)


MultiRangeField.register_lookup(MultiRangeContains)
MultiRangeField.register_lookup(lookups.ContainedBy)
MultiRangeField.register_lookup(lookups.Overlap)


class DateTimeMultiRangeContains(PostgresOperatorLookup):
    """Containment lookup that casts scalar date/datetime RHS values."""

    lookup_name = "contains"
    postgres_operator = RangeOperators.CONTAINS
    rhs: Any

    def get_prep_lookup(self) -> Any:
        rhs = self.rhs
        if hasattr(rhs, "resolve_expression"):
            return rhs
        if isinstance(rhs, (list, tuple, Range, Multirange)):
            return self.lhs.output_field.get_prep_value(rhs)
        return super().get_prep_lookup()

    def process_rhs(
        self, compiler: SQLCompiler, connection: BaseDatabaseWrapper
    ) -> tuple[str, Any]:
        if isinstance(self.rhs, datetime.date):
            value = models.Value(self.rhs)
            self.rhs = value.resolve_expression(compiler.query)
        return super().process_rhs(compiler, connection)

    def as_postgresql(
        self, compiler: SQLCompiler, connection: BaseDatabaseWrapper
    ) -> tuple[str, Any]:
        sql, params = super().as_postgresql(compiler, connection)
        cast_sql = ""
        if (
            isinstance(self.rhs, models.Expression)
            and self.rhs._output_field_or_none
            and not isinstance(self.rhs._output_field_or_none, self.lhs.output_field.__class__)
            and not isinstance(
                self.rhs._output_field_or_none,
                self.lhs.output_field.range_field.__class__,
            )
        ):
            cast_internal_type = self.lhs.output_field.base_field.get_internal_type()
            cast_sql = f"::{connection.data_types.get(cast_internal_type)}"
        return f"{sql}{cast_sql}", params


DateMultiRangeField.register_lookup(DateTimeMultiRangeContains)
DateTimeMultiRangeField.register_lookup(DateTimeMultiRangeContains)


@MultiRangeField.register_lookup
class FullyLessThan(PostgresOperatorLookup):
    lookup_name = "fully_lt"
    postgres_operator = RangeOperators.FULLY_LT


@MultiRangeField.register_lookup
class FullyGreaterThan(PostgresOperatorLookup):
    lookup_name = "fully_gt"
    postgres_operator = RangeOperators.FULLY_GT


@MultiRangeField.register_lookup
class NotLessThan(PostgresOperatorLookup):
    lookup_name = "not_lt"
    postgres_operator = RangeOperators.NOT_LT


@MultiRangeField.register_lookup
class NotGreaterThan(PostgresOperatorLookup):
    lookup_name = "not_gt"
    postgres_operator = RangeOperators.NOT_GT


@MultiRangeField.register_lookup
class AdjacentToLookup(PostgresOperatorLookup):
    lookup_name = "adjacent_to"
    postgres_operator = RangeOperators.ADJACENT_TO


@MultiRangeField.register_lookup
class MultiRangeStartsWith(models.Transform):
    lookup_name = "startswith"
    function = "lower"

    @property
    def output_field(self) -> models.Field:
        return self.lhs.output_field.base_field


@MultiRangeField.register_lookup
class MultiRangeEndsWith(models.Transform):
    lookup_name = "endswith"
    function = "upper"

    @property
    def output_field(self) -> models.Field:
        return self.lhs.output_field.base_field


@MultiRangeField.register_lookup
class IsEmpty(models.Transform):
    lookup_name = "isempty"
    function = "isempty"
    output_field = models.BooleanField()


@MultiRangeField.register_lookup
class LowerInclusive(models.Transform):
    lookup_name = "lower_inc"
    function = "LOWER_INC"
    output_field = models.BooleanField()


@MultiRangeField.register_lookup
class LowerInfinite(models.Transform):
    lookup_name = "lower_inf"
    function = "LOWER_INF"
    output_field = models.BooleanField()


@MultiRangeField.register_lookup
class UpperInclusive(models.Transform):
    lookup_name = "upper_inc"
    function = "UPPER_INC"
    output_field = models.BooleanField()


@MultiRangeField.register_lookup
class UpperInfinite(models.Transform):
    lookup_name = "upper_inf"
    function = "UPPER_INF"
    output_field = models.BooleanField()


@MultiRangeField.register_lookup
class RangeMerge(models.Transform):
    """Smallest single range that covers the entire multirange."""

    lookup_name = "range_merge"
    function = "range_merge"

    @property
    def output_field(self) -> RangeField:
        return self.lhs.output_field.range_field


@MultiRangeField.register_lookup
class MultiRangeLen(models.Transform):
    lookup_name = "len"
    output_field = models.IntegerField()

    def as_sql(self, compiler: SQLCompiler, connection: BaseDatabaseWrapper) -> tuple[str, Any]:
        lhs, params = compiler.compile(self.lhs)
        return (
            f"CASE WHEN {lhs} IS NULL THEN NULL ELSE (SELECT COUNT(*) FROM unnest({lhs})) END"
        ), params * 2
