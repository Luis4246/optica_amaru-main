"""Historial del cliente (HU18) y notificaciones dentro de la app (HU19).

    historial/        todo lo del cliente en un solo lugar, del más nuevo
                      al más antiguo: pedidos, retiros, citas y garantías.
    notificaciones/   los avisos de la óptica: cambios de estado de sus
                      pedidos y garantías, y sus citas de hoy o mañana.
                      La campana del Inicio muestra cuántos avisos nuevos hay
                      (etiqueta notificaciones_nuevas, panel_temporal.py).

No se guardan aparte: se arman con lo que ya registra la óptica en
HistorialPedido, Retiro, Cita, Garantia e HistorialGarantia. "Nuevos" son
los que llegaron después de la última vez que abrió las notificaciones
(Usuario.notificaciones_vistas_en, se mantiene al cerrar la sesión).
"Limpiar todo" oculta los anteriores (Usuario.notificaciones_limpiadas_en).
Los dos se muestran agrupados por mes, con el estilo del registro de
actividad de la gerente: cada mes cerrado hasta tocarlo (el más nuevo abierto).
Por mes y no por día: un cliente tiene pocos movimientos y por día quedaba
casi un grupo por cada uno.
"""

from datetime import datetime, timedelta
from itertools import groupby

from django.contrib import messages
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone

from apps.recetas.models import MESES

from . import presentar
from .models import Garantia, HistorialGarantia, HistorialPedido, Retiro
from .views import solo_clientes

# Avisos de cada cambio que hace la óptica en un pedido
AVISOS_PEDIDO = {
    "autorizado": "Tu empresa autorizó el pedido {numero}",
    "rechazado": "Tu empresa no autorizó el pedido {numero}: elige cómo seguir",
    "pago_adelanto": "Recibimos la seña del pedido {numero}",
    "pago_saldo": "Recibimos el saldo del pedido {numero}",
    "en_laboratorio": "Tu pedido {numero} se está fabricando",
    "listo": "¡Tus lentes del pedido {numero} están listos para retirar!",
    "retirado": "Registramos el retiro del pedido {numero}",
    "cancelado": "El pedido {numero} quedó cancelado",
}

AVISOS_GARANTIA = {
    "en_revision": "La óptica está revisando tu reclamo {numero}",
    "en_laboratorio": "Tu reclamo {numero} está en el laboratorio",
    "resuelta": "Tu reclamo {numero} está resuelto: puedes retirar tus lentes",
    "entregada": "Recibiste los lentes de tu reclamo {numero}",
    "rechazada": "Tu reclamo {numero} fue revisado: no corresponde la garantía",
}


def momento(fecha):
    """Fecha y hora de Chile sin zona, para ordenar y comparar con la última vista."""
    return timezone.localtime(fecha).replace(tzinfo=None)


def del_dia(dia):
    return datetime.combine(dia, datetime.min.time())


def por_mes(items):
    """Los items (ya del más nuevo al más antiguo) agrupados por mes: [{texto, items}]."""
    return [{"texto": f"{MESES[mes - 1]} {anio}", "items": list(grupo)}
            for (anio, mes), grupo in groupby(items, key=lambda item: (item["momento"].year, item["momento"].month))]


# =============================================================================
# HISTORIAL DEL CLIENTE (HU18)
# =============================================================================
def actividad_de(usuario):
    """Pedidos, retiros, citas y garantías del cliente, del más nuevo al más antiguo."""
    items = []
    for pedido in usuario.pedidos.prefetch_related("lineas"):
        descripcion = " · ".join(linea.descripcion for linea in pedido.lineas.all()[:2]).replace("Armazón ", "")
        items.append({"tipo": "pedido", "momento": momento(pedido.aceptado_en), "titulo": f"Pedido {pedido.numero}",
                      "detalle": descripcion, "estado": pedido.get_estado_display(),
                      "url": reverse("pedidos:detalle", args=[pedido.numero])})
    for retiro in Retiro.objects.filter(pedido__cliente=usuario).select_related("pedido"):
        quien = "Retiraste" if retiro.quien == "titular" else f"Retiró {retiro.nombre}"
        items.append({"tipo": "retiro", "momento": momento(retiro.fecha), "titulo": f"{quien} el pedido {retiro.pedido.numero}",
                      "detalle": f"Conformidad con {retiro.get_metodo_display()}", "estado": "",
                      "url": reverse("pedidos:detalle", args=[retiro.pedido.numero])})
    for cita in usuario.citas.all():
        items.append({"tipo": "cita", "momento": del_dia(cita.dia), "titulo": f"Cita {cita.dia_texto} · {cita.hora:%H:%M}",
                      "detalle": f"{cita.motivo} · para {cita.para}", "estado": cita.estado_texto,
                      "url": reverse("pedidos:mis_citas")})
    for garantia in Garantia.objects.filter(pedido__cliente=usuario, activa=True).select_related("pedido"):
        items.append({"tipo": "garantia", "momento": momento(garantia.creada), "titulo": f"Reclamo {garantia.numero}",
                      "detalle": f"{garantia.motivo} · pedido {garantia.pedido.numero}",
                      "estado": garantia.get_estado_display(), "url": reverse("pedidos:mis_garantias")})
    items.sort(key=lambda item: item["momento"], reverse=True)
    for item in items:
        item["fecha"] = item["momento"].strftime("%d/%m/%Y")
    return items


