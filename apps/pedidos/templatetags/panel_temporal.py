"""Contadores del panel del personal (TEMPORAL).

Uso en una plantilla:
    {% load panel_temporal %}
    {% pendientes_personal as pendientes %}
    {{ pendientes.por_atender }} pedidos por atender

Se hizo como etiqueta para no tocar las vistas de inicio (apps/usuarios).
También: pedidos_en_curso (Inicio del cliente) y resumen_gerencia
(números del panel de gerencia).
PENDIENTE (backend · Jorge): calcularlos en inicio_trabajador e
inicio_gerencia con el ORM y borrar este archivo.
"""

from django import template
from django.contrib.auth import get_user_model

from apps.catalogo.models import Armazon
from apps.pedidos import temporal
from apps.recetas.models import Receta

register = template.Library()


@register.simple_tag
def senas_pendientes(usuario):
    """Pedidos del cliente que esperan la seña del 50 % (aviso en Inicio y en el menú)."""
    if not usuario.is_authenticated:
        return 0
    return temporal.senas_pendientes(usuario.username)


@register.simple_tag
def pendientes_personal():
    datos = temporal.leer()
    pedidos = datos["pedidos"]
    return {
        "por_atender": sum(1 for p in pedidos if p["estado"] in ("recibido", "en_laboratorio")),
        "listos": sum(1 for p in pedidos if p["estado"] == "listo"),
        "sin_lote": sum(1 for p in pedidos if p["estado"] == "por_autorizar" and not p.get("lote")),
        "recetas": Receta.objects.filter(estado="por_revisar").count(),      # HU06: ya es un modelo
        "lotes_por_revisar": sum(1 for l in datos["lotes"] if l["estado"] == "por_revisar"),
        "lotes_por_responder": sum(1 for l in datos["lotes"] if l["estado"] == "enviado"),
        # Pago 50/50: pedidos con algo por cobrar y cuánto (particular y sin convenio)
        "por_cobrar": temporal.por_cobrar(temporal.todos_los_pedidos(datos)),
        # Garantías: reclamos que aún no se resuelven (HU17, HU38)
        "garantias": sum(1 for g in datos.get("garantias", []) if g["estado"] not in ("resuelta", "rechazada")),
    }


@register.simple_tag
def pedidos_en_curso(usuario):
    """
    Pedidos del cliente que aún no termina (Inicio del cliente, HU13).
    Devuelve {"ultimo": el más reciente, "otros": cuántos más hay}.
    Uso: {% pedidos_en_curso user as en_curso %}
    """
    if not usuario.is_authenticated:
        return {"ultimo": None, "otros": 0}
    activos = [p for p in temporal.pedidos_del_cliente(usuario.username)
               if p["estado"] not in ("retirado", "cancelado")]
    return {"ultimo": activos[0] if activos else None, "otros": max(len(activos) - 1, 0)}


@register.simple_tag
def resumen_gerencia():
    """Números del panel de gerencia: personal activo, armazones y sin stock."""
    armazones = list(Armazon.objects.filter(activo=True).prefetch_related("variantes"))
    return {
        "personal_activo": get_user_model().objects.exclude(rol="cliente").filter(is_active=True).count(),
        "armazones_visibles": len(armazones),
        "armazones_sin_stock": sum(1 for a in armazones if not a.tiene_stock()),
    }


@register.simple_tag(takes_context=True)
def notificaciones_nuevas(context):
    """Cuántos avisos nuevos tiene el cliente (la campana del Inicio, HU19)."""
    from apps.pedidos.views_actividad import contar_nuevas
    return contar_nuevas(context["request"])


@register.simple_tag
def citas_de_hoy():
    """Citas agendadas para hoy (contador de la agenda del personal, HU07)."""
    from django.utils import timezone
    hoy = timezone.localdate().isoformat()
    return sum(1 for c in temporal.leer().get("citas", []) if c["dia"] == hoy and c["estado"] == "agendada")


@register.simple_tag
def proxima_cita(usuario):
    """La próxima cita agendada del cliente, con su día en texto (tarjeta "Agendar hora" del Inicio)."""
    from django.utils import timezone
    from apps.pedidos.views_citas import con_textos
    hoy = timezone.localdate().isoformat()
    mias = sorted((c for c in temporal.leer().get("citas", [])
                   if c["cliente"]["rut"] == usuario.username and c["estado"] == "agendada" and c["dia"] >= hoy),
                  key=lambda c: (c["dia"], c["hora"]))
    return con_textos(mias[0]) if mias else None
