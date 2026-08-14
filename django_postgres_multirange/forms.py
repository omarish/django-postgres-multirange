from __future__ import annotations

import json
from typing import Any, ClassVar

from django import forms
from django.contrib.postgres import forms as pg_forms
from django.contrib.postgres.utils import prefix_validation_error
from django.core.exceptions import ValidationError
from django.db.backends.postgresql.psycopg_any import Range
from django.utils.translation import gettext_lazy as _

from .utils import Multirange, is_range_value

__all__ = [
    "BaseMultiRangeField",
    "IntegerMultiRangeField",
    "DecimalMultiRangeField",
    "DateTimeMultiRangeField",
    "DateMultiRangeField",
]


class BaseMultiRangeField(forms.Field):
    """A form field that edits a PostgreSQL multirange as a JSON list of ranges.

    Accepted input:

    * a :class:`~psycopg.types.multirange.Multirange`
    * a list of :class:`~psycopg.types.range.Range` objects or ``[lower, upper]``
      pairs (the same shape Django's range form fields accept)
    * a JSON string of that list (what the default ``Textarea`` submits)
    """

    widget = forms.Textarea
    default_error_messages = {
        "invalid": _("Enter a list of valid ranges."),
        "item_invalid": _("Range %(nth)s did not validate:"),
    }
    range_form_class: ClassVar[type[pg_forms.BaseRangeField]]

    def __init__(self, **kwargs: Any) -> None:
        range_kwargs: dict[str, Any] = {}
        if default_bounds := kwargs.pop("default_bounds", None):
            range_kwargs["default_bounds"] = default_bounds
        self.base_field = self.range_form_class(**range_kwargs)
        kwargs.setdefault("required", False)
        super().__init__(**kwargs)

    def prepare_value(self, value: Any) -> Any:
        if value is None:
            return ""
        if isinstance(value, str):
            return value
        if isinstance(value, (Multirange, list, tuple)):
            prepared = [self.base_field.prepare_value(item) for item in value]
            return json.dumps(prepared)
        if is_range_value(value):
            return json.dumps([self.base_field.prepare_value(value)])
        return value

    def to_python(self, value: Any) -> Multirange[Any] | None:
        if value in self.empty_values:
            return None
        if isinstance(value, Multirange):
            return value
        if isinstance(value, Range) or is_range_value(value):
            value = [value]
        elif isinstance(value, str):
            try:
                value = json.loads(value)
            except json.JSONDecodeError as exc:
                raise ValidationError(
                    self.error_messages["invalid"],
                    code="invalid",
                ) from exc
        if not isinstance(value, (list, tuple)):
            raise ValidationError(self.error_messages["invalid"], code="invalid")

        ranges = []
        errors = []
        for index, item in enumerate(value):
            try:
                ranges.append(self._clean_range(item))
            except ValidationError as error:
                errors.append(
                    prefix_validation_error(
                        error,
                        prefix=self.error_messages["item_invalid"],
                        code="item_invalid",
                        params={"nth": index + 1},
                    )
                )
        if errors:
            raise ValidationError(errors)
        return Multirange(ranges)

    def _clean_range(self, value: Any) -> Any:
        if isinstance(value, Range):
            return value
        if isinstance(value, dict):
            # Serializer / JSON object form used by the model field.
            lower = value.get("lower")
            upper = value.get("upper")
            if value.get("empty"):
                return self.base_field.range_type(empty=True)
            bounds = value.get("bounds")
            kwargs = {"bounds": bounds} if bounds else getattr(self.base_field, "range_kwargs", {})
            return self.base_field.range_type(lower, upper, **kwargs)
        return self.base_field.clean(value)

    def has_changed(self, initial: Any, data: Any) -> bool:
        try:
            data = self.to_python(data)
        except ValidationError:
            return True
        try:
            initial = self.to_python(initial)
        except ValidationError:
            return True
        if initial in self.empty_values and data in self.empty_values:
            return False
        return initial != data


class IntegerMultiRangeField(BaseMultiRangeField):
    default_error_messages = {
        **BaseMultiRangeField.default_error_messages,
        "invalid": _("Enter a list of integer ranges."),
    }
    range_form_class = pg_forms.IntegerRangeField


class DecimalMultiRangeField(BaseMultiRangeField):
    default_error_messages = {
        **BaseMultiRangeField.default_error_messages,
        "invalid": _("Enter a list of numeric ranges."),
    }
    range_form_class = pg_forms.DecimalRangeField


class DateTimeMultiRangeField(BaseMultiRangeField):
    default_error_messages = {
        **BaseMultiRangeField.default_error_messages,
        "invalid": _("Enter a list of date/time ranges."),
    }
    range_form_class = pg_forms.DateTimeRangeField


class DateMultiRangeField(BaseMultiRangeField):
    default_error_messages = {
        **BaseMultiRangeField.default_error_messages,
        "invalid": _("Enter a list of date ranges."),
    }
    range_form_class = pg_forms.DateRangeField
