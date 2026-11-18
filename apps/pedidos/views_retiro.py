"""Registrar el retiro de los lentes en la óptica (Ciclo 3).

Historias:
    HU16  registrar el retiro y la firma de conformidad presencial.
    HU25  conformidad del titular con firma dibujada, código o QR de la cédula.
    HU26  retiro por un tercero: quién se llevó los lentes y aviso al titular.
    HU30  firma con el QR de la cédula de identidad.

Cómo se usa (personal/<numero>/retiro/, solo pedidos "Listos para retiro"):
    1. Quién retira: el titular u otra persona (nombre, RUT y relación).
    2. Si falta el saldo del 50 %, cómo lo pagó.
    3. Conformidad, de una de estas tres formas:
       - Firma dibujada en la pantalla (js/firma_presupuesto.js).
       - Código de 6 dígitos al correo del titular (correos.py): sirve
         también para que el titular autorice a otra persona.
       - QR de la cédula de quien retira: se escanea con la cámara
         (js/retiro.js) o con un lector, y su RUN debe ser el de quien retira.
    4. "Revisé la cédula de quien retira".
Al registrarlo, el pedido queda "Retirado". Si retiró otra persona, al
titular le llega un correo avisándole.

TEMPORAL (frontend): el retiro se guarda en temporal.py (pedido["retiro"]).
PENDIENTE (backend · Jorge): modelo Retiro (pedido, quién, RUT, relación,
método de conformidad, imagen de la firma, fecha y responsable).
"""

from urllib.parse import parse_qs, urlparse

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse

from apps.usuarios.validadores import normalizar_rut
from apps.usuarios.views import enmascarar_correo

from . import correos, opciones, temporal
from .views_personal import panel_de, solo_personal

# Relación de quien retira con el titular (HU26)
RELACIONES = ["Familiar", "Pareja", "Compañero de trabajo", "Otra"]

METODOS = {"dibujo": "firma dibujada", "codigo": "código por correo", "qr": "QR de la cédula"}


def clave_codigo(numero):
    """Cada pedido tiene su propio código de retiro en la sesión del trabajador."""
    return f"codigo_retiro_{numero}"


def run_del_qr(texto):
    """
    El RUN que trae el QR de la cédula chilena.

    El QR es un enlace del Registro Civil, por ejemplo:
    https://portal.sidiv.registrocivil.cl/docstatus?RUN=15234678-9&type=CEDULA&serial=...
    Devuelve el RUN con puntos y guion, o "" si no se puede leer.
    """
    try:
        run = parse_qs(urlparse(texto.strip()).query).get("RUN", [""])[0]
        return normalizar_rut(run) if run else ""
    except ValidationError:
        return ""


def leer_quien(post):
    """Quién retira (titular o tercero) y los errores de sus datos."""
    quien = "tercero" if post.get("quien") == "tercero" else "titular"
    tercero = {campo: post.get(f"tercero_{campo}", "").strip() for campo in ("nombre", "rut", "relacion")}
    errores = []
    if quien == "tercero":
        if not tercero["nombre"]:
            errores.append("Escribe el nombre de quien retira.")
        try:
            tercero["rut"] = normalizar_rut(tercero["rut"])
        except ValidationError:
            errores.append("Revisa el RUT de quien retira.")
        if tercero["relacion"] not in RELACIONES:
            errores.append("Elige qué relación tiene con el titular.")
    return quien, tercero, errores


