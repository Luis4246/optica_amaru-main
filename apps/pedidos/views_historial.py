"""Historial de todos los pedidos e informe anual (HU29 · gerencia).

    personal/historial/          todos los pedidos con filtros (fechas,
                                 estado, tipo de cliente y búsqueda) y los
                                 totales de lo filtrado.
    personal/historial/informe/  informe de los últimos 12 meses para
                                 imprimir o guardar en PDF: totales por mes,
                                 por tipo de cliente y por estado, y la lista.

La normativa exige conservar el registro de al menos un año (RNF9): el
informe es ese respaldo.

Lee el modelo Pedido: los firmados en la app y los de muestra del script
de datos ficticios.
El PDF lo genera el navegador (Imprimir > Guardar como PDF).
"""

import re
from datetime import date, datetime, time, timedelta

from django.core.exceptions import PermissionDenied
from django.db.models import Q, Value
from django.db.models.functions import Coalesce, Concat, Replace
from django.shortcuts import render
from django.utils import timezone

from . import opciones
from .models import Pedido
from .views_personal import solo_personal

TIPOS = Pedido.TIPOS_CLIENTE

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


def inicio_del_dia(dia):
    """Medianoche de ese día en la hora de Chile (para filtrar por fecha)."""
    return timezone.make_aware(datetime.combine(dia, time.min))


def pedidos_entre(desde=None, hasta=None):
    """Pedidos aceptados entre dos fechas (incluidas), con lo que muestra la lista."""
    pedidos = (Pedido.objects.select_related("cliente__datos_empresa", "invitado", "convenio")
               .prefetch_related("lineas").order_by("-aceptado_en"))
    if desde:
        pedidos = pedidos.filter(aceptado_en__gte=inicio_del_dia(desde))
    if hasta:
        pedidos = pedidos.filter(aceptado_en__lt=inicio_del_dia(hasta + timedelta(days=1)))
    return pedidos


def buscar(pedidos, texto):
    """N° del pedido, nombre o RUT del cliente (con o sin puntos) o empresa."""
    sin_puntos = texto.replace(".", "")
    pedidos = pedidos.annotate(
        nombre_cliente=Concat("cliente__first_name", Value(" "), "cliente__last_name"),
        nombre_invitado=Concat("invitado__nombres", Value(" "), "invitado__apellidos"),
        rut_sin_puntos=Replace(Coalesce("cliente__username", "invitado__rut"), Value("."), Value("")),
    )
    condicion = (Q(nombre_cliente__icontains=texto) | Q(nombre_invitado__icontains=texto)
                 | Q(rut_sin_puntos__icontains=sin_puntos) | Q(convenio__empresa__icontains=texto)
                 | Q(cliente__datos_empresa__razon_social__icontains=texto))
    numero = re.fullmatch(r"(?:oa-?)?0*(\d+)", texto.lower())
    if numero:
        condicion |= Q(pk=int(numero.group(1)))
    return pedidos.filter(condicion)


