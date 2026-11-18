"""Registro de los modelos del catálogo en el panel de administración."""

from django.contrib import admin

from .forms import ArmazonVarianteForm
from .models import Armazon, ArmazonVariante


class ArmazonVarianteEnLinea(admin.TabularInline):
    """Colores y tallas dentro de la ficha del armazón."""

    model = ArmazonVariante
    form = ArmazonVarianteForm
    extra = 1


@admin.register(Armazon)
class ArmazonAdmin(admin.ModelAdmin):
    list_display = ["modelo", "tipo_uso", "precio", "activo"]
    list_filter = ["tipo_uso", "activo"]
    search_fields = ["modelo"]
    inlines = [ArmazonVarianteEnLinea]
