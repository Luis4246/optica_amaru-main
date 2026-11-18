from django.contrib import admin
from .models import Convenio

# Register your models here.

@admin.register(Convenio)
class ConvenioAdmin(admin.ModelAdmin):
    list_display = ["empresa","codigo","vigente_hasta"]
    search_fields = ["empresa","codigo"]
    list_filter = ["vigente_hasta"]