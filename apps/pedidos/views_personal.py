"""Pedidos en el panel del personal (Ciclo 2).

Historias: HU10 (crear y gestionar pedidos), HU11 (cambiar y consultar el
estado con fecha, hora y responsable) y HU12 (órdenes de trabajo
compartidas que cualquier trabajador puede seguir).

Lee y guarda en los modelos Pedido, OrdenTrabajo y Pago; cada cambio queda
en HistorialPedido. Las plantillas reciben los diccionarios de presentar.py.
"""

import logging

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import IntegrityError, OperationalError, transaction
from django.db.models import Q, Value
from django.db.models.functions import Concat, Replace
from django.http import Http404
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from urllib.parse import urlencode

from . import correos, opciones, presentar, whatsapp
from .models import OrdenTrabajo, Pago, Pedido, TransicionNoPermitida

registro = logging.getLogger(__name__)


def receta_del_pedido(pedido):
    """La receta del pedido (HU05) como la leen las plantillas, o None."""
    return pedido.receta.como_dict() if pedido.receta else None


def pedido_o_404(numero):
    pedido = presentar.buscar(numero)
    if pedido is None:
        raise Http404("No encontramos ese pedido.")
    return pedido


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
    if actual and actual not in nombres:          # responsable que ya no está activo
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


def filtro_en_bd(filtro):
    """Las condiciones de cada pestaña, para que las filtre MariaDB."""
    if filtro == "abiertos":
        return Q(estado__in=presentar.ESTADOS_ABIERTOS)
    if filtro == "cerrados":
        return Q(estado__in=("retirado", "cancelado"))
    if filtro == "por_cobrar":
        # Pago 50/50 (sin convenio, no cancelado) al que le falta la seña o el saldo
        recibido = lambda tipo: Pago.objects.filter(tipo=tipo, recibido=True).values("pedido_id")
        return (Q(convenio__isnull=True) & ~Q(estado="cancelado")
                & (~Q(pk__in=recibido("sena")) | ~Q(pk__in=recibido("saldo"))))
    if filtro in dict(Pedido.ESTADOS):
        return Q(estado=filtro)
    return Q()                                    # "todos"


def busqueda_en_bd(busqueda):
    """N° del pedido, nombre o RUT del cliente (con o sin puntos) o empresa."""
    texto = busqueda.replace(".", "").strip()
    sin_puntos = lambda campo: Replace(campo, Value("."), Value(""))
    condicion = (Q(nombre_cliente__icontains=busqueda) | Q(nombre_invitado__icontains=busqueda)
                 | Q(rut_cliente__icontains=texto) | Q(rut_invitado__icontains=texto)
                 | Q(rut_encargado__icontains=texto) | Q(convenio__empresa__icontains=busqueda)
                 | Q(factura_razon_social__icontains=busqueda))
    numero = texto.upper().removeprefix("OA-").removeprefix("OA")
    if numero.isdigit():
        condicion |= Q(pk=int(numero))
    return condicion, {
        "nombre_cliente": Concat("cliente__first_name", Value(" "), "cliente__last_name"),
        "nombre_invitado": Concat("invitado__nombres", Value(" "), "invitado__apellidos"),
        "rut_cliente": sin_puntos("cliente__username"),
        "rut_invitado": sin_puntos("invitado__rut"),
        "rut_encargado": sin_puntos("cliente__datos_empresa__encargado_rut"),
    }


# =============================================================================
# LISTA DE PEDIDOS (HU10, HU11)
# Evaluación 4: antes se armaba el diccionario de TODOS los pedidos y se
# filtraba en Python; con 3.000 pedidos y 25 usuarios dejaba de responder.
# Ahora MariaDB filtra y cuenta, y solo se arman los 25 de la página.
# =============================================================================
PEDIDOS_POR_PAGINA = 25


