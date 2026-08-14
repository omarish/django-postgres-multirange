import datetime
from decimal import Decimal

from django.core import exceptions
from django.db.backends.postgresql.psycopg_any import DateRange, NumericRange
from django.test import SimpleTestCase

from django_postgres_multirange import forms
from django_postgres_multirange.fields import (
    DateTimeMultiRangeField,
    DecimalMultiRangeField,
    IntegerMultiRangeField,
)
from django_postgres_multirange.utils import Multirange


class FormFieldTests(SimpleTestCase):
    def test_valid_integer_json(self):
        field = forms.IntegerMultiRangeField()
        value = field.clean("[[1, 2], [10, 20]]")
        self.assertEqual(value, Multirange([NumericRange(1, 2), NumericRange(10, 20)]))

    def test_valid_integer_list(self):
        field = forms.IntegerMultiRangeField()
        value = field.clean([["1", "2"], ["10", "20"]])
        self.assertEqual(value, Multirange([NumericRange(1, 2), NumericRange(10, 20)]))

    def test_valid_multirange_passthrough(self):
        field = forms.IntegerMultiRangeField()
        original = Multirange([NumericRange(1, 2)])
        self.assertEqual(field.clean(original), original)

    def test_valid_single_range(self):
        field = forms.IntegerMultiRangeField()
        self.assertEqual(field.clean(NumericRange(1, 2)), Multirange([NumericRange(1, 2)]))

    def test_empty_not_required(self):
        field = forms.IntegerMultiRangeField(required=False)
        self.assertIsNone(field.clean(""))
        self.assertEqual(field.clean("[]"), Multirange())

    def test_invalid_json(self):
        field = forms.IntegerMultiRangeField()
        with self.assertRaises(exceptions.ValidationError) as cm:
            field.clean("not-json")
        self.assertEqual(cm.exception.code, "invalid")

    def test_invalid_item(self):
        field = forms.IntegerMultiRangeField()
        with self.assertRaises(exceptions.ValidationError) as cm:
            field.clean([["a", "2"]])
        self.assertTrue(cm.exception.messages)

    def test_bound_ordering(self):
        field = forms.IntegerMultiRangeField()
        with self.assertRaises(exceptions.ValidationError) as cm:
            field.clean([["10", "2"]])
        self.assertIn("start of the range", cm.exception.messages[0])

    def test_decimal(self):
        field = forms.DecimalMultiRangeField()
        value = field.clean([["1.25", "2.5"]])
        self.assertEqual(
            value,
            Multirange([NumericRange(Decimal("1.25"), Decimal("2.5"))]),
        )

    def test_date(self):
        field = forms.DateMultiRangeField()
        value = field.clean([["2014-01-01", "2014-02-02"]])
        self.assertEqual(
            value,
            Multirange([DateRange(datetime.date(2014, 1, 1), datetime.date(2014, 2, 2))]),
        )

    def test_prepare_value(self):
        field = forms.IntegerMultiRangeField()
        prepared = field.prepare_value(Multirange([NumericRange(1, 2)]))
        self.assertEqual(prepared, "[[1, 2]]")

    def test_has_changed(self):
        field = forms.IntegerMultiRangeField()
        self.assertFalse(field.has_changed([[1, 2]], "[[1, 2]]"))
        self.assertTrue(field.has_changed([[1, 2]], "[[1, 3]]"))
        self.assertFalse(field.has_changed(None, ""))

    def test_model_field_formfield(self):
        form_field = IntegerMultiRangeField().formfield()
        self.assertIsInstance(form_field, forms.IntegerMultiRangeField)

    def test_model_field_formfield_default_bounds(self):
        form_field = DateTimeMultiRangeField(default_bounds="[]").formfield()
        self.assertIsInstance(form_field, forms.DateTimeMultiRangeField)
        self.assertEqual(form_field.base_field.range_kwargs, {"bounds": "[]"})

    def test_decimal_model_field_formfield_default_bounds(self):
        form_field = DecimalMultiRangeField(default_bounds="()").formfield()
        self.assertEqual(form_field.base_field.range_kwargs, {"bounds": "()"})
