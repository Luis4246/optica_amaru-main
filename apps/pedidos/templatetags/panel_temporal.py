"""Contadores del Inicio del cliente, del trabajador y de gerencia.

Uso en una plantilla:
    {% load panel_temporal %}
    {% pendientes_personal as pendientes %}
    {{ pendientes.por_atender }} pedidos por atender

Se hizo como etiqueta para no tocar las vistas de inicio (apps/usuarios).
También: pedidos_en_curso (Inicio del cliente) y resumen_gerencia
(números del panel de gerencia). Todo se cuenta en la base de datos.
El nombre "panel_temporal" se mantiene porque así lo cargan las plantillas.
"""

from django import template
from django.contrib.auth import get_user_model

from apps.catalogo.models import Armazon
from apps.pedidos import presentar
from apps.pedidos.models import Garantia, Lote, Pedido
from apps.recetas.models import Receta

register = template.Library()


@register.simple_tag
def senas_pendientes(usuario):
    """Pedidos del cliente que esperan la seña del 50 % (aviso en Inicio y en el menú)."""
    if not usuario.is_authenticated:
        return 0
    return presentar.senas_pendientes(usuario)


@register.simple_tag
def pendientes_personal():
    pedidos = Pedido.objects.all()
    # Pago 50/50: solo los pedidos sin convenio pueden tener algo por cobrar
    con_pago = presentar.con_todo(pedidos.filter(convenio=None))
    return {
        "por_atender": pedidos.filter(estado__in=["recibido", "en_laboratorio"]).count(),
        "listos": pedidos.filter(estado="listo").count(),
        "sin_lote": pedidos.filter(estado="por_autorizar", lote=None).count(),
        "recetas": Receta.objects.filter(estado="por_revisar").count(),      # HU06
        "lotes_por_revisar": Lote.objects.filter(estado="por_revisar").count(),
        "lotes_por_responder": Lote.objects.filter(estado="enviado").count(),
        # Pago 50/50: pedidos con algo por cobrar y cuánto (particular y sin convenio)
        "por_cobrar": presentar.por_cobrar([presentar.pedido_dict(p) for p in con_pago]),
        # Garantías: reclamos que aún no se resuelven (HU17, HU38)
        "garantias": Garantia.objects.filter(activa=True).exclude(estado__in=["resuelta", "rechazada"]).count(),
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
    activos = [presentar.pedido_dict(p) for p in
               presentar.con_todo(usuario.pedidos.exclude(estado__in=["retirado", "cancelado"]))]
    return {"ultimo": activos[0] if activos else None, "otros": max(len(activos) - 1, 0)}


@register.simple_tag
def resumen_gerencia():
    """Números del reverso de las tarjetas del panel de gerencia."""
    from apps.catalogo.models import Banner
    from apps.contacto.models import DatosContacto
    from apps.convenios.models import Convenio
    from apps.pagos.models import DatosTransferencia
    from apps.recetas.models import Operativo

    armazones = list(Armazon.objects.filter(activo=True).prefetch_related("variantes"))
    contacto = DatosContacto.obtener()
    return {
        "personal_activo": get_user_model().objects.exclude(rol="cliente").filter(is_active=True).count(),
        "armazones_visibles": len(armazones),
        "armazones_sin_stock": sum(1 for a in armazones if not a.tiene_stock()),
        "convenios": Convenio.objects.count(),
        "cuentas_bancarias": DatosTransferencia.activas().count(),
        # Operativos en terreno que aún no terminan
        "operativos_proximos": Operativo.proximos().count(),
        # Banners de publicidad que ven hoy los clientes
        "banners": Banner.visibles().count(),
        # Redes que tienen algo escrito: Instagram, Facebook y Linktree
        "redes": sum(1 for red in (contacto.instagram_usuario, contacto.facebook_enlace,
                                   contacto.linktree_enlace) if red),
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
    from apps.recetas.models import Cita
    return Cita.objects.filter(dia=timezone.localdate(), estado="agendada").count()


@register.simple_tag
def proximo_operativo():
    """El operativo en terreno más cercano de hoy a 14 días (aviso del panel del trabajador)."""
    from datetime import timedelta
    from django.utils import timezone
    from apps.recetas.models import Operativo
    hoy = timezone.localdate()
    return Operativo.proximos().filter(dia__lte=hoy + timedelta(days=14)).select_related("convenio").first()


@register.simple_tag
def proxima_cita(usuario):
    """La próxima cita agendada del cliente (tarjeta "Agendar hora" del Inicio)."""
    from django.utils import timezone
    return usuario.citas.filter(estado="agendada", dia__gte=timezone.localdate()).first()
