# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] - 2026-08-14

### Added

- Model fields for the five built-in PostgreSQL multirange types Django already exposes as ranges: `IntegerMultiRangeField`, `BigIntegerMultiRangeField`, `DecimalMultiRangeField`, `DateTimeMultiRangeField`, and `DateMultiRangeField`.
- Range-style lookups (`contains`, `contained_by`, `overlap`, `fully_lt`, `fully_gt`, `not_lt`, `not_gt`, `adjacent_to`, bound tests, `isempty`, `startswith`, `endswith`) plus `range_merge` and `len`.
- Form fields that edit a multirange as a JSON list of ranges.
- Serialization compatible with Django's range field JSON format, applied per range.
- `default_bounds` on continuous fields, matching Django's `DecimalRangeField` and `DateTimeRangeField`.
- Inline type annotations and a PEP 561 `py.typed` marker.

[0.1.0]: https://github.com/omarish/django-postgres-multirange/releases/tag/v0.1.0