@solo_personal
def registrar_retiro(request, numero):
    datos = temporal.leer()
    pedido = temporal.buscar_pedido(datos, numero)
    if pedido is None:
        raise Http404("No encontramos ese pedido.")
    detalle = reverse("pedidos:personal_detalle", args=[numero])
    if pedido["estado"] != "listo":
        messages.info(request, "Solo se registra el retiro de los pedidos listos para retiro.")
        return redirect(detalle)

    titular = pedido["cliente"]
    pago = pedido.get("pago")
    falta_saldo = bool(pago) and not pago.get("saldo_pagado")
    clave = clave_codigo(numero)
    errores = []

    if request.method == "POST":
        quien, tercero, errores = leer_quien(request.POST)
        metodo = request.POST.get("metodo", "dibujo")

        # ----- Enviar (o reenviar) el código al correo del titular -----
        if request.POST.get("accion") in ("enviar_codigo", "reenviar"):
            enviado, mensaje = correos.enviar_codigo(request, clave, titular["correo"], f"confirmar el retiro del pedido {numero}")
            (messages.success if enviado else messages.error)(request, mensaje)
            errores = []            # aún no se registra: solo se pidió el código
            metodo = "codigo"

        # ----- Registrar el retiro -----
        else:
            medio = request.POST.get("medio_saldo", "")
            if falta_saldo and medio not in opciones.MEDIOS_PAGO:
                errores.append(f"Elige cómo pagó el saldo de {pago['saldo_clp']}.")
            if not request.POST.get("cedula_revisada"):
                errores.append("Marca que revisaste la cédula de quien retira.")
            rut_que_retira = tercero["rut"] if quien == "tercero" else titular["rut"]

            if metodo == "dibujo" and not request.POST.get("firma"):
                errores.append("Falta la firma dibujada.")
            elif metodo == "qr":
                run = run_del_qr(request.POST.get("qr_cedula", ""))
                if not run:
                    errores.append("No pudimos leer el QR de la cédula. Escanéalo de nuevo.")
                elif run != rut_que_retira:
                    errores.append(f"La cédula escaneada (RUN {run}) no es de quien retira.")
            elif metodo == "codigo" and not errores:
                correcto, error = correos.comprobar_codigo(request, clave, request.POST.get("codigo", ""))
                if not correcto:
                    errores.append(error)

            if not errores:
                responsable = temporal.nombre_de(request.user)
                if falta_saldo:
                    pago["saldo_pagado"] = f"{temporal.ahora()} · {medio}"
                    temporal.registrar(pedido, f"Saldo de {pago['saldo_clp']} recibido ({medio.lower()})", responsable, "pago_saldo")
                nombre = tercero["nombre"] if quien == "tercero" else titular["nombre"]
                pedido["retiro"] = {
                    "quien": quien,
                    "nombre": nombre,
                    "rut": rut_que_retira,
                    "relacion": tercero["relacion"] if quien == "tercero" else "",
                    "metodo": METODOS[metodo],
                    "fecha": temporal.ahora(),
                    "responsable": responsable,
                }
                pedido["estado"] = "retirado"
                quien_texto = f"{nombre} ({tercero['relacion'].lower()} del titular)" if quien == "tercero" else "el titular"
                temporal.registrar(pedido, f"Retirado por {quien_texto} · conformidad con {METODOS[metodo]}",
                                   responsable, "retirado")
                temporal.guardar(datos)
                # HU26: si retiró otra persona, se le avisa al titular por correo
                if quien == "tercero" and titular.get("correo"):
                    correos.enviar("Retiraron tus lentes · Óptica Amaru", "correos/retiro_tercero.txt",
                                   {"pedido": pedido}, titular["correo"])
                messages.success(request, f"Registraste el retiro del pedido {numero}.")
                return redirect(detalle)
        datos_form = request.POST
    else:
        quien, metodo, datos_form = "titular", "dibujo", {}

    return render(request, "pedidos/personal/retiro.html", {
        "pedido": pedido,
        "panel": panel_de(request.user),
        "titular": titular,
        "correo_enmascarado": enmascarar_correo(titular.get("correo", "")) if titular.get("correo") else "",
        "falta_saldo": falta_saldo,
        "medios_pago": opciones.MEDIOS_PAGO,
        "relaciones": RELACIONES,
        "errores": errores,
        "quien": quien,
        "metodo": metodo,
        "datos": datos_form,
        "codigo_enviado": correos.codigo_enviado(request, clave),
        "segundos_restantes": correos.segundos_restantes(request, clave),
        "segundos_reenvio": correos.segundos_para_reenviar(request, clave),
    })
