"""Lotes por empresa y autorización de descuento por planilla (Ciclo 2).

HU28: el trabajador agrupa por empresa los pedidos con convenio que esperan
autorización y arma un lote; la gerente lo revisa y lo marca como enviado;
el trabajador registra la respuesta de la empresa para cada pedido.
HU37: cada pedido lleva su autorización de descuento con el formato del
sindicato, prellenada con los datos del pedido. El lote completo se
imprime o se guarda en PDF desde el navegador.

Flujo del lote:  por_revisar  ->  enviado  ->  respondido
Respuesta de cada pedido (Pedido.respuesta_empresa):
    autorizado -> el pedido sigue "recibido" para enviarlo a laboratorio
    rechazado  -> el pedido queda "rechazado" y el cliente decide en su app

Se guarda en el modelo Lote (apps/pedidos/models.py); cada pedido lleva su
lote, su folio y la respuesta. Lo que pasa queda en HistorialPedido.
El formato de cada sindicato (nombre, texto y si pide huella) está en
Convenio. La autorización firmada se puede adjuntar escaneada al pedido.
"""

from pathlib import Path
from uuid import uuid4

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import FileResponse, Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone

from apps.nucleo.archivos import contenido_valido
from apps.pedidos import correos, opciones, presentar
from apps.pedidos.models import Lote, Pedido
from apps.pedidos.views_personal import panel_de, solo_personal


def buscar_lote_o_404(numero):
    texto = str(numero).upper().removeprefix("L-")
    lote = Lote.objects.select_related("convenio").filter(pk=int(texto)).first() if texto.isdigit() else None
    if lote is None:
        raise Http404("No encontramos ese lote.")
    return lote


# =============================================================================
# LOTES: pedidos sin lote agrupados por empresa y lista de lotes (HU28)
# =============================================================================
@solo_personal
def lista(request):
    if request.method == "POST":
        return generar_lote(request)

    # Pedidos que esperan autorización y aún no están en un lote, por empresa
    grupos = {}
    sin_lote = Pedido.objects.filter(estado="por_autorizar", lote=None, convenio__isnull=False)
    for pedido in presentar.con_todo(sin_lote):
        grupos.setdefault(pedido.convenio.empresa, []).append(presentar.pedido_dict(pedido))
    grupos = [
        {"empresa": empresa, "pedidos": pedidos,
         "total_cubre_clp": opciones.pesos(sum(p["cubre"] for p in pedidos))}
        for empresa, pedidos in sorted(grupos.items())
    ]

    return render(request, "lotes/lista.html", {
        "grupos": grupos,
        "lotes": [presentar.lote_dict(lote)[0] for lote in Lote.objects.select_related("convenio")],
        "panel": panel_de(request.user),
        "es_gerente": request.user.rol == "gerente",
    })


@transaction.atomic
def generar_lote(request):
    """Crea el lote con los pedidos marcados de UNA empresa."""
    empresa = request.POST.get("empresa", "")
    elegidos = [int(n) for n in (p.upper().removeprefix("OA-") for p in request.POST.getlist("pedidos")) if n.isdigit()]
    pedidos = list(Pedido.objects.select_for_update().filter(
        pk__in=elegidos, estado="por_autorizar", lote=None, convenio__empresa=empresa).order_by("-pk"))
    if not pedidos:
        messages.error(request, "Marca al menos un pedido para armar el lote.")
        return redirect("lotes:lista")

    responsable = presentar.nombre_de(request.user)
    lote = Lote.objects.create(convenio=pedidos[0].convenio, creado_por=responsable)
    for indice, pedido in enumerate(pedidos, start=1):
        pedido.lote, pedido.folio = lote, f"{lote.numero}/{indice:02d}"      # folio de la autorización (HU37)
        pedido.save(update_fields=["lote", "folio"])
        pedido.registrar(f"Agregado al lote {lote.numero}", responsable, "lote")

    messages.success(request, f"Armaste el lote {lote.numero} de {empresa} con {len(pedidos)} pedido{'s' if len(pedidos) != 1 else ''}. Ahora lo revisa la gerente.")
    return redirect("lotes:detalle", numero=lote.numero)


# =============================================================================
# DETALLE DEL LOTE: revisar, enviar y registrar respuestas (HU28)
# =============================================================================
@solo_personal
def detalle(request, numero):
    lote, pedidos = presentar.lote_dict(buscar_lote_o_404(numero))
    return render(request, "lotes/detalle.html", {
        "lote": lote,
        "pedidos": pedidos,
        "panel": panel_de(request.user),
        "es_gerente": request.user.rol == "gerente",
    })


