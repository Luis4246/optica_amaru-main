"""Historial de todos los pedidos e informe anual (HU29 · gerencia).

    personal/historial/          todos los pedidos con filtros (fechas,
                                 estado, tipo de cliente y búsqueda) y los
                                 totales de lo filtrado.
    personal/historial/informe/  informe de los últimos 12 meses para
                                 imprimir o guardar en PDF: totales por mes,
                                 por tipo de cliente y por estado, y la lista.

La normativa exige conservar el registro de al menos un año (RNF9): el
informe es ese respaldo.

TEMPORAL (frontend): lee los pedidos de temporal.py.
PENDIENTE (backend · Guido): consultas con el ORM (Pedido) y el PDF
generado en el servidor.
"""

from datetime import date, datetime, timedelta

from django.core.exceptions import PermissionDenied
from django.shortcuts import render
from django.utils import timezone

from . import opciones, temporal
from .views_personal import solo_personal

TIPOS = [("particular", "Particular"), ("convenio", "Convenio"), ("empresa", "Empresa sin convenio"),
         ("invitado", "Sin cuenta (invitado)")]

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre"]


def solo_gerencia(vista):
    """El historial completo y el informe son de la gerente."""
    @solo_personal
    def envoltura(request, *args, **kwargs):
        if request.user.rol != "gerente":
            raise PermissionDenied
        return vista(request, *args, **kwargs)
    return envoltura


def fecha_de(pedido):
    return datetime.strptime(pedido["fecha"], "%d/%m/%Y").date()


def tipo_de(pedido):
    """Qué tipo de cliente hizo el pedido."""
    if pedido.get("invitado"):
        return "invitado"
    if pedido.get("grupal"):
        return "empresa"
    return "convenio" if pedido.get("con_convenio") else "particular"


def monto_de(pedido):
    return opciones.pesos_a_numero(pedido.get("total_clp"))


def leer_fecha(texto):
    try:
        return date.fromisoformat(texto)
    except (TypeError, ValueError):
        return None


def totales(pedidos):
    """Cantidad y monto (total y por tipo de cliente) de una lista de pedidos."""
    nombres = dict(TIPOS)
    por_tipo = []
    for valor, texto in TIPOS:
        del_tipo = [p for p in pedidos if tipo_de(p) == valor]
        if del_tipo:
            por_tipo.append({"texto": texto, "cantidad": len(del_tipo),
                             "monto_clp": opciones.pesos(sum(monto_de(p) for p in del_tipo))})
    return {
        "cantidad": len(pedidos),
        "monto_clp": opciones.pesos(sum(monto_de(p) for p in pedidos)),
        "retirados": sum(1 for p in pedidos if p["estado"] == "retirado"),
        "por_tipo": por_tipo,
        "nombres": nombres,
    }


@solo_gerencia
def historial(request):
    pedidos = temporal.todos_los_pedidos()
    desde = leer_fecha(request.GET.get("desde"))
    hasta = leer_fecha(request.GET.get("hasta"))
    estado = request.GET.get("estado", "")
    tipo = request.GET.get("tipo", "")
    busqueda = request.GET.get("q", "").strip()

    if desde:
        pedidos = [p for p in pedidos if fecha_de(p) >= desde]
    if hasta:
        pedidos = [p for p in pedidos if fecha_de(p) <= hasta]
    if estado:
        pedidos = [p for p in pedidos if p["estado"] == estado]
    if tipo:
        pedidos = [p for p in pedidos if tipo_de(p) == tipo]
    if busqueda:
        texto = busqueda.lower().replace(".", "")
        pedidos = [p for p in pedidos if texto in p["numero"].lower() or texto in p["cliente"]["nombre"].lower()
                   or texto in p["cliente"]["rut"].replace(".", "").lower() or texto in p.get("empresa", "").lower()]

    pedidos.sort(key=fecha_de, reverse=True)
    for pedido in pedidos:
        pedido["tipo_texto"] = dict(TIPOS)[tipo_de(pedido)]

    return render(request, "historial/historial.html", {
        "pedidos": pedidos,
        "totales": totales(pedidos),
        "estados": list(temporal.ESTADOS.items()),
        "tipos": TIPOS,
        "filtros": {"desde": request.GET.get("desde", ""), "hasta": request.GET.get("hasta", ""),
                    "estado": estado, "tipo": tipo, "q": busqueda},
        "hay_filtros": any([desde, hasta, estado, tipo, busqueda]),
        "panel": "gerencia",
    })


@solo_gerencia
def informe_anual(request):
    """Los últimos 12 meses (hasta hoy) para imprimir o guardar en PDF."""
    hoy = timezone.localdate()
    inicio = (hoy.replace(day=1) - timedelta(days=335)).replace(day=1)       # 12 meses contando el actual
    pedidos = sorted((p for p in temporal.todos_los_pedidos() if inicio <= fecha_de(p) <= hoy), key=fecha_de)
    for pedido in pedidos:
        pedido["tipo_texto"] = dict(TIPOS)[tipo_de(pedido)]

    # Un renglón por mes, aunque no tenga pedidos
    meses = []
    mes = inicio
    while mes <= hoy:
        del_mes = [p for p in pedidos if fecha_de(p).year == mes.year and fecha_de(p).month == mes.month]
        meses.append({"nombre": f"{MESES[mes.month - 1].capitalize()} {mes.year}", "cantidad": len(del_mes),
                      "monto_clp": opciones.pesos(sum(monto_de(p) for p in del_mes))})
        mes = (mes + timedelta(days=32)).replace(day=1)

    por_estado = [{"texto": texto, "cantidad": sum(1 for p in pedidos if p["estado"] == valor)}
                  for valor, texto in temporal.ESTADOS.items()]

    return render(request, "historial/informe.html", {
        "pedidos": pedidos,
        "totales": totales(pedidos),
        "meses": meses,
        "por_estado": [e for e in por_estado if e["cantidad"]],
        "desde": inicio,
        "hasta": hoy,
        "generado": temporal.ahora(),
        "responsable": temporal.nombre_de(request.user),
    })
