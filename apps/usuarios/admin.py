"""Registro del modelo Usuario en el panel de administración (/administracion/)."""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import DatosEmpresa, Usuario


@admin.register(Usuario)
class UsuarioAdmin(UserAdmin):
    # Columnas del listado
    list_display = ["username", "first_name", "last_name", "email", "rol", "is_active"]
    list_filter = ["rol", "is_active"]
    search_fields = ["username", "first_name", "last_name", "email"]

    # Se agregan los campos de la óptica al formulario de edición
    fieldsets = UserAdmin.fieldsets + (
        ("Datos de la óptica", {"fields": ["rol", "telefono", "domicilio", "tipo_cliente"]}),
    )


@admin.register(DatosEmpresa)
class DatosEmpresaAdmin(admin.ModelAdmin):
    # Empresas sin convenio: datos para la factura y la cuenta del encargado
    list_display = ["razon_social", "rut", "usuario", "cargo"]
    search_fields = ["razon_social", "rut", "usuario__username"]