@solo_personal
@transaction.atomic
def accion(request, numero):
    if request.method != "POST":
        return redirect("lotes:detalle", numero=numero)

    lote = buscar_lote_o_404(numero)
    numero = lote.numero
    empresa = lote.convenio.empresa
    que = request.POST.get("accion", "")
    responsable = presentar.nombre_de(request.user)
    pedido = presentar.buscar(request.POST.get("pedido", ""), lote.pedidos.all())

    # ----- La gerente revisa y marca el lote como enviado -----
    if que == "enviar" and lote.estado == "por_revisar":
        if request.user.rol != "gerente":
            raise PermissionDenied
        lote.estado, lote.enviado, lote.enviado_por = "enviado", timezone.now(), responsable
        lote.save()
        for del_lote in lote.pedidos.all():
            del_lote.registrar(f"Lote {numero} enviado a {empresa}", responsable, "lote")
        messages.success(request, f"El lote {numero} quedó enviado a {empresa}.")

    # ----- Sacar un pedido del lote (solo antes de enviarlo) -----
    elif que == "quitar" and lote.estado == "por_revisar":
        if pedido:
            pedido.lote, pedido.folio = None, ""
            pedido.save(update_fields=["lote", "folio"])
            pedido.registrar(f"Quitado del lote {numero}", responsable, "lote")
            messages.info(request, f"Quitaste el pedido {pedido.numero} del lote.")
        if not lote.pedidos.exists():
            lote.delete()
            messages.info(request, f"El lote {numero} quedó vacío y se eliminó.")
            return redirect("lotes:lista")

    # ----- Respuesta de la empresa para un pedido -----
    elif que == "responder" and lote.estado == "enviado":
        respuesta = request.POST.get("respuesta", "")
        if not pedido or respuesta not in ("autorizado", "rechazado"):
            messages.error(request, "Elige el pedido y si la empresa lo autorizó o no.")
            return redirect("lotes:detalle", numero=numero)

        pedido.respuesta_empresa = respuesta
        pedido.save(update_fields=["respuesta_empresa"])
        if respuesta == "autorizado":
            # Vuelve a "recibido": ahora la óptica lo envía a laboratorio. En el
            # historial queda como "autorizado" (la etapa que ve el cliente).
            pedido.estado = "recibido"
            pedido.save(update_fields=["estado"])
            pedido.registrar(f"{empresa} autorizó el descuento", responsable, "autorizado")
            # El cliente se entera por correo (HU19)
            avisado = correos.enviar_aviso_pedido(request, pedido, "autorizado")
            messages.success(request, f"{pedido.numero}: autorizado. Ya puedes enviarlo a laboratorio. "
                             + ("Le avisamos por correo." if avisado else "No pudimos avisarle por correo."))
        else:
            pedido.cambiar_estado("rechazado", f"{empresa} no autorizó el descuento", responsable)
            # El cliente se entera por correo (HU19)
            avisado = correos.enviar_aviso_pedido(request, pedido, "no_autorizado")
            messages.info(request, f"{pedido.numero}: no autorizado. El cliente elegirá en su app si paga el 100 % o cancela. "
                          + ("Le avisamos por correo." if avisado else "No pudimos avisarle por correo: llámalo."))

        # Con todas las respuestas, el lote queda respondido
        if not lote.pedidos.filter(respuesta_empresa="").exists():
            lote.estado, lote.respondido = "respondido", timezone.now()
            lote.save()

    else:
        messages.error(request, "Esa acción no está disponible para este lote.")

    return redirect("lotes:detalle", numero=numero)


# =============================================================================
# PARA IMPRIMIR O GUARDAR EN PDF (HU28, HU37)
# =============================================================================
@solo_personal
def imprimir(request, numero):
    """El lote completo: resumen y una autorización por hoja."""
    lote, pedidos = presentar.lote_dict(buscar_lote_o_404(numero))
    return render(request, "lotes/imprimir.html", {
        "lote": lote,
        "pedidos": pedidos,
        "volver_url": reverse("lotes:detalle", args=[lote["numero"]]),
    })


@solo_personal
def autorizacion(request, numero):
    """La autorización de descuento de un solo pedido (HU37)."""
    pedido = presentar.buscar(numero)
    if pedido is None or not pedido.convenio_id:
        raise Http404("Este pedido no tiene convenio.")
    return render(request, "lotes/autorizacion.html", {
        "pedido": presentar.pedido_dict(pedido),
        "volver_url": reverse("pedidos:personal_detalle", args=[pedido.numero]),
    })


EXTENSIONES_ESCANEADA = ("pdf", "jpg", "jpeg", "png")
TAMANO_ESCANEADA_MB = 5


@solo_personal
def subir_autorizacion(request, numero):
    """Adjunta al pedido la autorización firmada y escaneada (HU37)."""
    pedido = presentar.buscar(numero)
    if pedido is None or not pedido.convenio_id or request.method != "POST":
        raise Http404("Este pedido no tiene convenio.")
    archivo = request.FILES.get("escaneada")
    extension = Path(archivo.name).suffix.lower().lstrip(".") if archivo else ""
    if extension not in EXTENSIONES_ESCANEADA or not contenido_valido(archivo, extension):
        messages.error(request, "Elige la autorización escaneada en PDF, JPG o PNG.")
    elif archivo.size > TAMANO_ESCANEADA_MB * 1024 * 1024:
        messages.error(request, f"El archivo puede pesar hasta {TAMANO_ESCANEADA_MB} MB.")
    else:
        archivo.name = f"{pedido.numero}_{uuid4().hex}.{extension}"     # nombre al azar: trae datos personales
        pedido.autorizacion_escaneada = archivo
        pedido.save(update_fields=["autorizacion_escaneada"])
        pedido.registrar("Se adjuntó la autorización de descuento escaneada", presentar.nombre_de(request.user))
        messages.success(request, "Adjuntaste la autorización escaneada al pedido.")
    return redirect("lotes:autorizacion", numero=pedido.numero)


@solo_personal
def ver_autorizacion(request, numero):
    """La autorización escaneada: solo la ve el personal."""
    pedido = presentar.buscar(numero)
    if pedido is None or not pedido.autorizacion_escaneada:
        raise Http404("Este pedido no tiene la autorización escaneada.")
    return FileResponse(pedido.autorizacion_escaneada.open("rb"))
