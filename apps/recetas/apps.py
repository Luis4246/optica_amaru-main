from django.apps import AppConfig


class RecetasConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.recetas"
    verbose_name = "Recetas"

    def ready(self):
        from . import senales  # noqa: F401  (borrar la cuenta borra sus recetas)
