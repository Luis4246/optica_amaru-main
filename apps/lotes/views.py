"""Lotes por empresa y autorización de descuento por planilla (Ciclo 2).

HU28: el trabajador agrupa por empresa los pedidos con convenio que esperan
autorización y arma un lote; la gerente lo revisa y lo marca como enviado;
el trabajador registra la respuesta de la empresa para cada pedido.
HU37: cada pedido lleva su autorización de descuento con el formato del
sindicato, prellenada con los datos del pedido. El lote completo se
imprime o se guarda en PDF desde el navegador.

Flujo del lote:  por_revisar  ->  enviado  ->  respondido
Respuesta de cada pedido:
    autorizado -> el pedido sigue "recibido" para enviarlo a laboratorio
    rechazado  -> el pedido queda "rechazado" y el cliente decide en su app

TEMPORAL (frontend): lotes y pedidos se guardan en apps/pedidos/temporal.py.
PENDIENTE (backend · Elizabeth/Jorge): modelos Lote y AutorizacionDescuento
(con plantilla por sindicato en Convenio) y PDF generado en el servidor.
"""

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse

from apps.pedidos import correos, opciones, temporal
from apps.pedidos.views_personal import panel_de, solo_personal


# =============================================================================
# AYUDAS
# =============================================================================
def pedidos_del_lote(datos, lote):
    return [temporal.buscar_pedido(datos, numero) for numero in lote["pedidos"]]


def resumen_lote(datos, lote):
    """Lote con sus pedidos, el total que cubre la empresa y las respuestas."""
    pedidos = pedidos_del_lote(datos, lote)
    temporal.con_textos_lote(lote)
    lote["cantidad"] = len(pedidos)
    lote["total_cubre_clp"] = opciones.pesos(sum(p.get("cubre", 0) for p in pedidos))
    lote["autorizados"] = sum(1 for p in pedidos if p.get("respuesta_empresa") == "autorizado")
    lote["rechazados"] = sum(1 for p in pedidos if p.get("respuesta_empresa") == "rechazado")
    lote["sin_respuesta"] = lote["cantidad"] - lote["autorizados"] - lote["rechazados"]
    return lote, pedidos


def buscar_lote_o_404(datos, numero):
    lote = temporal.buscar_lote(datos, numero)
    if lote is None:
        raise Http404("No encontramos ese lote.")
    return lote


# =============================================================================
# LOTES: pedidos sin lote agrupados por empresa y lista de lotes (HU28)
# =============================================================================
@solo_personal
def lista(request):
    datos = temporal.leer()

    if request.method == "POST":
        return generar_lote(request, datos)

    # Pedidos que esperan autorización y aún no están en un lote, por empresa
    grupos = {}
    for pedido in temporal.todos_los_pedidos(datos):
        if pedido["estado"] == "por_autorizar" and not pedido.get("lote"):
            grupos.setdefault(pedido["empresa"], []).append(pedido)
    grupos = [
        {"empresa": empresa, "pedidos": pedidos,
         "total_cubre_clp": opciones.pesos(sum(p.get("cubre", 0) for p in pedidos))}
        for empresa, pedidos in sorted(grupos.items())
    ]

    lotes = [resumen_lote(datos, lote)[0] for lote in reversed(datos["lotes"])]
    return render(request, "lotes/lista.html", {
        "grupos": grupos,
        "lotes": lotes,
        "panel": panel_de(request.user),
        "es_gerente": request.user.rol == "gerente",
    })


def generar_lote(request, datos):
    """Crea el lote con los pedidos marcados de UNA empresa."""
    empresa = request.POST.get("empresa", "")
    elegidos = request.POST.getlist("pedidos")
    pedidos = [p for p in datos["pedidos"]
               if p["numero"] in elegidos and p["estado"] == "por_autorizar"
               and not p.get("lote") and p["empresa"] == empresa]
    if not pedidos:
        messages.error(request, "Marca al menos un pedido para armar el lote.")
        return redirect("lotes:lista")

    numero = temporal.siguiente_lote(datos)
    responsable = temporal.nombre_de(request.user)
    for indice, pedido in enumerate(pedidos, start=1):
        pedido["lote"] = numero
        pedido["folio"] = f"{numero}/{indice:02d}"      # folio de la autorización (HU37)
        temporal.registrar(pedido, f"Agregado al lote {numero}", responsable, "lote")

    datos["lotes"].append({
        "numero": numero,
        "empresa": empresa,
        "sindicato": pedidos[0].get("sindicato") or f"Sindicato de Trabajadores {empresa}",
        "pedidos": [p["numero"] for p in pedidos],
        "estado": "por_revisar",
        "creado": temporal.hoy(),
        "creado_por": responsable,
        "enviado": "", "enviado_por": "", "respondido": "",
    })
    temporal.guardar(datos)
    messages.success(request, f"Armaste el lote {numero} de {empresa} con {len(pedidos)} pedido{'s' if len(pedidos) != 1 else ''}. Ahora lo revisa la gerente.")
    return redirect("lotes:detalle", numero=numero)


