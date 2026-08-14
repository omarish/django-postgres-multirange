import datetime
import json
from decimal import Decimal

from django.core import serializers
from django.db import connection
from django.db.backends.postgresql.psycopg_any import (
    DateRange,
    DateTimeTZRange,
    NumericRange,
)
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from django_postgres_multirange.fields import (
    BigIntegerMultiRangeField,
    DateMultiRangeField,
    DateTimeMultiRangeField,
    DecimalMultiRangeField,
    IntegerMultiRangeField,
)
from django_postgres_multirange.utils import Multirange
from tests.models import MultiRangesModel


class FieldDefinitionTests(SimpleTestCase):
    def test_discrete_fields_reject_default_bounds(self):
        for field_type in (
            IntegerMultiRangeField,
            BigIntegerMultiRangeField,
            DateMultiRangeField,
        ):
            msg = f"Cannot use 'default_bounds' with {field_type.__name__}."
            with self.assertRaisesMessage(TypeError, msg):
                field_type(default_bounds="[]")

    def test_continuous_fields_default_bounds(self):
        for field_type in (DecimalMultiRangeField, DateTimeMultiRangeField):
            field = field_type(default_bounds="[]")
            self.assertEqual(field.default_bounds, "[]")

    def test_invalid_default_bounds(self):
        msg = "default_bounds must be one of '[)', '(]', '()', or '[]'."
        for invalid_bounds in [")]", ")[", "](", "])", "([", "[(", "x", "", None]:
            with self.assertRaisesMessage(ValueError, msg):
                DecimalMultiRangeField(default_bounds=invalid_bounds)

    def test_deconstruct(self):
        field = DecimalMultiRangeField()
        *_, kwargs = field.deconstruct()
        self.assertNotIn("default_bounds", kwargs)
        field = DecimalMultiRangeField(default_bounds="[]")
        name, path, args, kwargs = field.deconstruct()
        self.assertEqual(path, "django_postgres_multirange.DecimalMultiRangeField")
        self.assertEqual(kwargs["default_bounds"], "[]")

    def test_db_type(self):
        self.assertEqual(IntegerMultiRangeField().db_type(connection), "int4multirange")
        self.assertEqual(BigIntegerMultiRangeField().db_type(connection), "int8multirange")
        self.assertEqual(DecimalMultiRangeField().db_type(connection), "nummultirange")
        self.assertEqual(DateTimeMultiRangeField().db_type(connection), "tstzmultirange")
        self.assertEqual(DateMultiRangeField().db_type(connection), "datemultirange")

    def test_to_python_list_of_pairs(self):
        field = IntegerMultiRangeField()
        value = field.to_python([(0, 10), (20, 30)])
        self.assertEqual(value, Multirange([NumericRange(0, 10), NumericRange(20, 30)]))

    def test_to_python_single_range_pair(self):
        field = IntegerMultiRangeField()
        value = field.to_python([0, 10])
        self.assertEqual(value, Multirange([NumericRange(0, 10)]))

    def test_to_python_json(self):
        field = IntegerMultiRangeField()
        payload = json.dumps(
            [
                {"lower": "0", "upper": "10", "bounds": "[)"},
                {"empty": True},
            ]
        )
        value = field.to_python(payload)
        self.assertEqual(value[0], NumericRange(0, 10))
        self.assertTrue(value[1].isempty)

    def test_get_prep_value_wraps_range(self):
        field = IntegerMultiRangeField()
        self.assertEqual(
            field.get_prep_value(NumericRange(0, 10)),
            Multirange([NumericRange(0, 10)]),
        )

    def test_get_prep_value_none(self):
        self.assertIsNone(IntegerMultiRangeField().get_prep_value(None))


class ModelAttributeTests(SimpleTestCase):
    def test_model_set_on_nested_fields(self):
        field = MultiRangesModel._meta.get_field("ints")
        self.assertEqual(field.model, MultiRangesModel)
        self.assertEqual(field.range_field.model, MultiRangesModel)
        self.assertEqual(field.base_field.model, MultiRangesModel)


