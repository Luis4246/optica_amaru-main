"""Pedidos en el panel del personal (Ciclo 2).

Historias: HU10 (crear y gestionar pedidos), HU11 (cambiar y consultar el
estado con fecha, hora y responsable) y HU12 (órdenes de trabajo
compartidas que cualquier trabajador puede seguir).

TEMPORAL (frontend): los pedidos se leen y guardan en temporal.py.
PENDIENTE (backend · Jorge): modelos Pedido, HistorialPedido y
OrdenTrabajo; reemplazar temporal.leer()/guardar() por consultas al ORM.
"""

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import Http404

from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache

from . import correos, opciones, temporal
from apps.recetas.models import Receta


def receta_del_pedido(datos, pedido):
    """La receta real (HU05) si el pedido la tiene; si no, la de los datos de ejemplo (TEMPORAL)."""
    receta = Receta.objects.filter(pk=pedido.get("receta_id")).first()
    return receta.como_dict() if receta else datos["recetas"].get(pedido["cliente"]["rut"])


# =============================================================================
# AYUDAS
# =============================================================================
def solo_personal(vista):
    """Solo trabajadores y gerencia con sesión iniciada (los clientes reciben 403)."""
    @never_cache
    @login_required(login_url="usuarios:ingresar_personal")
    def envoltura(request, *args, **kwargs):
        if request.user.rol not in ("trabajador", "gerente"):
            raise PermissionDenied
        return vista(request, *args, **kwargs)
    return envoltura


def panel_de(usuario):
    """Qué menú lateral mostrar: "gerencia" o "trabajador"."""
    return "gerencia" if usuario.rol == "gerente" else "trabajador"


def nombres_del_personal(actual=""):
    """Personal activo para reasignar la orden de trabajo (HU12)."""
    Usuario = get_user_model()
    nombres = [u.get_full_name() or u.username
               for u in Usuario.objects.filter(rol__in=["trabajador", "gerente"], is_active=True).order_by("first_name")]
    if actual and actual not in nombres:          # responsables de los datos de ejemplo
        nombres.insert(0, actual)
    return nombres


# Filtros de la lista: (valor, texto). "abiertos" son los que necesitan algo.
FILTROS = [
    ("abiertos", "Por atender"),
    ("recibido", "Recibidos"),
    ("por_autorizar", "Por autorizar"),
    ("en_laboratorio", "En laboratorio"),
    ("listo", "Listos"),
    ("rechazado", "No autorizados"),
    ("por_cobrar", "Por cobrar"),            # pago 50/50 pendiente
    ("cerrados", "Cerrados"),
    ("todos", "Todos"),
]


def filtrar(pedidos, filtro, busqueda):
    if filtro == "abiertos":
        pedidos = [p for p in pedidos if p["estado"] in temporal.ESTADOS_ABIERTOS]
    elif filtro == "cerrados":
        pedidos = [p for p in pedidos if p["estado"] in ("retirado", "cancelado")]
    elif filtro == "por_cobrar":
        pedidos = [p for p in pedidos if p.get("pago") and p["pago"]["estado"] != "pagado"]
    elif filtro in temporal.ESTADOS:
        pedidos = [p for p in pedidos if p["estado"] == filtro]

    if busqueda:
        texto = busqueda.lower().replace(".", "")
        pedidos = [p for p in pedidos
                   if texto in p["numero"].lower()
                   or texto in p["cliente"]["nombre"].lower()
                   or texto in p["cliente"]["rut"].replace(".", "").lower()
                   or texto in p.get("empresa", "").lower()]
    return pedidos


# =============================================================================
# LISTA DE PEDIDOS (HU10, HU11)
# =============================================================================
@solo_personal
def lista_pedidos(request):
    todos = temporal.todos_los_pedidos()
    filtro = request.GET.get("estado", "abiertos")
    busqueda = request.GET.get("q", "").strip()

    # Cuántos hay en cada filtro (se muestran en las pestañas)
    conteos = {valor: len(filtrar(todos, valor, "")) for valor, _ in FILTROS}

    return render(request, "pedidos/personal/lista.html", {
        "pedidos": filtrar(todos, filtro, busqueda),
        "filtros": [(valor, texto, conteos[valor]) for valor, texto in FILTROS],
        "filtro": filtro,
        "busqueda": busqueda,
        "panel": panel_de(request.user),
    })


