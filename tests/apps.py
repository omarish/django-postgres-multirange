from django.apps import AppConfig


class TestsConfig(AppConfig):
    name = "tests"
    label = "postgres_multirange_tests"
    default_auto_field = "django.db.models.BigAutoField"
