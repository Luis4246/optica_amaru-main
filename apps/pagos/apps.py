"""App de pagos: cuenta de la óptica para la seña del 50 %."""

from django.apps import AppConfig


class PagosConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.pagos"
    verbose_name = "Pagos"
