"""Cuentas para transferencias en el admin de Django."""

from django.contrib import admin

from .models import DatosTransferencia


@admin.register(DatosTransferencia)
class DatosTransferenciaAdmin(admin.ModelAdmin):
    list_display = ("__str__", "titular", "activa", "actualizado_en")
    list_filter = ("activa",)