# =============================================================================
# DETALLE DEL LOTE: revisar, enviar y registrar respuestas (HU28)
# =============================================================================
@solo_personal
def detalle(request, numero):
    datos = temporal.leer()
    lote, pedidos = resumen_lote(datos, buscar_lote_o_404(datos, numero))
    return render(request, "lotes/detalle.html", {
        "lote": lote,
        "pedidos": pedidos,
        "panel": panel_de(request.user),
        "es_gerente": request.user.rol == "gerente",
    })


@solo_personal
def accion(request, numero):
    if request.method != "POST":
        return redirect("lotes:detalle", numero=numero)

    datos = temporal.leer()
    lote = buscar_lote_o_404(datos, numero)
    que = request.POST.get("accion", "")
    responsable = temporal.nombre_de(request.user)

    # ----- La gerente revisa y marca el lote como enviado -----
    if que == "enviar" and lote["estado"] == "por_revisar":
        if request.user.rol != "gerente":
            raise PermissionDenied
        lote.update(estado="enviado", enviado=temporal.hoy(), enviado_por=responsable)
        for pedido in pedidos_del_lote(datos, lote):
            temporal.registrar(pedido, f"Lote {numero} enviado a {lote['empresa']}", responsable, "lote")
        messages.success(request, f"El lote {numero} quedó enviado a {lote['empresa']}.")

    # ----- Sacar un pedido del lote (solo antes de enviarlo) -----
    elif que == "quitar" and lote["estado"] == "por_revisar":
        pedido = temporal.buscar_pedido(datos, request.POST.get("pedido", ""))
        if pedido and pedido["numero"] in lote["pedidos"]:
            lote["pedidos"].remove(pedido["numero"])
            pedido["lote"], pedido["folio"] = "", ""
            temporal.registrar(pedido, f"Quitado del lote {numero}", responsable, "lote")
            messages.info(request, f"Quitaste el pedido {pedido['numero']} del lote.")
        if not lote["pedidos"]:
            datos["lotes"].remove(lote)
            temporal.guardar(datos)
            messages.info(request, f"El lote {numero} quedó vacío y se eliminó.")
            return redirect("lotes:lista")

    # ----- Respuesta de la empresa para un pedido -----
    elif que == "responder" and lote["estado"] == "enviado":
        pedido = temporal.buscar_pedido(datos, request.POST.get("pedido", ""))
        respuesta = request.POST.get("respuesta", "")
        if not pedido or pedido["numero"] not in lote["pedidos"] or respuesta not in ("autorizado", "rechazado"):
            messages.error(request, "Elige el pedido y si la empresa lo autorizó o no.")
            return redirect("lotes:detalle", numero=numero)

        pedido["respuesta_empresa"] = respuesta
        if respuesta == "autorizado":
            # Sigue "recibido": ahora la óptica lo envía a laboratorio
            pedido["estado"] = "recibido"
            temporal.registrar(pedido, f"{lote['empresa']} autorizó el descuento", responsable, "autorizado")
            messages.success(request, f"{pedido['numero']}: autorizado. Ya puedes enviarlo a laboratorio.")
        else:
            pedido["estado"] = "rechazado"
            temporal.registrar(pedido, f"{lote['empresa']} no autorizó el descuento", responsable, "rechazado")
            # El cliente se entera por correo (HU19)
            avisado = correos.enviar_aviso_pedido(request, pedido, "no_autorizado")
            messages.info(request, f"{pedido['numero']}: no autorizado. El cliente elegirá en su app si paga el 100 % o cancela. "
                          + ("Le avisamos por correo." if avisado else "No pudimos avisarle por correo: llámalo."))

        # Con todas las respuestas, el lote queda respondido
        if all(p.get("respuesta_empresa") for p in pedidos_del_lote(datos, lote)):
            lote.update(estado="respondido", respondido=temporal.hoy())

    else:
        messages.error(request, "Esa acción no está disponible para este lote.")

    temporal.guardar(datos)
    return redirect("lotes:detalle", numero=numero)


# =============================================================================
# PARA IMPRIMIR O GUARDAR EN PDF (HU28, HU37)
# =============================================================================
@solo_personal
def imprimir(request, numero):
    """El lote completo: resumen y una autorización por hoja."""
    datos = temporal.leer()
    lote, pedidos = resumen_lote(datos, buscar_lote_o_404(datos, numero))
    return render(request, "lotes/imprimir.html", {
        "lote": lote,
        "pedidos": pedidos,
        "volver_url": reverse("lotes:detalle", args=[numero]),
    })


@solo_personal
def autorizacion(request, numero):
    """La autorización de descuento de un solo pedido (HU37)."""
    datos = temporal.leer()
    pedido = temporal.buscar_pedido(datos, numero)
    if pedido is None or not pedido.get("con_convenio"):
        raise Http404("Este pedido no tiene convenio.")
    return render(request, "lotes/autorizacion.html", {
        "pedido": pedido,
        "volver_url": reverse("pedidos:personal_detalle", args=[numero]),
    })
