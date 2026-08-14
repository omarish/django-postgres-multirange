from django.db import models

from django_postgres_multirange.fields import (
    BigIntegerMultiRangeField,
    DateMultiRangeField,
    DateTimeMultiRangeField,
    DecimalMultiRangeField,
    IntegerMultiRangeField,
)


class MultiRangesModel(models.Model):
    ints = IntegerMultiRangeField(blank=True, null=True)
    bigints = BigIntegerMultiRangeField(blank=True, null=True)
    decimals = DecimalMultiRangeField(blank=True, null=True)
    timestamps = DateTimeMultiRangeField(blank=True, null=True)
    timestamps_closed_bounds = DateTimeMultiRangeField(blank=True, null=True, default_bounds="[]")
    dates = DateMultiRangeField(blank=True, null=True)

    class Meta:
        app_label = "postgres_multirange_tests"
