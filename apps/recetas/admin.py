from django.contrib import admin

from .models import Beneficiario, Cita, ClienteInvitado, HoraBloqueada, Operativo, Receta


@admin.register(Cita)
class CitaAdmin(admin.ModelAdmin):
    list_display = ["__str__", "titular", "estado"]
    list_filter = ["estado", "dia"]
    search_fields = ["titular__username", "para", "para_rut"]


admin.site.register(HoraBloqueada)
admin.site.register(Operativo)


@admin.register(ClienteInvitado)
class ClienteInvitadoAdmin(admin.ModelAdmin):
    list_display = ["__str__", "correo", "telefono", "creado_en"]
    search_fields = ["nombres", "apellidos", "rut", "correo"]


@admin.register(Beneficiario)
class BeneficiarioAdmin(admin.ModelAdmin):
    list_display = ["nombre", "rut", "parentesco", "titular"]
    list_filter = ["parentesco"]
    search_fields = ["nombre", "rut", "titular__username"]


@admin.register(Receta)
class RecetaAdmin(admin.ModelAdmin):
    list_display = ["__str__", "titular", "fecha_emision", "estado", "subida_en"]
    list_filter = ["estado"]
    search_fields = ["titular__username", "invitado__rut", "beneficiario__nombre", "beneficiario__rut"]
    readonly_fields = ["subida_en"]
