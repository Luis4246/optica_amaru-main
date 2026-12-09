from django.contrib import admin

from .models import HistorialPedido, LineaPedido, Pedido


class LineaPedidoEnLinea(admin.TabularInline):
    model = LineaPedido
    extra = 0


class HistorialPedidoEnLinea(admin.TabularInline):
    model = HistorialPedido
    extra = 0
    readonly_fields = ["fecha"]


@admin.register(Pedido)
class PedidoAdmin(admin.ModelAdmin):
    list_display = ["__str__", "tipo_cliente", "estado", "total", "aceptado_en"]
    list_filter = ["estado", "tipo_cliente", "convenio"]
    search_fields = ["cliente__username", "invitado__rut", "boleta"]
    inlines = [LineaPedidoEnLinea, HistorialPedidoEnLinea]