class SaveLoadTests(TestCase):
    def test_all_fields(self):
        now = timezone.now()
        instance = MultiRangesModel(
            ints=Multirange([NumericRange(0, 10), NumericRange(20, 30)]),
            bigints=Multirange([NumericRange(10, 20)]),
            decimals=Multirange([NumericRange(Decimal("20"), Decimal("30"))]),
            timestamps=Multirange([DateTimeTZRange(now - datetime.timedelta(hours=1), now)]),
            dates=Multirange([DateRange(now.date() - datetime.timedelta(days=1), now.date())]),
        )
        instance.save()
        loaded = MultiRangesModel.objects.get()
        self.assertEqual(instance.ints, loaded.ints)
        self.assertEqual(instance.bigints, loaded.bigints)
        self.assertEqual(instance.decimals, loaded.decimals)
        self.assertEqual(instance.timestamps, loaded.timestamps)
        self.assertEqual(instance.dates, loaded.dates)

    def test_list_of_pairs(self):
        instance = MultiRangesModel(ints=[(0, 10), (20, 30)])
        instance.save()
        loaded = MultiRangesModel.objects.get()
        self.assertEqual(
            loaded.ints,
            Multirange([NumericRange(0, 10), NumericRange(20, 30)]),
        )

    def test_single_range_pair(self):
        instance = MultiRangesModel(ints=(0, 10))
        instance.save()
        loaded = MultiRangesModel.objects.get()
        self.assertEqual(loaded.ints, Multirange([NumericRange(0, 10)]))

    def test_range_object(self):
        instance = MultiRangesModel(ints=NumericRange(0, 10))
        instance.save()
        loaded = MultiRangesModel.objects.get()
        self.assertEqual(loaded.ints, Multirange([NumericRange(0, 10)]))

    def test_postgres_normalizes_overlapping_ranges(self):
        MultiRangesModel.objects.create(ints=[(1, 10), (5, 15)])
        loaded = MultiRangesModel.objects.get()
        self.assertEqual(loaded.ints, Multirange([NumericRange(1, 15)]))

    def test_empty(self):
        MultiRangesModel.objects.create(ints=Multirange())
        loaded = MultiRangesModel.objects.get()
        self.assertEqual(loaded.ints, Multirange())
        self.assertFalse(loaded.ints)

    def test_null(self):
        MultiRangesModel.objects.create(ints=None)
        loaded = MultiRangesModel.objects.get()
        self.assertIsNone(loaded.ints)

    def test_unbounded(self):
        MultiRangesModel.objects.create(decimals=[(None, Decimal("2.2"))])
        loaded = MultiRangesModel.objects.get()
        self.assertEqual(loaded.decimals, Multirange([NumericRange(None, Decimal("2.2"))]))

    def test_default_bounds_on_continuous_field(self):
        start = timezone.now()
        end = start + datetime.timedelta(hours=1)
        MultiRangesModel.objects.create(
            timestamps=[(start, end)],
            timestamps_closed_bounds=[(start, end)],
        )
        loaded = MultiRangesModel.objects.get()
        self.assertEqual(loaded.timestamps, Multirange([DateTimeTZRange(start, end, "[)")]))
        self.assertEqual(
            loaded.timestamps_closed_bounds,
            Multirange([DateTimeTZRange(start, end, "[]")]),
        )

    def test_naive_datetimes_are_stored_as_timestamptz(self):
        start = datetime.datetime(2016, 1, 1, 12, 0, 0)
        end = datetime.datetime(2016, 1, 1, 13, 0, 0)
        MultiRangesModel.objects.create(timestamps=[(start, end)])
        loaded = MultiRangesModel.objects.get()
        self.assertEqual(
            loaded.timestamps,
            Multirange(
                [
                    DateTimeTZRange(
                        timezone.make_aware(start),
                        timezone.make_aware(end),
                        "[)",
                    )
                ]
            ),
        )

    def test_explicit_range_bounds_are_preserved(self):
        start = timezone.now()
        end = start + datetime.timedelta(hours=1)
        value = Multirange([DateTimeTZRange(start, end, "()")])
        MultiRangesModel.objects.create(timestamps_closed_bounds=value)
        loaded = MultiRangesModel.objects.get()
        self.assertEqual(loaded.timestamps_closed_bounds, value)

    def test_column_types(self):
        table = MultiRangesModel._meta.db_table
        expected = {
            "ints": "int4multirange",
            "bigints": "int8multirange",
            "decimals": "nummultirange",
            "timestamps": "tstzmultirange",
            "dates": "datemultirange",
        }
        with connection.cursor() as cursor:
            for column, db_type in expected.items():
                cursor.execute(
                    """
                    SELECT pg_catalog.format_type(a.atttypid, a.atttypmod)
                    FROM pg_attribute a
                    JOIN pg_class c ON a.attrelid = c.oid
                    JOIN pg_namespace n ON c.relnamespace = n.oid
                    WHERE c.relname = %s AND a.attname = %s AND n.nspname = 'public'
                    """,
                    [table, column],
                )
                self.assertEqual(cursor.fetchone()[0], db_type)


class SerializationTests(SimpleTestCase):
    lower_date = datetime.date(2014, 1, 1)
    upper_date = datetime.date(2014, 2, 2)
    lower_dt = datetime.datetime(2014, 1, 1, 0, 0, 0, tzinfo=datetime.timezone.utc)
    upper_dt = datetime.datetime(2014, 2, 2, 12, 12, 12, tzinfo=datetime.timezone.utc)

    def test_round_trip(self):
        instance = MultiRangesModel(
            ints=Multirange([NumericRange(0, 10), NumericRange(20, 30)]),
            decimals=Multirange([NumericRange(empty=True)]),
            timestamps=Multirange([DateTimeTZRange(self.lower_dt, self.upper_dt)]),
            dates=Multirange([DateRange(self.lower_date, self.upper_date)]),
        )
        data = serializers.serialize("json", [instance])
        loaded = list(serializers.deserialize("json", data))[0].object
        self.assertEqual(loaded.ints, instance.ints)
        self.assertTrue(loaded.decimals[0].isempty)
        self.assertEqual(loaded.timestamps, instance.timestamps)
        self.assertEqual(loaded.dates, instance.dates)

    def test_serialize_null(self):
        instance = MultiRangesModel(ints=None)
        data = serializers.serialize("json", [instance])
        loaded = list(serializers.deserialize("json", data))[0].object
        self.assertIsNone(loaded.ints)

    def test_serialize_unbounded(self):
        instance = MultiRangesModel(ints=Multirange([NumericRange(None, 10)]))
        data = serializers.serialize("json", [instance])
        loaded = list(serializers.deserialize("json", data))[0].object
        self.assertEqual(loaded.ints, instance.ints)


class ValidationTests(SimpleTestCase):
    def test_null_allowed(self):
        field = IntegerMultiRangeField(null=True, blank=True)
        self.assertIsNone(field.clean(None, None))

    def test_empty_multirange_is_valid(self):
        field = IntegerMultiRangeField()
        self.assertEqual(field.clean(Multirange(), None), Multirange())
