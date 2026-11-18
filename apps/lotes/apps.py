from django.apps import AppConfig


class LotesConfig(AppConfig):
    """Lotes de pedidos por autorizar y autorizaciones de descuento (HU28, HU37)."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.lotes"
