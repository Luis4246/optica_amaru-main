"""Datos de contacto en el admin de Django (un solo registro)."""

from django.contrib import admin

from .models import DatosContacto


@admin.register(DatosContacto)
class DatosContactoAdmin(admin.ModelAdmin):
    list_display = ("__str__", "whatsapp", "direccion", "actualizado_en")

    # No se agrega un segundo registro: solo se edita el que existe
    def has_add_permission(self, request):
        return not DatosContacto.objects.exists()
