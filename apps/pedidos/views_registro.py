"""Registro de actividad del personal (gerencia).

    personal/registro/          todo lo que hizo el personal (trabajadores y
                                gerencia) con los pedidos, pagos, órdenes de
                                trabajo, retiros, garantías, lotes y recetas, con
                                filtros por persona, tipo, fechas y N°.
    personal/registro/informe/  lo mismo (con los mismos filtros) en una
                                hoja para descargar en PDF o imprimir.

Sirve para saber quién hizo qué: por ejemplo, quién cambió el estado de un
pedido o registró un pago. No guarda nada nuevo: junta lo que ya anota cada
historial con su "responsable" (HistorialPedido, HistorialGarantia, Lote y
HistorialReceta: quién abrió, revisó o copió la graduación de una receta,
porque es un dato de salud).
Es solo para leer: nadie puede borrarlo ni editarlo desde la app.
"""

import re
from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone

from apps.recetas.models import HistorialReceta

from .models import HistorialGarantia, HistorialPedido, Lote
from .views_historial import inicio_del_dia, solo_gerencia
from .views_personal import panel_de

# Tipos de actividad: (valor del filtro, texto)
TIPOS = [
    ("pedidos", "Pedidos"),
    ("pagos", "Pagos"),
    ("ordenes", "Órdenes de trabajo"),
    ("retiros", "Retiros"),
    ("garantias", "Garantías"),
    ("lotes", "Lotes"),
    ("recetas", "Recetas"),
]
TEXTO_TIPO = dict(TIPOS)
DIAS_POR_PAGINA = 10        # días en pantalla; los anteriores con "Ver días anteriores"
DIAS_SEMANA = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre"]


def nombres_del_personal():
    """Nombres de quienes trabajan (o trabajaron) en la óptica, como quedan en los historiales."""
    personal = get_user_model().objects.exclude(rol="cliente").order_by("first_name", "last_name")
    nombres = []
    for persona in personal:
        nombre = persona.get_full_name().strip() or persona.username
        if nombre not in nombres:
            nombres.append(nombre)
    return nombres


def tipo_de(estado):
    """El tipo de una fila del historial del pedido según su "estado"."""
    if estado.startswith("pago"):
        return "pagos"
    if estado == "orden":
        return "ordenes"
    if estado == "retirado":
        return "retiros"
    if estado == "lote":
        return "lotes"
    return "pedidos"


def leer_fecha(texto):
    try:
        return date.fromisoformat(texto)
    except (TypeError, ValueError):
        return None


def actividad(personal, persona="", tipo="", desde=None, hasta=None, numero=""):
    """
    Las acciones del personal, de la más nueva a la más antigua:
    [{fecha, persona, tipo, tipo_texto, numero, enlace, texto}].
    """
    quienes = [persona] if persona else personal

    def en_fechas(consulta, campo="fecha"):
        if desde:
            consulta = consulta.filter(**{f"{campo}__gte": inicio_del_dia(desde)})
        if hasta:
            consulta = consulta.filter(**{f"{campo}__lt": inicio_del_dia(hasta + timedelta(days=1))})
        return consulta

    filas = []

    # ----- Pedidos: estados, pagos, órdenes de trabajo, retiros y notas -----
    if tipo in ("", "pedidos", "pagos", "ordenes", "retiros", "lotes"):
        historial = en_fechas(HistorialPedido.objects.filter(responsable__in=quienes).select_related("pedido"))
        if numero:
            historial = historial.filter(pedido_id=numero_de("OA", numero) or 0)
        for h in historial:
            clase = tipo_de(h.estado)
            if tipo and clase != tipo:
                continue
            filas.append({"fecha": h.fecha, "persona": h.responsable, "tipo": clase, "numero": h.pedido.numero,
                          "enlace": reverse("pedidos:personal_detalle", args=[h.pedido.numero]), "texto": h.texto})

    # ----- Garantías -----
    if tipo in ("", "garantias"):
        historial = en_fechas(HistorialGarantia.objects.filter(responsable__in=quienes).select_related("garantia"))
        if numero:
            historial = historial.filter(garantia_id=numero_de("G", numero) or 0)
        for h in historial:
            filas.append({"fecha": h.fecha, "persona": h.responsable, "tipo": "garantias", "numero": h.garantia.numero,
                          "enlace": reverse("pedidos:personal_garantia", args=[h.garantia.numero]), "texto": h.texto})

    # ----- Lotes: quién lo armó y quién lo envió a la empresa -----
    if tipo in ("", "lotes"):
        lotes = Lote.objects.select_related("convenio")
        if numero:
            lotes = lotes.filter(pk=numero_de("L", numero) or 0)
        for lote in en_fechas(lotes.filter(creado_por__in=quienes), "creado"):
            filas.append({"fecha": lote.creado, "persona": lote.creado_por, "tipo": "lotes", "numero": lote.numero,
                          "enlace": reverse("lotes:detalle", args=[lote.numero]),
                          "texto": f"Armó el lote de {lote.convenio.empresa}"})
        for lote in en_fechas(lotes.filter(enviado_por__in=quienes, enviado__isnull=False), "enviado"):
            filas.append({"fecha": lote.enviado, "persona": lote.enviado_por, "tipo": "lotes", "numero": lote.numero,
                          "enlace": reverse("lotes:detalle", args=[lote.numero]),
                          "texto": f"Envió el lote a {lote.convenio.empresa}"})

    # ----- Recetas: quién las abrió, revisó o les copió la graduación (dato de salud) -----
    if tipo in ("", "recetas"):
        historial = en_fechas(HistorialReceta.objects.filter(responsable__in=quienes).select_related("receta"))
        if numero:
            historial = historial.filter(receta_id=numero_de("R", numero) or 0)
        for h in historial:
            filas.append({"fecha": h.fecha, "persona": h.responsable, "tipo": "recetas", "numero": h.receta.numero,
                          "enlace": reverse("recetas:por_revisar"), "texto": h.texto})

    filas.sort(key=lambda fila: fila["fecha"], reverse=True)
    for fila in filas:
        fila["tipo_texto"] = TEXTO_TIPO[fila["tipo"]]
    return filas


