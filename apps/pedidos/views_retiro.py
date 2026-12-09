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
         Además marca "Acepto" (HU30). Se guardan el RUN y el N° de serie,
         nunca una imagen de la cédula.
    4. "Revisé la cédula de quien retira".
Al registrarlo, el pedido queda "Retirado". Si retiró otra persona, al
titular le llega un correo avisándole.

Se guarda en el modelo Retiro (la firma dibujada como PNG en privado/firmas/,
igual que la del presupuesto); el saldo que falte, como Pago.
"""

import re
from urllib.parse import parse_qs, urlparse

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import transaction
from django.shortcuts import redirect, render
from django.urls import reverse

from apps.usuarios.validadores import normalizar_rut
from apps.usuarios.views import enmascarar_correo

from . import correos, opciones, presentar
from .archivos_firma import guardar_imagen_firma
from .models import Retiro
from .views import validar_firma_dibujada
from .views_personal import panel_de, pedido_o_404, pago_recibido, solo_personal

# Relación de quien retira con el titular (HU26)
RELACIONES = ["Familiar", "Pareja", "Compañero de trabajo", "Otra"]

METODOS = {"dibujo": "firma dibujada", "codigo": "código por correo", "qr": "QR de la cédula"}


def clave_codigo(numero):
    """Cada pedido tiene su propio código de retiro en la sesión del trabajador."""
    return f"codigo_retiro_{numero}"


def datos_del_qr(texto):
    """Los datos del enlace del QR ({"run": [...], "serial": [...]}, con las claves en minúscula)."""
    try:
        consulta = parse_qs(urlparse(texto.strip()).query)
    except ValueError:
        return {}
    return {clave.lower(): valores for clave, valores in consulta.items()}


def serie_del_qr(texto):
    """El N° de serie de la cédula que trae el QR (…&serial=106123456…), o ""."""
    datos = datos_del_qr(texto)
    for clave in ("serial", "serie", "numero_documento", "docnumber"):
        if datos.get(clave):
            return datos[clave][0][:20]
    return ""


# Un RUN escrito con o sin puntos: 15.234.678-6 o 15234678-6
PATRON_RUN = re.compile(r"(?<![\d.])(\d{1,2}\.?\d{3}\.?\d{3})\s*-\s*([\dkK])(?![\dkK])")


def run_del_qr(texto):
    """
    El RUN que trae el QR de la cédula chilena, con puntos y guion, o "".

    El QR es un enlace del Registro Civil, por ejemplo:
    https://portal.sidiv.registrocivil.cl/docstatus?RUN=15234678-9&type=CEDULA&serial=...
    Por si otro modelo de cédula lo escribe distinto, también acepta
    "run=" o "rut=" en minúscula y, si no, el primer RUN válido que aparezca
    en el texto (el dígito verificador tiene que cuadrar).
    """
    datos = datos_del_qr(texto)
    candidatos = datos.get("run", []) + datos.get("rut", [])
    candidatos += ["-".join(partes) for partes in PATRON_RUN.findall(texto)]
    for candidato in candidatos:
        try:
            return normalizar_rut(candidato)
        except ValidationError:
            continue
    return ""


def revisar_conformidad(request, metodo, rut, clave, errores):
    """
    Revisa la conformidad de quien recibe los lentes (retiro y garantía, HU25, HU30, HU38).
    Agrega a `errores` lo que falte y devuelve (firma dibujada, N° de serie de la cédula).
    El código se comprueba al final para no gastar un intento si hay otros errores.
    """
    firma, serie = "", ""
    if metodo == "dibujo":
        try:
            firma = validar_firma_dibujada(request.POST.get("firma", ""))
        except ValidationError:
            errores.append("Falta la firma dibujada.")
    elif metodo == "qr":
        texto = request.POST.get("qr_cedula", "")
        run = run_del_qr(texto)
        if not run:
            errores.append("No pudimos leer el QR de la cédula. Escanéalo de nuevo.")
        elif run != rut:
            errores.append(f"La cédula escaneada (RUN {run}) no es de quien retira.")
        if not request.POST.get("acepto_qr"):
            errores.append("Quien retira debe marcar que acepta recibir los lentes.")
        serie = serie_del_qr(texto)
    elif metodo == "codigo" and not errores:
        correcto, error = correos.comprobar_codigo(request, clave, request.POST.get("codigo", ""))
        if not correcto:
            errores.append(error)
    elif metodo not in METODOS:
        errores.append("Elige cómo da su conformidad.")
    return firma, serie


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
    modelo = pedido_o_404(numero)
    pedido = presentar.pedido_dict(modelo)
    detalle = reverse("pedidos:personal_detalle", args=[numero])
    if pedido["estado"] != "listo":
        messages.info(request, "Solo se registra el retiro de los pedidos listos para retiro.")
        return redirect(detalle)

    titular = pedido["cliente"]
    pago = pedido["pago"]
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

            firma, serie = revisar_conformidad(request, metodo, rut_que_retira, clave, errores)

            if not errores:
                responsable = presentar.nombre_de(request.user)
                nombre = tercero["nombre"] if quien == "tercero" else titular["nombre"]
                with transaction.atomic():
                    if falta_saldo:
                        pago_recibido(modelo, "saldo", pago["saldo"], medio, responsable)
                        modelo.registrar(f"Saldo de {pago['saldo_clp']} recibido ({medio.lower()})", responsable, "pago_saldo")
                    Retiro.objects.create(
                        pedido=modelo, quien=quien, nombre=nombre, rut=rut_que_retira,
                        relacion=tercero["relacion"] if quien == "tercero" else "", metodo=metodo,
                        firma_archivo=guardar_imagen_firma(firma) if firma else "", serie_cedula=serie,
                        responsable=responsable,
                    )
                    quien_texto = f"{nombre} ({tercero['relacion'].lower()} del titular)" if quien == "tercero" else "el titular"
                    modelo.cambiar_estado("retirado", f"Retirado por {quien_texto} · conformidad con {METODOS[metodo]}",
                                          responsable)
                # HU26: si retiró otra persona, se le avisa al titular por correo
                if quien == "tercero" and titular["correo"]:
                    correos.enviar("Retiraron tus lentes · Óptica Amaru", "correos/retiro_tercero.txt",
                                   {"pedido": presentar.pedido_dict(presentar.buscar(numero))}, titular["correo"])
                messages.success(request, f"Registraste el retiro del pedido {numero}.")
                return redirect(detalle)
        datos_form = request.POST
    else:
        quien, metodo, datos_form = "titular", "dibujo", {}

    return render(request, "pedidos/personal/retiro.html", {
        "pedido": pedido,
        "panel": panel_de(request.user),
        "titular": titular,
        "correo_enmascarado": enmascarar_correo(titular["correo"]) if titular["correo"] else "",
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