@solo_clientes
def historial_cliente(request):
    filtro = request.GET.get("tipo", "")
    items = actividad_de(request.user)
    if filtro:
        items = [i for i in items if i["tipo"] == filtro]
    return render(request, "actividad/historial.html", {
        "items": items,
        "meses": por_mes(items),
        "filtro": filtro,
        "filtros": [("", "Todo"), ("pedido", "Pedidos"), ("retiro", "Retiros"), ("cita", "Citas"), ("garantia", "Garantías")],
    })


# =============================================================================
# NOTIFICACIONES (HU19)
# =============================================================================
def avisos_de(usuario):
    """Los avisos de la óptica para el cliente, del más nuevo al más antiguo (sin los que limpió)."""
    avisos = []
    # Solo lo que hizo la óptica (no lo que hizo el mismo cliente)
    pasos = (HistorialPedido.objects.filter(pedido__cliente=usuario, estado__in=AVISOS_PEDIDO)
             .exclude(responsable=presentar.nombre_de(usuario)).select_related("pedido"))
    for paso in pasos:
        numero = paso.pedido.numero
        avisos.append({"texto": AVISOS_PEDIDO[paso.estado].format(numero=numero), "momento": momento(paso.fecha),
                       "url": reverse("pedidos:detalle", args=[numero]), "tipo": "pedido"})
    pasos = HistorialGarantia.objects.filter(garantia__pedido__cliente=usuario, garantia__activa=True,
                                             estado__in=AVISOS_GARANTIA).select_related("garantia")
    for paso in pasos:
        avisos.append({"texto": AVISOS_GARANTIA[paso.estado].format(numero=paso.garantia.numero),
                       "momento": momento(paso.fecha), "url": reverse("pedidos:mis_garantias"), "tipo": "garantia"})
    # Recordatorio de las citas de hoy y mañana
    hoy = timezone.localdate()
    for cita in usuario.citas.filter(estado="agendada", dia__in=[hoy, hoy + timedelta(days=1)]):
        avisos.append({"texto": f"Recuerda tu cita {'hoy' if cita.dia == hoy else 'mañana'} a las {cita.hora:%H:%M}",
                       "momento": del_dia(hoy), "url": reverse("pedidos:mis_citas"), "tipo": "cita"})
    if usuario.notificaciones_limpiadas_en:
        limpiadas = momento(usuario.notificaciones_limpiadas_en)
        avisos = [aviso for aviso in avisos if aviso["momento"] > limpiadas]
    avisos.sort(key=lambda aviso: aviso["momento"], reverse=True)
    for aviso in avisos:
        aviso["fecha"] = aviso["momento"].strftime("%d/%m · %H:%M") if aviso["tipo"] != "cita" else hoy.strftime("%d/%m/%Y")
    return avisos


def ultima_vista(usuario):
    """Cuándo abrió las notificaciones por última vez (nunca: todas son nuevas)."""
    vistas = usuario.notificaciones_vistas_en
    return momento(vistas) if vistas else datetime.min


def contar_nuevas(request):
    """Cuántos avisos llegaron después de la última vez (la campana del Inicio)."""
    if not request.user.is_authenticated or request.user.rol != "cliente":
        return 0
    vista = ultima_vista(request.user)
    return sum(1 for aviso in avisos_de(request.user) if aviso["momento"] > vista)


@solo_clientes
def notificaciones(request):
    # "Limpiar todo": desde ahora solo se ven los avisos que lleguen después
    if request.method == "POST" and request.POST.get("accion") == "limpiar":
        request.user.notificaciones_limpiadas_en = timezone.now()
        request.user.save(update_fields=["notificaciones_limpiadas_en"])
        messages.success(request, "Limpiaste tus notificaciones.")
        return redirect("pedidos:notificaciones")
    avisos = avisos_de(request.user)
    vista = ultima_vista(request.user)
    for aviso in avisos:
        aviso["nuevo"] = aviso["momento"] > vista
    # Al abrirlas quedan vistas (la campana vuelve a 0)
    request.user.notificaciones_vistas_en = timezone.now()
    request.user.save(update_fields=["notificaciones_vistas_en"])
    return render(request, "actividad/notificaciones.html", {"avisos": avisos, "meses": por_mes(avisos)})