@solo_personal
def lista_pedidos(request):
    filtro = request.GET.get("estado", "abiertos")
    busqueda = request.GET.get("q", "").strip()

    pedidos = Pedido.objects.filter(filtro_en_bd(filtro))
    if busqueda:
        condicion, campos = busqueda_en_bd(busqueda)
        pedidos = pedidos.annotate(**campos).filter(condicion)

    # Cuántos hay en cada filtro (se muestran en las pestañas)
    conteos = {valor: Pedido.objects.filter(filtro_en_bd(valor)).count() for valor, _ in FILTROS}
    pagina = Paginator(presentar.con_todo(pedidos), PEDIDOS_POR_PAGINA).get_page(request.GET.get("pagina"))

    return render(request, "pedidos/personal/lista.html", {
        "pedidos": [presentar.pedido_dict(p) for p in pagina],
        "pagina": pagina,
        "consulta": urlencode({"estado": filtro, **({"q": busqueda} if busqueda else {})}) + "&",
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
    pedido = pedido_o_404(numero)
    datos = presentar.pedido_dict(pedido)
    orden = datos["orden"]
    return render(request, "pedidos/personal/detalle.html", {
        "pedido": datos,
        "receta": receta_del_pedido(pedido),
        "lote": presentar.lote_dict(pedido.lote)[0] if pedido.lote else None,
        "laboratorios": opciones.laboratorios(),
        "medios_pago": opciones.MEDIOS_PAGO,
        "personal": nombres_del_personal(orden["responsable"] if orden else ""),
        # El historial se muestra del más nuevo al más antiguo
        "historial": list(reversed(datos["historial"])),
        "panel": panel_de(request.user),
        # Botón "Avisar por WhatsApp" con el mensaje según el estado (HU19)
        "whatsapp": whatsapp.aviso_whatsapp(request, datos),
    })


def pago_recibido(pedido, tipo, monto, medio, responsable):
    """Deja la seña o el saldo como recibido. Si el cliente ya había avisado
    la seña (en la óptica o con el comprobante), completa ese mismo Pago."""
    Pago.objects.update_or_create(pedido=pedido, tipo=tipo, defaults={
        "monto": monto, "medio": medio, "recibido": True, "fecha": timezone.now(), "registrado_por": responsable,
    })


@solo_personal
def accion_pedido(request, numero):
    """
    Cambios del personal sobre un pedido. Cada uno queda en el historial.

    Evaluación 4 (prueba de estrés): 20 trabajadores pulsando a la vez "Enviar
    a laboratorio" daban 12 errores 500 (orden de trabajo repetida y un
    bloqueo mutuo de MariaDB). Ahora el pedido queda bloqueado mientras se
    procesa (select_for_update) y, si aun así choca, se muestra un mensaje.
    """
    if request.method != "POST":
        return redirect("pedidos:personal_detalle", numero=numero)
    try:
        return procesar_accion(request, numero)
    except (TransicionNoPermitida, IntegrityError, OperationalError) as error:
        registro.warning("Acción simultánea sobre %s: %s", numero, error)
        messages.info(request, "Otro trabajador acaba de actualizar este pedido. Revisa su estado.")
        return redirect("pedidos:personal_detalle", numero=numero)


@transaction.atomic
def procesar_accion(request, numero):
    """La acción de accion_pedido, con el pedido bloqueado hasta terminar."""
    bloqueado = presentar.buscar(numero, Pedido.objects.select_for_update())   # espera su turno
    if bloqueado is None:
        raise Http404("No encontramos ese pedido.")
    pedido = pedido_o_404(numero)
    datos = presentar.pedido_dict(pedido)
    accion = request.POST.get("accion", "")
    responsable = presentar.nombre_de(request.user)
    estado = pedido.estado
    pago = datos["pago"]
    orden = getattr(pedido, "orden", None)

    # ----- Crear la orden de trabajo y enviar a laboratorio (HU11, HU12) -----
    if accion == "enviar_laboratorio" and estado == "recibido":
        # Particular y empresa sin convenio: se fabrica después del adelanto (50 %)
        if pago and pago["estado"] == "falta_adelanto":
            messages.error(request, "Primero registra la seña del 50 %.")
            return redirect("pedidos:personal_detalle", numero=numero)
        laboratorio = request.POST.get("laboratorio", "")
        if laboratorio not in opciones.laboratorios():
            messages.error(request, "Elige el laboratorio que fabricará los lentes.")
            return redirect("pedidos:personal_detalle", numero=numero)
        if orden is None:
            orden = OrdenTrabajo.objects.create(pedido=pedido, laboratorio=laboratorio, responsable=responsable,
                                                observaciones=request.POST.get("observaciones", "").strip())
            pedido.registrar(f"Orden creada · {laboratorio}", responsable, "orden")
        pedido.cambiar_estado("en_laboratorio", f"Enviado a {laboratorio} · {orden.numero}", responsable)
        # El cliente se entera por correo (HU19)
        avisado = correos.enviar_aviso_pedido(request, pedido, "en_laboratorio")
        messages.success(request, f"Creaste la orden {orden.numero} y el pedido quedó en laboratorio. "
                         + ("Avisamos al cliente por correo." if avisado else "No pudimos avisarle por correo."))

    # ----- Volvió del laboratorio -----
    elif accion == "listo" and estado == "en_laboratorio":
        pedido.cambiar_estado("listo", "Lentes listos para retiro", responsable)
        if orden:
            pedido.registrar("Recibida del laboratorio: lentes listos", responsable, "orden")
        # El cliente se entera por correo (HU19)
        avisado = correos.enviar_aviso_pedido(request, pedido, "listo")
        messages.success(request, f"El pedido {numero} quedó listo para retiro. "
                         + ("Avisamos al cliente por correo." if avisado else "No pudimos avisarle por correo: avísale por WhatsApp."))

    # ----- Cancelar (solo antes de fabricar) -----
    elif accion == "cancelar" and estado in ("recibido", "por_autorizar"):
        motivo = request.POST.get("motivo", "").strip()
        pedido.cambiar_estado("cancelado", "Pedido cancelado" + (f": {motivo}" if motivo else ""), responsable)
        avisado = correos.enviar_aviso_pedido(request, pedido, "cancelado", motivo)
        messages.info(request, f"Cancelaste el pedido {numero}. "
                      + ("Avisamos al cliente por correo." if avisado else "No pudimos avisarle por correo."))

    # ----- Orden de trabajo: reasignar, cambiar laboratorio u observaciones (HU12) -----
    elif accion == "orden" and orden:
        cambios = []
        nuevo_responsable = request.POST.get("responsable", orden.responsable)
        nuevo_laboratorio = request.POST.get("laboratorio", orden.laboratorio)
        observaciones = request.POST.get("observaciones", "").strip()
        if nuevo_responsable != orden.responsable:
            cambios.append(f"Reasignada a {nuevo_responsable}")
            orden.responsable = nuevo_responsable
        if nuevo_laboratorio != orden.laboratorio and nuevo_laboratorio in opciones.laboratorios():
            cambios.append(f"Laboratorio cambiado a {nuevo_laboratorio}")
            orden.laboratorio = nuevo_laboratorio
        if observaciones != orden.observaciones:
            cambios.append("Observaciones actualizadas")
            orden.observaciones = observaciones
        if cambios:
            orden.save()
            for texto in cambios:
                pedido.registrar(texto, responsable, "orden")
            messages.success(request, "Guardamos los cambios de la orden de trabajo.")
        else:
            messages.info(request, "No hubo cambios en la orden de trabajo.")

    # ----- Pago 50 % / 50 %: registrar el adelanto o el saldo -----
    elif accion in ("pago_adelanto", "pago_saldo") and pago:
        medio = request.POST.get("medio", "")
        if medio not in opciones.MEDIOS_PAGO:
            messages.error(request, "Elige cómo pagó el cliente.")
        elif accion == "pago_adelanto" and not pago["adelanto_pagado"]:
            pago_recibido(pedido, "sena", pago["adelanto"], medio, responsable)
            pedido.registrar(f"Seña de {pago['adelanto_clp']} recibida ({medio.lower()})", responsable, "pago_adelanto")
            messages.success(request, f"Registraste la seña de {pago['adelanto_clp']}. Ya puedes enviarlo a fabricar.")
        elif accion == "pago_saldo" and pago["adelanto_pagado"] and not pago["saldo_pagado"]:
            pago_recibido(pedido, "saldo", pago["saldo"], medio, responsable)
            pedido.registrar(f"Saldo de {pago['saldo_clp']} recibido ({medio.lower()})", responsable, "pago_saldo")
            messages.success(request, f"Registraste el saldo de {pago['saldo_clp']}. El pedido quedó pagado.")
        else:
            messages.error(request, "Ese pago ya está registrado.")

    # ----- Datos del pedido: N° de boleta y nota interna (HU10) -----
    elif accion == "datos":
        boleta = request.POST.get("boleta", "").strip()
        notas = request.POST.get("notas", "").strip()
        if boleta != pedido.boleta or notas != pedido.notas:
            pedido.boleta, pedido.notas = boleta, notas
            pedido.save(update_fields=["boleta", "notas"])
            pedido.registrar("Datos del pedido actualizados", responsable, "datos")
            messages.success(request, "Guardamos los datos del pedido.")

    else:
        messages.error(request, f"Esa acción ya no está disponible: el pedido está «{datos['estado_texto']}». "
                                "Puede que otro trabajador lo acabe de actualizar.")

    return redirect("pedidos:personal_detalle", numero=numero)


# =============================================================================
# ORDEN DE TRABAJO PARA IMPRIMIR (HU12)
# =============================================================================
@solo_personal
def imprimir_orden(request, numero):
    pedido = pedido_o_404(numero)
    datos = presentar.pedido_dict(pedido)
    if not datos["orden"]:
        raise Http404("Este pedido no tiene orden de trabajo.")
    return render(request, "pedidos/personal/orden_trabajo.html", {
        "pedido": datos,
        "orden": datos["orden"],
        "receta": receta_del_pedido(pedido),
    })