# =============================================================================
# DETALLE DEL PEDIDO: estado, orden de trabajo e historial (HU10-HU12)
# =============================================================================
@solo_personal
def detalle_pedido(request, numero):
    datos = temporal.leer()
    pedido = temporal.buscar_pedido(datos, numero)
    if pedido is None:
        raise Http404("No encontramos ese pedido.")

    orden = pedido.get("orden")
    return render(request, "pedidos/personal/detalle.html", {
        "pedido": pedido,
        "receta": receta_del_pedido(datos, pedido),
        "lote": temporal.buscar_lote(datos, pedido["lote"]) if pedido.get("lote") else None,
        "laboratorios": temporal.LABORATORIOS,
        "medios_pago": opciones.MEDIOS_PAGO,
        "personal": nombres_del_personal(orden["responsable"] if orden else ""),
        # El historial se muestra del más nuevo al más antiguo
        "historial": list(reversed(pedido["historial"])),
        "panel": panel_de(request.user),
    })


@solo_personal
def accion_pedido(request, numero):
    """Cambios del personal sobre un pedido. Cada uno queda en el historial."""
    if request.method != "POST":
        return redirect("pedidos:personal_detalle", numero=numero)

    datos = temporal.leer()
    pedido = temporal.buscar_pedido(datos, numero)
    if pedido is None:
        raise Http404("No encontramos ese pedido.")

    accion = request.POST.get("accion", "")
    responsable = temporal.nombre_de(request.user)
    estado = pedido["estado"]

    # ----- Crear la orden de trabajo y enviar a laboratorio (HU11, HU12) -----
    if accion == "enviar_laboratorio" and estado == "recibido":
        # Particular y empresa sin convenio: se fabrica después del adelanto (50 %)
        if pedido.get("pago") and pedido["pago"]["estado"] == "falta_adelanto":
            messages.error(request, "Primero registra la seña del 50 %.")
            return redirect("pedidos:personal_detalle", numero=numero)
        laboratorio = request.POST.get("laboratorio", "")
        if laboratorio not in temporal.LABORATORIOS:
            messages.error(request, "Elige el laboratorio que fabricará los lentes.")
            return redirect("pedidos:personal_detalle", numero=numero)
        if not pedido.get("orden"):
            pedido["orden"] = temporal.nueva_orden(datos, laboratorio, responsable, request.POST.get("observaciones", "").strip())
        pedido["estado"] = "en_laboratorio"
        temporal.registrar(pedido, f"Enviado a {laboratorio} · {pedido['orden']['numero']}", responsable, "en_laboratorio")
        messages.success(request, f"Creaste la orden {pedido['orden']['numero']} y el pedido quedó en laboratorio.")

    # ----- Volvió del laboratorio -----
    elif accion == "listo" and estado == "en_laboratorio":
        pedido["estado"] = "listo"
        temporal.registrar(pedido, "Lentes listos para retiro", responsable, "listo")
        if pedido.get("orden"):
            pedido["orden"]["historial"].append({"texto": "Recibida del laboratorio: lentes listos",
                                                 "fecha": temporal.ahora(), "responsable": responsable})
        # El cliente se entera por correo (HU19)
        avisado = correos.enviar_aviso_pedido(request, pedido, "listo")
        messages.success(request, f"El pedido {numero} quedó listo para retiro. "
                         + ("Avisamos al cliente por correo." if avisado else "No pudimos avisarle por correo: llámalo."))

    # ----- Cancelar (solo antes de fabricar) -----
    elif accion == "cancelar" and estado in ("recibido", "por_autorizar"):
        motivo = request.POST.get("motivo", "").strip()
        pedido["estado"] = "cancelado"
        temporal.registrar(pedido, "Pedido cancelado" + (f": {motivo}" if motivo else ""), responsable, "cancelado")
        messages.info(request, f"Cancelaste el pedido {numero}.")

    # ----- Orden de trabajo: reasignar, cambiar laboratorio u observaciones (HU12) -----
    elif accion == "orden" and pedido.get("orden"):
        orden = pedido["orden"]
        cambios = []
        nuevo_responsable = request.POST.get("responsable", orden["responsable"])
        nuevo_laboratorio = request.POST.get("laboratorio", orden["laboratorio"])
        observaciones = request.POST.get("observaciones", "").strip()
        if nuevo_responsable != orden["responsable"]:
            cambios.append(f"Reasignada a {nuevo_responsable}")
        if nuevo_laboratorio != orden["laboratorio"] and nuevo_laboratorio in temporal.LABORATORIOS:
            cambios.append(f"Laboratorio cambiado a {nuevo_laboratorio}")
        if observaciones != orden["observaciones"]:
            cambios.append("Observaciones actualizadas")
        if cambios:
            orden.update(responsable=nuevo_responsable, laboratorio=nuevo_laboratorio, observaciones=observaciones)
            for texto in cambios:
                orden["historial"].append({"texto": texto, "fecha": temporal.ahora(), "responsable": responsable})
            messages.success(request, "Guardamos los cambios de la orden de trabajo.")
        else:
            messages.info(request, "No hubo cambios en la orden de trabajo.")

    # ----- Pago 50 % / 50 %: registrar el adelanto o el saldo -----
    elif accion in ("pago_adelanto", "pago_saldo") and pedido.get("pago"):
        pago = pedido["pago"]
        medio = request.POST.get("medio", "")
        if medio not in opciones.MEDIOS_PAGO:
            messages.error(request, "Elige cómo pagó el cliente.")
        elif accion == "pago_adelanto" and not pago["adelanto_pagado"]:
            pago["adelanto_pagado"] = f"{temporal.ahora()} · {medio}"
            temporal.registrar(pedido, f"Seña de {pago['adelanto_clp']} recibida ({medio.lower()})", responsable, "pago_adelanto")
            messages.success(request, f"Registraste la seña de {pago['adelanto_clp']}. Ya puedes enviarlo a fabricar.")
        elif accion == "pago_saldo" and pago["adelanto_pagado"] and not pago["saldo_pagado"]:
            pago["saldo_pagado"] = f"{temporal.ahora()} · {medio}"
            temporal.registrar(pedido, f"Saldo de {pago['saldo_clp']} recibido ({medio.lower()})", responsable, "pago_saldo")
            messages.success(request, f"Registraste el saldo de {pago['saldo_clp']}. El pedido quedó pagado.")
        else:
            messages.error(request, "Ese pago ya está registrado.")

    # ----- Datos del pedido: N° de boleta y nota interna (HU10) -----
    elif accion == "datos":
        boleta = request.POST.get("boleta", "").strip()
        notas = request.POST.get("notas", "").strip()
        if boleta != pedido.get("boleta", "") or notas != pedido.get("notas", ""):
            pedido.update(boleta=boleta, notas=notas)
            temporal.registrar(pedido, "Datos del pedido actualizados", responsable, "datos")
            messages.success(request, "Guardamos los datos del pedido.")

    else:
        messages.error(request, "Esa acción no está disponible para este pedido.")

    temporal.guardar(datos)
    return redirect("pedidos:personal_detalle", numero=numero)


# =============================================================================
# ORDEN DE TRABAJO PARA IMPRIMIR (HU12)
# =============================================================================
@solo_personal
def imprimir_orden(request, numero):
    datos = temporal.leer()
    pedido = temporal.buscar_pedido(datos, numero)
    if pedido is None or not pedido.get("orden"):
        raise Http404("Este pedido no tiene orden de trabajo.")
    return render(request, "pedidos/personal/orden_trabajo.html", {
        "pedido": pedido,
        "orden": pedido["orden"],
        "receta": receta_del_pedido(datos, pedido),
    })