def numero_de(prefijo, texto):
    """"OA-0012", "oa12" o "12" -> 12 (el id del pedido, garantía o lote), o None."""
    encontrado = re.fullmatch(rf"(?:{prefijo}-?)?0*(\d+)", texto.strip(), re.IGNORECASE)
    return int(encontrado.group(1)) if encontrado else None


def filtros_de(request, personal):
    """Los filtros de la URL, revisados (lo que no corresponde se ignora)."""
    persona = request.GET.get("persona", "")
    tipo = request.GET.get("tipo", "")
    return {
        "persona": persona if persona in personal else "",
        "tipo": tipo if tipo in TEXTO_TIPO else "",
        "desde": request.GET.get("desde", ""),
        "hasta": request.GET.get("hasta", ""),
        "numero": request.GET.get("numero", "").strip()[:12],
    }


def contexto(request):
    personal = nombres_del_personal()
    filtros = filtros_de(request, personal)
    filas = actividad(personal, filtros["persona"], filtros["tipo"], leer_fecha(filtros["desde"]),
                      leer_fecha(filtros["hasta"]), filtros["numero"])
    return {
        "filas": filas, "total": len(filas), "filtros": filtros, "personal": personal, "tipos": TIPOS,
        "hay_filtros": any(filtros.values()), "consulta": request.GET.urlencode(),
    }


def por_dia(filas):
    """
    Las filas agrupadas por día (el más nuevo primero):
    [{valor, texto, filas, total, personas}] para mostrar cada día cerrado
    (solo el resumen) y abrirlo al tocarlo.
    """
    dias = []
    for fila in filas:
        dia = timezone.localtime(fila["fecha"]).date()
        if not dias or dias[-1]["valor"] != dia:
            dias.append({"valor": dia, "filas": [],
                         "texto": f"{DIAS_SEMANA[dia.weekday()]} {dia.day} de {MESES[dia.month - 1]} de {dia.year}"})
        dias[-1]["filas"].append(fila)
    for dia in dias:
        dia["total"] = len(dia["filas"])
        dia["personas"] = sorted({fila["persona"] for fila in dia["filas"]})
    return dias


@solo_gerencia
def registro_actividad(request):
    """Los días con actividad, de a DIAS_POR_PAGINA (el más nuevo abierto, los demás cerrados)."""
    datos = contexto(request)
    dias = por_dia(datos["filas"])
    try:
        pagina = max(1, int(request.GET.get("pagina", 1)))
    except ValueError:
        pagina = 1
    inicio = (pagina - 1) * DIAS_POR_PAGINA
    # Los filtros sin "pagina", para armar los enlaces de las páginas
    otros = request.GET.copy()
    otros.pop("pagina", None)
    datos.update({
        "dias": dias[inicio:inicio + DIAS_POR_PAGINA], "total_dias": len(dias),
        "pagina": pagina, "anterior": pagina - 1 if pagina > 1 else None,
        "siguiente": pagina + 1 if inicio + DIAS_POR_PAGINA < len(dias) else None,
        "sin_pagina": otros.urlencode(), "panel": panel_de(request.user),
    })
    return render(request, "registro/registro.html", datos)


@solo_gerencia
def informe_registro(request):
    datos = contexto(request)
    volver = reverse("pedidos:registro_actividad")
    datos.update({
        "url_volver": f"{volver}?{datos['consulta']}" if datos["consulta"] else volver,
        "tipo_texto": TEXTO_TIPO.get(datos["filtros"]["tipo"], "Todo"),
        "desde": leer_fecha(datos["filtros"]["desde"]), "hasta": leer_fecha(datos["filtros"]["hasta"]),
        "generado": timezone.localtime().strftime("%d/%m/%Y · %H:%M"),
        "responsable": request.user.get_full_name() or request.user.username,
    })
    return render(request, "registro/informe.html", datos)
