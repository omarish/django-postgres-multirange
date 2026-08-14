import datetime

from django.db.backends.postgresql.psycopg_any import (
    DateRange,
    DateTimeTZRange,
    NumericRange,
)
from django.test import TestCase
from django.utils import timezone

from django_postgres_multirange.utils import Multirange
from tests.models import MultiRangesModel


class QueryingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.objs = MultiRangesModel.objects.bulk_create(
            [
                MultiRangesModel(ints=Multirange([NumericRange(0, 10)])),
                MultiRangesModel(ints=Multirange([NumericRange(5, 15)])),
                MultiRangesModel(ints=Multirange([NumericRange(None, 0)])),
                MultiRangesModel(ints=Multirange()),
                MultiRangesModel(ints=None),
                MultiRangesModel(ints=Multirange([NumericRange(0, 5), NumericRange(20, 30)])),
            ]
        )

    def test_exact(self):
        self.assertSequenceEqual(
            MultiRangesModel.objects.filter(ints__exact=Multirange([NumericRange(0, 10)])),
            [self.objs[0]],
        )

    def test_exact_list_of_pairs(self):
        self.assertSequenceEqual(
            MultiRangesModel.objects.filter(ints=[(0, 10)]),
            [self.objs[0]],
        )

    def test_isnull(self):
        self.assertSequenceEqual(
            MultiRangesModel.objects.filter(ints__isnull=True),
            [self.objs[4]],
        )

    def test_isempty(self):
        self.assertSequenceEqual(
            MultiRangesModel.objects.filter(ints__isempty=True),
            [self.objs[3]],
        )

    def test_contains_element(self):
        self.assertSequenceEqual(
            MultiRangesModel.objects.filter(ints__contains=8),
            [self.objs[0], self.objs[1]],
        )

    def test_contains_range(self):
        self.assertSequenceEqual(
            MultiRangesModel.objects.filter(ints__contains=NumericRange(3, 8)),
            [self.objs[0]],
        )

    def test_contains_range_pair(self):
        self.assertSequenceEqual(
            MultiRangesModel.objects.filter(ints__contains=(3, 8)),
            [self.objs[0]],
        )

    def test_contains_multirange(self):
        self.assertSequenceEqual(
            MultiRangesModel.objects.filter(
                ints__contains=Multirange([NumericRange(0, 4), NumericRange(21, 25)])
            ),
            [self.objs[5]],
        )

    def test_contains_list_of_pairs(self):
        self.assertSequenceEqual(
            MultiRangesModel.objects.filter(ints__contains=[(0, 4), (21, 25)]),
            [self.objs[5]],
        )

    def test_contained_by(self):
        self.assertSequenceEqual(
            MultiRangesModel.objects.filter(ints__contained_by=NumericRange(0, 20)),
            [self.objs[0], self.objs[1], self.objs[3]],
        )

    def test_overlap(self):
        self.assertSequenceEqual(
            MultiRangesModel.objects.filter(ints__overlap=NumericRange(3, 8)),
            [self.objs[0], self.objs[1], self.objs[5]],
        )

    def test_fully_lt(self):
        self.assertSequenceEqual(
            MultiRangesModel.objects.filter(ints__fully_lt=NumericRange(5, 10)),
            [self.objs[2]],
        )

    def test_fully_gt(self):
        self.assertSequenceEqual(
            MultiRangesModel.objects.filter(ints__fully_gt=NumericRange(-10, -5)),
            [self.objs[0], self.objs[1], self.objs[5]],
        )

    def test_not_lt(self):
        self.assertSequenceEqual(
            MultiRangesModel.objects.filter(ints__not_lt=NumericRange(5, 10)),
            [self.objs[1]],
        )

    def test_not_gt(self):
        self.assertSequenceEqual(
            MultiRangesModel.objects.filter(ints__not_gt=NumericRange(5, 10)),
            [self.objs[0], self.objs[2]],
        )

    def test_adjacent_to(self):
        self.assertSequenceEqual(
            MultiRangesModel.objects.filter(ints__adjacent_to=NumericRange(0, 5)),
            [self.objs[1], self.objs[2]],
        )

    def test_startswith(self):
        self.assertSequenceEqual(
            MultiRangesModel.objects.filter(ints__startswith=0),
            [self.objs[0], self.objs[5]],
        )

    def test_endswith(self):
        self.assertSequenceEqual(
            MultiRangesModel.objects.filter(ints__endswith=0),
            [self.objs[2]],
        )

    def test_startswith_chaining(self):
        self.assertSequenceEqual(
            MultiRangesModel.objects.filter(ints__startswith__gte=0),
            [self.objs[0], self.objs[1], self.objs[5]],
        )

    def test_len(self):
        self.assertSequenceEqual(
            MultiRangesModel.objects.filter(ints__len=2),
            [self.objs[5]],
        )
        self.assertSequenceEqual(
            MultiRangesModel.objects.filter(ints__len=0),
            [self.objs[3]],
        )

    def test_range_merge(self):
        self.assertSequenceEqual(
            MultiRangesModel.objects.filter(ints__range_merge=NumericRange(0, 30)),
            [self.objs[5]],
        )

    def test_range_merge_contains(self):
        self.assertSequenceEqual(
            MultiRangesModel.objects.filter(ints__range_merge__contains=25),
            [self.objs[5]],
        )


class BoundTypeTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.decimals = MultiRangesModel.objects.bulk_create(
            [
                MultiRangesModel(decimals=Multirange([NumericRange(None, 10)])),
                MultiRangesModel(decimals=Multirange([NumericRange(10, None)])),
                MultiRangesModel(decimals=Multirange([NumericRange(5, 15)])),
                MultiRangesModel(decimals=Multirange([NumericRange(5, 15, "(]")])),
            ]
        )

    def test_bound_lookups(self):
        tests = [
            ("lower_inc", True, [self.decimals[1], self.decimals[2]]),
            ("lower_inc", False, [self.decimals[0], self.decimals[3]]),
            ("lower_inf", True, [self.decimals[0]]),
            ("lower_inf", False, [self.decimals[1], self.decimals[2], self.decimals[3]]),
            ("upper_inc", True, [self.decimals[3]]),
            ("upper_inc", False, [self.decimals[0], self.decimals[1], self.decimals[2]]),
            ("upper_inf", True, [self.decimals[1]]),
            ("upper_inf", False, [self.decimals[0], self.decimals[2], self.decimals[3]]),
        ]
        for lookup, filter_arg, expected in tests:
            with self.subTest(lookup=lookup, filter_arg=filter_arg):
                self.assertSequenceEqual(
                    MultiRangesModel.objects.filter(**{f"decimals__{lookup}": filter_arg}),
                    expected,
                )


class DateTimeContainsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.dates = [
            datetime.date(2016, 1, 1),
            datetime.date(2016, 1, 2),
            datetime.date(2016, 1, 3),
            datetime.date(2016, 1, 4),
        ]
        cls.timestamps = [
            datetime.datetime(2016, 1, 1),
            datetime.datetime(2016, 1, 2, 1),
            datetime.datetime(2016, 1, 2, 12),
            datetime.datetime(2016, 1, 3),
        ]
        cls.aware = [timezone.make_aware(ts) for ts in cls.timestamps]
        cls.obj = MultiRangesModel.objects.create(
            dates=Multirange([DateRange(cls.dates[0], cls.dates[3])]),
            timestamps=Multirange([DateTimeTZRange(cls.aware[0], cls.aware[3])]),
        )
        cls.aware_obj = MultiRangesModel.objects.create(
            dates=Multirange([DateRange(cls.dates[0], cls.dates[3])]),
            timestamps=Multirange([DateTimeTZRange(cls.aware[0], cls.aware[3])]),
        )
        MultiRangesModel.objects.create(
            dates=Multirange([DateRange(cls.dates[3], datetime.date(2016, 2, 1))]),
            timestamps=Multirange(
                [
                    DateTimeTZRange(
                        cls.aware[3],
                        timezone.make_aware(datetime.datetime(2016, 2, 1)),
                    )
                ]
            ),
        )

    def test_date_contains_element(self):
        self.assertCountEqual(
            MultiRangesModel.objects.filter(dates__contains=self.dates[1]),
            [self.obj, self.aware_obj],
        )

    def test_date_contains_range(self):
        self.assertCountEqual(
            MultiRangesModel.objects.filter(dates__contains=(self.dates[1], self.dates[2])),
            [self.obj, self.aware_obj],
        )

    def test_datetime_contains_element(self):
        self.assertCountEqual(
            MultiRangesModel.objects.filter(timestamps__contains=self.aware[1]),
            [self.obj, self.aware_obj],
        )

    def test_datetime_contains_aware_element(self):
        self.assertCountEqual(
            MultiRangesModel.objects.filter(timestamps__contains=self.aware[1]),
            [self.obj, self.aware_obj],
        )

    def test_datetime_contains_range(self):
        self.assertCountEqual(
            MultiRangesModel.objects.filter(timestamps__contains=(self.aware[1], self.aware[2])),
            [self.obj, self.aware_obj],
        )