def fila(pedido):
    """Lo que muestran las plantillas de cada pedido (las mismas claves que presentar.pedido_dict)."""
    persona = pedido.comprador()
    lineas = [linea.descripcion for linea in pedido.lineas.all()]
    if pedido.tipo_cliente == "empresa":
        descripcion = f"Pedido grupal · {len(lineas)} lente{'s' if len(lineas) != 1 else ''}"
        datos_empresa = getattr(pedido.cliente, "datos_empresa", None)
        empresa = datos_empresa.razon_social if datos_empresa else ""
    else:
        descripcion = " · ".join(lineas[:2]).replace("Armazón ", "")
        empresa = pedido.convenio.empresa if pedido.convenio else ""
    dia = timezone.localdate(pedido.aceptado_en)
    return {
        "numero": pedido.numero,
        "estado": pedido.estado,
        "estado_texto": pedido.get_estado_display(),
        "cliente": {"nombre": persona.get_full_name(), "rut": pedido.cliente.rut_persona() if pedido.cliente else persona.rut},
        "descripcion": descripcion,
        "dia": dia,
        "fecha": dia.strftime("%d/%m/%Y"),
        "tipo": pedido.tipo_cliente,
        "tipo_texto": pedido.get_tipo_cliente_display(),
        "empresa": empresa,
        "total": pedido.total,
        "total_clp": opciones.pesos(pedido.total),
    }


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
        del_tipo = [p for p in pedidos if p["tipo"] == valor]
        if del_tipo:
            por_tipo.append({"texto": texto, "cantidad": len(del_tipo),
                             "monto_clp": opciones.pesos(sum(p["total"] for p in del_tipo))})
    return {
        "cantidad": len(pedidos),
        "monto_clp": opciones.pesos(sum(p["total"] for p in pedidos)),
        "retirados": sum(1 for p in pedidos if p["estado"] == "retirado"),
        "por_tipo": por_tipo,
        "nombres": nombres,
    }


@solo_gerencia
def historial(request):
    desde = leer_fecha(request.GET.get("desde"))
    hasta = leer_fecha(request.GET.get("hasta"))
    estado = request.GET.get("estado", "")
    tipo = request.GET.get("tipo", "")
    busqueda = request.GET.get("q", "").strip()

    pedidos = pedidos_entre(desde, hasta)
    if estado:
        pedidos = pedidos.filter(estado=estado)
    if tipo:
        pedidos = pedidos.filter(tipo_cliente=tipo)
    if busqueda:
        pedidos = buscar(pedidos, busqueda)
    pedidos = [fila(p) for p in pedidos]

    return render(request, "historial/historial.html", {
        "pedidos": pedidos,
        "totales": totales(pedidos),
        "estados": Pedido.ESTADOS,
        "tipos": TIPOS,
        "filtros": {"desde": request.GET.get("desde", ""), "hasta": request.GET.get("hasta", ""),
                    "estado": estado, "tipo": tipo, "q": busqueda},
        "hay_filtros": any([desde, hasta, estado, tipo, busqueda]),
        "panel": "gerencia",
    })


def primer_mes_del_informe(hoy):
    """Primer día del mes que está 11 meses antes del mes de hoy (el informe
    trae 12 meses contando el actual). Evaluación 4: antes se restaban 335
    días y en 7 de los 12 meses salía un mes de más."""
    anio, mes = divmod(hoy.year * 12 + hoy.month - 1 - 11, 12)
    return date(anio, mes + 1, 1)


@solo_gerencia
def informe_anual(request):
    """Los últimos 12 meses (hasta hoy) para imprimir o guardar en PDF."""
    hoy = timezone.localdate()
    inicio = primer_mes_del_informe(hoy)
    pedidos = [fila(p) for p in pedidos_entre(inicio, hoy).order_by("aceptado_en")]

    # Un renglón por mes, aunque no tenga pedidos
    meses = []
    mes = inicio
    while mes <= hoy:
        del_mes = [p for p in pedidos if (p["dia"].year, p["dia"].month) == (mes.year, mes.month)]
        meses.append({"nombre": f"{MESES[mes.month - 1].capitalize()} {mes.year}", "cantidad": len(del_mes),
                      "monto_clp": opciones.pesos(sum(p["total"] for p in del_mes))})
        mes = (mes + timedelta(days=32)).replace(day=1)

    por_estado = [{"texto": texto, "cantidad": sum(1 for p in pedidos if p["estado"] == valor)}
                  for valor, texto in Pedido.ESTADOS]

    return render(request, "historial/informe.html", {
        "pedidos": pedidos,
        "totales": totales(pedidos),
        "meses": meses,
        "por_estado": [e for e in por_estado if e["cantidad"]],
        "desde": inicio,
        "hasta": hoy,
        "generado": timezone.localtime().strftime("%d/%m · %H:%M"),
        "responsable": request.user.get_full_name() or request.user.username,
    })
