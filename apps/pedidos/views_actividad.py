"""Historial del cliente (HU18) y notificaciones dentro de la app (HU19).

    historial/        todo lo del cliente en un solo lugar, del más nuevo
                      al más antiguo: pedidos, retiros, citas y garantías.
    notificaciones/   los avisos de la óptica: cambios de estado de sus
                      pedidos y garantías, y sus citas de hoy o mañana.
                      La campana del Inicio muestra cuántos avisos nuevos hay
                      (etiqueta notificaciones_nuevas, panel_temporal.py).

No se guardan aparte: se arman con lo que ya registra la óptica en el
historial de cada pedido y garantía. "Nuevos" son los que llegaron después
de la última vez que abrió las notificaciones (se recuerda en la sesión).
Los correos (HU19) ya salen al recibir el pedido, al retirar y al agendar.

TEMPORAL (frontend): lee temporal.py.
PENDIENTE (backend · Guido): modelo Notificacion (leída o no) por usuario.
"""

from datetime import date, datetime

from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone

from . import temporal
from .views import solo_clientes
from .views_citas import citas, con_textos as cita_con_textos
from .views_garantia import con_textos as garantia_con_textos, garantias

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
    "resuelta": "Tu reclamo {numero} está resuelto",
    "rechazada": "Tu reclamo {numero} fue revisado: no corresponde la garantía",
}


def cuando(texto):
    """
    Convierte las fechas guardadas a datetime para ordenar.
    "16/11/2026" (día), "2026-11-19" (cita) o "16/11 · 16:38" (historial, del año actual).
    """
    try:
        if "·" in texto:
            dia, hora = [parte.strip() for parte in texto.split("·")]
            return datetime.strptime(f"{dia}/{timezone.localdate().year} {hora}", "%d/%m/%Y %H:%M")
        if "-" in texto:
            return datetime.combine(date.fromisoformat(texto), datetime.min.time())
        return datetime.strptime(texto, "%d/%m/%Y")
    except ValueError:
        return datetime.min


# =============================================================================
# HISTORIAL DEL CLIENTE (HU18)
# =============================================================================
def actividad_de(usuario, datos):
    """Pedidos, retiros, citas y garantías del cliente, del más nuevo al más antiguo."""
    rut = usuario.username
    items = []
    for pedido in temporal.pedidos_del_cliente(rut):
        url = reverse("pedidos:detalle", args=[pedido["numero"]])
        items.append({"tipo": "pedido", "fecha": pedido["fecha"], "titulo": f"Pedido {pedido['numero']}",
                      "detalle": pedido["descripcion"], "estado": pedido["estado_texto"], "url": url})
        if pedido.get("retiro"):
            retiro = pedido["retiro"]
            quien = "Retiraste" if retiro["quien"] == "titular" else f"Retiró {retiro['nombre']}"
            items.append({"tipo": "retiro", "fecha": retiro["fecha"], "titulo": f"{quien} el pedido {pedido['numero']}",
                          "detalle": f"Conformidad con {retiro['metodo']}", "estado": "", "url": url})
    for cita in citas(datos):
        if cita["cliente"]["rut"] == rut:
            cita_con_textos(cita)
            items.append({"tipo": "cita", "fecha": date.fromisoformat(cita["dia"]).strftime("%d/%m/%Y"), "titulo": f"Cita {cita['dia_texto']} · {cita['hora']}",
                          "detalle": f"{cita['motivo']} · para {cita['para']}", "estado": cita["estado_texto"],
                          "url": reverse("pedidos:mis_citas")})
    for garantia in garantias(datos):
        if garantia["cliente"]["rut"] == rut:
            garantia_con_textos(garantia)
            items.append({"tipo": "garantia", "fecha": garantia["fecha"], "titulo": f"Reclamo {garantia['numero']}",
                          "detalle": f"{garantia['motivo']} · pedido {garantia['pedido']}",
                          "estado": garantia["estado_texto"], "url": reverse("pedidos:mis_garantias")})
    items.sort(key=lambda item: cuando(item["fecha"]), reverse=True)
    return items


@solo_clientes
def historial_cliente(request):
    filtro = request.GET.get("tipo", "")
    items = actividad_de(request.user, temporal.leer())
    if filtro:
        items = [i for i in items if i["tipo"] == filtro]
    return render(request, "actividad/historial.html", {
        "items": items,
        "filtro": filtro,
        "filtros": [("", "Todo"), ("pedido", "Pedidos"), ("retiro", "Retiros"), ("cita", "Citas"), ("garantia", "Garantías")],
    })


# =============================================================================
# NOTIFICACIONES (HU19)
# =============================================================================
def avisos_de(usuario, datos):
    """Los avisos de la óptica para el cliente, del más nuevo al más antiguo."""
    rut = usuario.username
    nombre = temporal.nombre_de(usuario)
    avisos = []
    for pedido in temporal.pedidos_del_cliente(rut):
        url = reverse("pedidos:detalle", args=[pedido["numero"]])
        for paso in pedido.get("historial", []):
            texto = AVISOS_PEDIDO.get(paso.get("estado"))
            # Solo lo que hizo la óptica (no lo que hizo el mismo cliente)
            if texto and paso.get("responsable") != nombre:
                avisos.append({"texto": texto.format(numero=pedido["numero"]), "fecha": paso["fecha"],
                               "url": url, "tipo": "pedido"})
    for garantia in garantias(datos):
        if garantia["cliente"]["rut"] != rut:
            continue
        for paso in garantia.get("historial", []):
            texto = AVISOS_GARANTIA.get(paso.get("estado"))
            if texto:
                avisos.append({"texto": texto.format(numero=garantia["numero"]), "fecha": paso["fecha"],
                               "url": reverse("pedidos:mis_garantias"), "tipo": "garantia"})
    # Recordatorio de las citas de hoy y mañana
    hoy = timezone.localdate()
    for cita in citas(datos):
        if cita["cliente"]["rut"] == rut and cita["estado"] == "agendada":
            faltan = (date.fromisoformat(cita["dia"]) - hoy).days
            if faltan in (0, 1):
                avisos.append({"texto": f"Recuerda tu cita {'hoy' if faltan == 0 else 'mañana'} a las {cita['hora']}",
                               "fecha": hoy.strftime("%d/%m/%Y"), "url": reverse("pedidos:mis_citas"), "tipo": "cita"})
    for aviso in avisos:
        aviso["momento"] = cuando(aviso["fecha"])
    avisos.sort(key=lambda aviso: aviso["momento"], reverse=True)
    return avisos


def ultima_vista(request):
    """Cuándo abrió las notificaciones por última vez (en la sesión)."""
    texto = request.session.get("notificaciones_vistas")
    return datetime.fromisoformat(texto) if texto else datetime.min


def contar_nuevas(request):
    """Cuántos avisos llegaron después de la última vez (la campana del Inicio)."""
    if not request.user.is_authenticated or request.user.rol != "cliente":
        return 0
    vista = ultima_vista(request)
    return sum(1 for aviso in avisos_de(request.user, temporal.leer()) if aviso["momento"] > vista)


@solo_clientes
def notificaciones(request):
    avisos = avisos_de(request.user, temporal.leer())
    vista = ultima_vista(request)
    for aviso in avisos:
        aviso["nuevo"] = aviso["momento"] > vista
    # Al abrirlas quedan vistas (la campana vuelve a 0)
    request.session["notificaciones_vistas"] = timezone.localtime().replace(tzinfo=None).isoformat()
    return render(request, "actividad/notificaciones.html", {"avisos": avisos})
