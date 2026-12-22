"""Solicitar lentes: 3 pasos, firma del presupuesto y confirmación (Ciclo 2).

Historias: HU08 (beneficiario), HU05 (receta), HU09 (solicitar lentes),
HU14 y HU15 (cobertura, cuotas y montos) y HU24 (firmar el presupuesto).

Mientras el cliente avanza, lo que elige va en la sesión
(request.session["solicitud"]); la receta y la carga se guardan en la base
en el paso 1. Al firmar, guardar_pedido() guarda el Pedido con sus líneas,
historial, receta, carga y firma y le da el número (ContadorPedido).
Mis pedidos, el detalle y la seña leen el modelo Pedido (presentar.py arma
lo que muestran las plantillas).
"""

import logging
from pathlib import Path
from uuid import uuid4

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.urls import reverse
from django.views.decorators.cache import never_cache

from apps.catalogo.models import Armazon, ArmazonVariante
from apps.nucleo.archivos import archivo_alterado, contenido_valido
from apps.convenios import areas as areas_convenio   # HU43
from apps.pagos.models import DatosTransferencia
from apps.recetas.forms import BeneficiarioForm, RecetaForm
from apps.recetas.models import un_anio_despues
from apps.usuarios.views import enmascarar_correo

import base64
import binascii
import re

from io import BytesIO
from PIL import Image, UnidentifiedImageError
from .firma import (comprobar_codigo_firma, enviar_codigo_firma, huella_presupuesto, estado_codigo_firma,)
from . import correos, opciones, presentar
from .archivos_firma import carpeta_firmas, firma_integra, guardar_imagen_firma, NOMBRE_FIRMA
from .models import ContadorPedido, HistorialPedido, LineaPedido, Pago, Pedido

registro = logging.getLogger(__name__)


# =============================================================================
# AYUDAS
# =============================================================================
def solo_clientes(vista):
    """Solo clientes con sesión iniciada (el personal recibe 403)."""
    @never_cache
    @login_required(login_url="usuarios:ingresar")
    def envoltura(request, *args, **kwargs):
        if request.user.rol != "cliente":
            raise PermissionDenied
        return vista(request, *args, **kwargs)
    return envoltura


def leer_solicitud(request):
    """Lo que el cliente lleva elegido en esta solicitud (borrador en la sesión hasta firmar)."""
    return request.session.get("solicitud", {})


def guardar_solicitud(request, datos):
    solicitud = leer_solicitud(request)
    solicitud.update(datos)
    request.session["solicitud"] = solicitud


def receta_vigente(usuario, persona):
    """Última receta con menos de un año del titular (persona=None) o de su carga."""
    receta = usuario.recetas.filter(beneficiario=persona).exclude(estado="vencida").first()
    return receta if receta and not receta.esta_vencida() else None


# Lo que se elige en "Receta" del paso 1. "sin_receta": lentes sin graduación,
# se cobra solo el armazón (sin cristal ni tratamientos), como en el pedido de empresa.
RECETAS_PASO_1 = ("guardada", "subir", "sin_receta")
PLAZO_SIN_GRADUACION = "1 día hábil"


def sin_graduacion(solicitud):
    return solicitud.get("receta") == "sin_receta"


def armazon_elegido(request):
    """El armazón de la solicitud. Se elige en el catálogo con ?armazon=<id>."""
    if request.GET.get("armazon"):
        armazon = get_object_or_404(Armazon, pk=request.GET["armazon"], activo=True)
        guardar_solicitud(request, {"armazon_id": armazon.pk})
        return armazon
    armazon_id = leer_solicitud(request).get("armazon_id")
    if armazon_id:
        return Armazon.objects.filter(pk=armazon_id, activo=True).prefetch_related("variantes").first()
    return None


def datos_armazon(armazon, seleccion=None):
    """
    Colores y tallas con stock, para las fichas del paso 2.

    combinaciones: {color: [tallas con stock]}. Evaluación 4 (prueba de
    sistema): la página marcaba el primer color y la primera talla aunque esa
    combinación no existiera, y al continuar salía un error. Ahora se marca
    la elegida si existe o, si no, la primera combinación con stock, y
    js/combinaciones_armazon.js apaga las tallas que no hay en ese color.
    """
    variantes = sorted((v for v in armazon.variantes.all() if v.stock > 0), key=lambda v: (v.color, v.talla))
    combinaciones = {}
    for variante in variantes:
        combinaciones.setdefault(variante.color, []).append(variante.talla)
    seleccion = seleccion or {}
    elegida = (seleccion.get("color"), seleccion.get("talla"))
    if variantes and elegida[1] not in combinaciones.get(elegida[0], []):
        elegida = (variantes[0].color, variantes[0].talla)
    return {
        "combinaciones": combinaciones,
        "color_marcado": elegida[0] if variantes else "",
        "talla_marcada": elegida[1] if variantes else "",
        "pk": armazon.pk,
        "modelo": armazon.modelo,
        "tipo": armazon.get_tipo_uso_display(),
        "certificacion": armazon.certificacion,
        "precio_clp": armazon.precio_clp(),
        "foto": armazon.foto,
        "colores": sorted({v.color for v in variantes}),
        "tallas": sorted({v.talla for v in variantes}),
    }


def armar_resumen(request):
    """Desglose del pedido con la cobertura del convenio (HU14 y HU15)."""
    solicitud = leer_solicitud(request)
    armazon = armazon_elegido(request)
    # Sin graduación: solo el armazón (sin cristal ni tratamientos)
    cristal = None if sin_graduacion(solicitud) else opciones.buscar(opciones.cristales(), solicitud.get("cristal"))
    if not armazon or not (cristal or sin_graduacion(solicitud)):
        return None

    lineas = [(f"Armazón {armazon.modelo} · {solicitud.get('color')} · {solicitud.get('talla')}", armazon.precio)]
    if cristal:
        lineas.append((f"Cristales {cristal['nombre'].lower()}", cristal["precio"]))
        tratamientos = opciones.tratamientos()
        for valor in solicitud.get("tratamientos", []):
            tratamiento = opciones.buscar(tratamientos, valor)
            if tratamiento:
                lineas.append((tratamiento["nombre"], tratamiento["precio"]))

    total = sum(monto for _, monto in lineas)
    # Sin sesión es un invitado (views_invitado.py): pedido particular, sin convenio
    usuario = request.user if request.user.is_authenticated else None
    # Con el convenio vencido se cobra como particular (Usuario.convenio_vigente)
    con_convenio = bool(usuario) and usuario.convenio_vigente() is not None
    # Cobertura (porcentaje o monto fijo) y cuotas del convenio: los define la gerente
    cubre = usuario.convenio.cobertura(total) if con_convenio else 0
    cuotas_maximo = usuario.convenio.cuotas_maximo if con_convenio else 1
    descuento = usuario.convenio.descuento_texto() if con_convenio else ""   # "50 %" o "$30.000"

    # Áreas del sindicato (HU43): si el convenio las tiene, el trabajador elige
    # la suya y se usan su descuento y sus cuotas. Mientras no elija, falta_area.
    areas = areas_convenio.con_textos(areas_convenio.areas_de(usuario.convenio)) if con_convenio else []
    area = next((a for a in areas if a["nombre"] == solicitud.get("area")), None)
    if area:
        cubre = areas_convenio.cobertura(area, total)
        cuotas_maximo = area["cuotas_maximo"]
        descuento = f"{area['nombre']} · {area['descuento_texto']}"
    paga = total - cubre

    return {
        "numero": None,                       # se asigna al firmar (guardar_pedido)
        "con_convenio": con_convenio,
        "empresa": usuario.convenio.empresa if con_convenio else "",
        "lineas": [(texto, opciones.pesos(monto)) for texto, monto in lineas],
        "total_clp": opciones.pesos(total),
        "descuento_texto": descuento,          # "50 %", "$30.000" o "Mantención · 60 %"
        "areas": areas,                        # HU43: áreas del convenio (puede venir vacía)
        "area": area["nombre"] if area else "",
        "falta_area": bool(areas) and not area,
        "cubre": cubre,
        "cubre_clp": opciones.pesos(cubre),
        "paga": paga,
        "paga_clp": opciones.pesos(paga),
        # Sin convenio: 50 % de adelanto y 50 % al retirar
        "adelanto_clp": opciones.pesos(-(-paga * opciones.PORCENTAJE_ADELANTO // 100)),
        "saldo_clp": opciones.pesos(paga - (-(-paga * opciones.PORCENTAJE_ADELANTO // 100))),
        "cuotas_maximo": cuotas_maximo,
        "cuotas_opciones": list(range(1, cuotas_maximo + 1)),
        "cuotas": min(int(solicitud.get("cuotas", 3)), cuotas_maximo),
        "meses_inicio": opciones.meses_inicio(),
        "plazo": cristal["plazo"] if cristal else PLAZO_SIN_GRADUACION,
        "beneficiario": solicitud.get("beneficiario_texto", usuario.get_full_name() if usuario else ""),
        "receta": solicitud.get("receta_texto", "Receta por revisar"),
    }


# =============================================================================
# PASO 1: para quién y receta (HU08, HU05)
# =============================================================================
@solo_clientes
def solicitar_para_quien(request):
    usuario = request.user
    # Empresa sin convenio: pide para varios trabajadores (views_empresa.py)
    if usuario.tipo_cliente == "empresa":
        destino = reverse("pedidos:empresa")
        if request.GET.get("armazon", "").isdigit():
            destino += f"?armazon={request.GET['armazon']}"
        return redirect(destino)
    armazon_elegido(request)            # si viene ?armazon=<id> desde el catálogo
    seleccion = leer_solicitud(request)
    # Volvió del catálogo con el armazón y ya hizo el paso 1: sigue en el paso 2
    if request.method == "GET" and request.GET.get("armazon") and seleccion.get("receta") in RECETAS_PASO_1:
        return redirect("pedidos:solicitar_lente")
    formulario = None                   # datos de la otra persona (HU08)

    if request.method == "POST":
        beneficiario = request.POST.get("beneficiario", "titular")
        receta = request.POST.get("receta", "")

        # HU08: datos de la otra persona (si es para el titular no se piden)
        if beneficiario == "otra":
            formulario = BeneficiarioForm(request.POST)

        if formulario and not formulario.is_valid():
            # Se vuelve a mostrar la página con lo escrito y el error bajo cada campo
            seleccion = dict(seleccion, beneficiario="otra")
        elif receta not in RECETAS_PASO_1:
            messages.error(request, "Elige qué receta vas a usar.")
            return redirect("pedidos:solicitar")
        else:
            # Hubo un error en la receta: se vuelve a mostrar la página sin perder lo demás
            seleccion = dict(seleccion, beneficiario=beneficiario)
            # HU05: la receta que se usará es la de quien usará los lentes
            if formulario:
                persona = usuario.beneficiarios.filter(rut=formulario.cleaned_data["rut_beneficiario"]).first()
                nombre = formulario.cleaned_data["nombre_beneficiario"]
            else:
                persona, nombre = None, "ti"
            receta_form = RecetaForm(request.POST, request.FILES) if receta == "subir" else None
            # "Usar la receta cargada": la última vigente de esa persona (una carga nueva aún no tiene)
            usada = receta_vigente(usuario, persona) if receta == "guardada" and (persona or not formulario) else None

            if receta_form and not receta_form.is_valid():
                for errores in receta_form.errors.values():
                    messages.error(request, errores[0])
            elif receta_form and un_anio_despues(receta_form.cleaned_data["fecha_emision"]) < timezone.localdate():
                messages.error(request, "Esa receta tiene más de un año. Necesitas un examen visual nuevo antes de pedir lentes.")
            elif receta == "guardada" and usada is None:
                messages.error(request, f"No tenemos una receta vigente de {nombre}. Sube una foto o PDF de la receta.")
            else:
                # Si la carga ya estaba registrada (mismo RUT) se reutiliza: no se duplica.
                # Para el titular no se crea beneficiario: beneficiario_id queda en None.
                # La carga y la receta quedan en la base; al firmar se enlazan al Pedido (HU10).
                with transaction.atomic():
                    otra_persona = formulario.guardar(usuario) if formulario else None
                    if receta_form:
                        usada = receta_form.guardar(usuario, otra_persona)
                if receta == "sin_receta":
                    receta_texto = "Sin graduación (sin receta)"
                elif receta_form:
                    receta_texto = "Receta subida hoy (por revisar)"
                else:
                    receta_texto = f"Receta emitida el {usada.fecha_emision:%d/%m/%Y}"
                guardar_solicitud(request, {
                    "beneficiario": beneficiario,
                    "beneficiario_id": otra_persona.pk if otra_persona else None,
                    "beneficiario_texto": otra_persona.nombre if otra_persona else f"{usuario.get_full_name()} (titular)",
                    "receta": receta,
                    "receta_id": usada.pk if usada else None,
                    "receta_texto": receta_texto,
                })
                return redirect("pedidos:solicitar_lente")

    else:
        # Al volver desde el paso 2: los datos de la persona que ya había elegido.
        # Se busca entre los beneficiarios del titular (nunca los de otro cliente).
        elegido = usuario.beneficiarios.filter(pk=seleccion.get("beneficiario_id")).first()
        if elegido:
            formulario = BeneficiarioForm(initial={
                "nombre_beneficiario": elegido.nombre,
                "rut_beneficiario": elegido.rut,
                "parentesco": elegido.parentesco,
            })

    ultima = usuario.recetas.filter(beneficiario=None).first()
    return render(request, "pedidos/solicitar_para_quien.html", {
        "form": formulario,
        "titular": {"nombre": usuario.get_full_name(), "rut": usuario.username},
        # La última receta del titular (la que subió en "Mi receta")
        "receta": ultima.como_dict() if ultima else None,
        "parentescos": opciones.PARENTESCOS,
        "seleccion": seleccion,
    })


# =============================================================================
# PASO 2: armazón, cristal y tratamientos (HU09)
# =============================================================================
@solo_clientes
def solicitar_lente(request):
    armazon = armazon_elegido(request)

    if request.method == "POST":
        datos = {
            "color": request.POST.get("color", ""),
            "talla": request.POST.get("talla", ""),
            "cristal": request.POST.get("cristal", ""),
            "tratamientos": request.POST.getlist("tratamientos"),
        }

        variante = None
        if armazon and datos["color"] and datos["talla"]:
            variante = armazon.variantes.filter(
                color=datos["color"],
                talla=datos["talla"],
                stock__gt=0,
            ).first()

        # Sin graduación no se elige cristal ni tratamientos
        sin_cristal = sin_graduacion(leer_solicitud(request))
        if sin_cristal:
            datos.update(cristal="", tratamientos=[])
        if (
            not armazon
            or not (sin_cristal or opciones.buscar(opciones.cristales(), datos["cristal"]))
            or variante is None
        ):
            if armazon and datos["color"] and datos["talla"] and variante is None:
                tallas = datos_armazon(armazon)["combinaciones"].get(datos["color"], [])
                messages.error(request, f"El color {datos['color']} no está en talla {datos['talla']}. "
                                        + (f"Hay en talla {', '.join(tallas)}." if tallas else "Elige otro color."))
            else:
                messages.error(
                    request,
                    "Elige un color y una talla disponibles para ese armazón, además del tipo de cristal.",
                )
            return redirect("pedidos:solicitar_lente")

        guardar_solicitud(request, datos)
        return redirect("pedidos:solicitar_resumen")

    return render(request, "pedidos/solicitar_lente.html", {
        "armazon": datos_armazon(armazon, leer_solicitud(request)) if armazon else None,
        "cristales": opciones.cristales(),
        "tratamientos": opciones.tratamientos(),
        "seleccion": leer_solicitud(request),
        "sin_graduacion": sin_graduacion(leer_solicitud(request)),
        "paso_anterior": reverse("pedidos:solicitar"),
    })


# =============================================================================
# PASO 3: resumen, cobertura y cuotas (HU14, HU15)
# =============================================================================
@solo_clientes
def solicitar_resumen(request):
    pedido = armar_resumen(request)
    if pedido is None:
        return redirect("pedidos:solicitar_lente")

    if request.method == "POST":
        # HU43: elegir o cambiar el área vuelve al resumen con su descuento.
        # También si la cambió sin JavaScript y tocó "Aceptar": así ve el
        # monto correcto antes de firmar.
        area_elegida = request.POST.get("area", "")
        if pedido["areas"] and (request.POST.get("accion") == "area" or area_elegida != pedido["area"]):
            if any(area["nombre"] == area_elegida for area in pedido["areas"]):
                guardar_solicitud(request, {"area": area_elegida})
            elif request.POST.get("accion") != "area":
                messages.error(request, "Elige tu área para ver tu descuento.")
            return redirect("pedidos:solicitar_resumen")

        guardar_solicitud(request, {
            "cuotas": request.POST.get("cuotas", "1"),
            "mes_inicio": request.POST.get("mes_inicio", ""),
        })
        return redirect("pedidos:firmar")

    return render(request, "pedidos/solicitar_resumen.html", {
        "pedido": pedido,
        "paso_anterior": reverse("pedidos:solicitar_lente"),
    })


# =============================================================================
# FIRMAR EL PRESUPUESTO (HU24)
# =============================================================================

def validar_firma_dibujada(valor):
    """Valida el PNG del canvas y devuelve una imagen normalizada."""
    prefijo = "data:image/png;base64,"

    if not isinstance(valor, str) or not valor.startswith(prefijo):
        raise ValidationError("Dibuja tu firma antes de continuar.")

    if len(valor) > 500_000:
        raise ValidationError("La imagen de la firma es demasiado grande.")

    try:
        contenido = base64.b64decode(
            valor[len(prefijo):],
            validate=True,
        )

        with Image.open(BytesIO(contenido)) as imagen:
            if imagen.format != "PNG" or imagen.size != (600, 260):
                raise ValidationError("La imagen de la firma no es válida.")

            imagen.load()
            rgba = imagen.convert("RGBA")

            # El canvas vacío es transparente. También rechazamos
            # imágenes blancas o con una cantidad insignificante de tinta.
            pixeles_visibles = sum(
                1
                for rojo, verde, azul, alfa in rgba.getdata()
                if alfa > 30 and min(rojo, verde, azul) < 230
            )

            if pixeles_visibles < 20:
                raise ValidationError(
                    "El recuadro está vacío o el trazo es demasiado pequeño."
                )

            salida = BytesIO()
            rgba.save(salida, format="PNG")

    except (
        binascii.Error,
        ValueError,
        OSError,
        UnidentifiedImageError,
        Image.DecompressionBombError,
    ) as error:
        raise ValidationError(
            "No pudimos leer tu firma. Bórrala y vuelve a dibujarla."
        ) from error

    return prefijo + base64.b64encode(
        salida.getvalue()
    ).decode("ascii")

@solo_clientes
def firmar_presupuesto(request):
    """Acepta el presupuesto mediante dibujo o código por correo."""
    pedido = armar_resumen(request)

    if pedido is None:
        return redirect("pedidos:solicitar_lente")
    if pedido["falta_area"]:                  # HU43: primero elige su área
        messages.error(request, "Elige tu área para ver tu descuento.")
        return redirect("pedidos:solicitar_resumen")

    huella = huella_presupuesto(request, pedido)
    pendiente = request.session.get("firma_presupuesto", {})

    # Un código solicitado para otro presupuesto no sirve para este.
    if pendiente.get("huella") != huella:
        request.session.pop("firma_presupuesto", None)
        pendiente = {}

    if request.method == "POST":
        accion = request.POST.get("accion", "confirmar")
        metodo_elegido = request.POST.get("metodo", "")
        url_codigo = reverse("pedidos:firmar") + "?metodo=codigo"

        # Solicitar un código no acepta ni crea el pedido.
        if accion == "reenviar":
            enviado, mensaje, registro_id = enviar_codigo_firma(
                request.user.pk,
                huella,
            )

            if enviado:
                request.session["firma_presupuesto"] = {
                    "registro_id": registro_id,
                    "huella": huella,
                }
                messages.success(request, mensaje)
            else:
                messages.error(request, mensaje)

            return redirect(url_codigo)

        if accion != "confirmar":
            messages.error(request, "La acción indicada no es válida.")
            return redirect("pedidos:firmar")

        if metodo_elegido not in ("dibujo", "codigo"):
            messages.error(request, "Selecciona cómo quieres firmar.")
            return redirect("pedidos:firmar")

        destino_error = (
            url_codigo
            if metodo_elegido == "codigo"
            else reverse("pedidos:firmar")
        )

        if request.POST.get("acepto") not in ("on", "1"):
            messages.error(
                request,
                "Marca la casilla para aceptar el presupuesto.",
            )
            return redirect(destino_error)

        solicitud = leer_solicitud(request)
        usuario = request.user

        # Prepara las cuotas antes de consumir el código.
        cuotas = 0

        if pedido["con_convenio"] and pedido["paga"]:
            try:
                cuotas = int(solicitud.get("cuotas", 1))
            except (TypeError, ValueError):
                messages.error(
                    request,
                    "Selecciona una cantidad de cuotas válida.",
                )
                return redirect("pedidos:solicitar_resumen")

            if not 1 <= cuotas <= pedido["cuotas_maximo"]:
                messages.error(
                    request,
                    "Selecciona una cantidad de cuotas válida.",
                )
                return redirect("pedidos:solicitar_resumen")

        firma_imagen = ""
        codigo_firma_id = None

        # Alternativa 1: firma dibujada.
        if metodo_elegido == "dibujo":
            try:
                firma_imagen = validar_firma_dibujada(
                    request.POST.get("firma", "")
                )
            except ValidationError as error:
                messages.error(request, " ".join(error.messages))
                return redirect(destino_error)

            metodo = "firma dibujada"

        # Alternativa 2: código enviado al correo.
        else:
            if not pendiente.get("registro_id"):
                messages.error(
                    request,
                    "Solicita un código para este presupuesto.",
                )
                return redirect(url_codigo)

            correcto, mensaje = comprobar_codigo_firma(
                usuario_id=usuario.pk,
                registro_id=pendiente["registro_id"],
                huella=huella,
                codigo=request.POST.get("codigo", ""),
            )

            if not correcto:
                messages.error(request, mensaje)
                return redirect(url_codigo)

            codigo_firma_id = pendiente["registro_id"]
            metodo = "código por correo"

        # Guarda el pedido (y la firma dibujada como archivo PNG). Si es un
        # segundo envío del mismo pedido, se muestra el que ya se guardó.
        try:
            nuevo = guardar_pedido(
                **datos_pedido_nuevo(request, pedido, solicitud, presentar.nombre_de(usuario)),
                **campos_del_resumen(request, pedido, solicitud),
                firma_imagen=firma_imagen,
                cliente=usuario,
                tipo_cliente="convenio" if pedido["con_convenio"] else "particular",
                beneficiario=usuario.beneficiarios.filter(pk=solicitud.get("beneficiario_id")).first(),
                receta=usuario.recetas.filter(pk=solicitud.get("receta_id")).first(),   # la elegida en el paso 1
                codigo_firma_id=codigo_firma_id,
                presupuesto_huella=huella,
                envio=envio_de(request),
            )
        except PedidoRepetido as repetido:
            return mostrar_pedido_repetido(request, repetido.pedido, "pedidos:enviado")
        # El N° del pedido y su detalle llegan al correo del cliente
        correos.enviar_pedido_recibido(request, nuevo, reverse("pedidos:detalle", args=[nuevo.numero]))
        request.session["pedido_enviado"] = nuevo.numero
        request.session.pop("solicitud", None)
        request.session.pop("firma_presupuesto", None)

        return redirect("pedidos:enviado")

    # Al abrir o recargar, consulta los tiempos reales del servidor.
    estado_codigo = estado_codigo_firma(
        usuario=request.user,
        pendiente=pendiente,
        huella=huella,
    )

    return render(
        request,
        "pedidos/firmar_presupuesto.html",
        {
            "pedido": pedido,
            "titular": {
                "rut": request.user.username,
                "correo_enmascarado": enmascarar_correo(
                    request.user.email
                ),
            },
            "paso_anterior": reverse("pedidos:solicitar_resumen"),
            "envio": codigo_de_envio(),
            "metodo_seleccionado": (
                "codigo"
                if request.GET.get("metodo") == "codigo"
                else "dibujo"
            ),
            **estado_codigo,
        },
    )


# Firmar con código por correo (HU31): el código se guarda en la sesión con esta clave
CODIGO_FIRMA = "codigo_firma"


def revisar_firma(request, correo, volver):
    """
    Lo que se revisa al enviar el formulario de la firma (cliente e invitado).

    - "Enviarme el código" / "Reenviar": envía un código de 6 dígitos al correo.
    - Firmar con código: comprueba el código (5 minutos, 3 intentos).
    - Siempre: la casilla "Acepto" marcada.
    Devuelve una redirección si hay que volver a la firma, o None si todo está bien.
    """
    con_codigo = f"{volver}?metodo=codigo"
    if request.POST.get("accion") in ("enviar_codigo", "reenviar"):
        enviado, mensaje = correos.enviar_codigo(request, CODIGO_FIRMA, correo, "firmar tu presupuesto")
        (messages.success if enviado else messages.error)(request, mensaje)
        return redirect(con_codigo)
    if not request.POST.get("acepto"):
        messages.error(request, "Marca la casilla para aceptar el presupuesto.")
        return redirect(volver)
    if request.POST.get("metodo") == "codigo":
        correcto, error = correos.comprobar_codigo(request, CODIGO_FIRMA, request.POST.get("codigo", ""))
        if not correcto:
            messages.error(request, error)
            return redirect(con_codigo)
    return None


def datos_codigo_firma(request):
    """Para la plantilla de la firma del invitado: qué pestaña abrir y el estado del código."""
    # Mismos nombres que estado_codigo_firma() de firma.py (cliente con cuenta)
    enviado = correos.codigo_enviado(request, CODIGO_FIRMA)
    vigencia = correos.segundos_restantes(request, CODIGO_FIRMA)
    return {
        "metodo_seleccionado": "codigo" if request.GET.get("metodo") == "codigo" else "dibujo",
        "codigo_solicitado": enviado,
        "codigo_disponible": enviado and vigencia > 0,
        "vigencia_codigo": vigencia,
        "espera_reenvio": correos.segundos_para_reenviar(request, CODIGO_FIRMA),
    }


def datos_pedido_nuevo(request, pedido, solicitud, nombre):
    """
    Lo que se guarda del presupuesto firmado (armar_resumen) que no sale de
    campos_del_resumen: estado, plazo, cuotas, líneas e historial.

    Lo usan el cliente con cuenta (firmar_presupuesto) y el invitado
    (views_invitado.firmar_invitado). nombre: quien firmó.
    """
    # Sin monto por pagar (cobertura de 100 %) no hay cuotas
    cuotas = min(int(solicitud.get("cuotas", 1)), pedido["cuotas_maximo"]) if pedido["con_convenio"] and pedido["paga"] else 0
    metodo = "firma dibujada" if request.POST.get("metodo") == "dibujo" else "código por correo"
    return {
        "estado": "por_autorizar" if pedido["con_convenio"] else "recibido",
        "plazo": pedido["plazo"],
        "cuotas": cuotas,
        "mes_inicio": solicitud.get("mes_inicio", "") if cuotas else "",
        "lineas": [{"descripcion": texto, "monto": opciones.pesos_a_numero(monto)} for texto, monto in pedido["lineas"]],
        "historial": [("recibido", "Pedido recibido desde la app", nombre),
                      ("firmado", f"Presupuesto aceptado con {metodo}", nombre)],
    }


def campos_del_resumen(request, pedido, solicitud):
    """Campos de Pedido que salen del resumen (armar_resumen) y de la solicitud
    del cliente con cuenta o del invitado: armazón, cristal, montos y firma."""
    return {
        "variante": ArmazonVariante.objects.filter(armazon_id=solicitud.get("armazon_id"), color=solicitud.get("color"),
                                                   talla=solicitud.get("talla")).first(),
        "cristal": solicitud.get("cristal", ""),
        "total": pedido["cubre"] + pedido["paga"],
        "convenio": request.user.convenio if pedido["con_convenio"] else None,
        "area": pedido["area"],
        "descuento_texto": pedido["descuento_texto"],
        "cubre": pedido["cubre"],
        "metodo_firma": "dibujo" if request.POST.get("metodo") == "dibujo" else "codigo",
    }


def mostrar_pedido_repetido(request, pedido, destino):
    """Segundo envío del mismo pedido: no se crea otro ni se manda otro correo;
    se muestra la página de "pedido enviado" del que ya se guardó."""
    request.session["pedido_enviado"] = pedido.numero
    request.session.pop("solicitud", None)
    messages.info(request, f"Tu pedido {pedido.numero} ya estaba creado: no se duplicó.")
    return redirect(destino)


class PedidoRepetido(Exception):
    """El mismo pedido se envió dos veces seguidas (doble clic o internet lento).
    Trae el pedido que ya se guardó con la primera solicitud."""

    def __init__(self, pedido):
        super().__init__(pedido.numero)
        self.pedido = pedido


def codigo_de_envio():
    """Código al azar para el campo oculto "envio" del formulario que crea el pedido."""
    return uuid4().hex


def envio_de(request):
    """El código "envio" que trae el formulario, o None si no viene uno válido."""
    codigo = request.POST.get("envio", "")
    return codigo if re.fullmatch(r"[0-9a-f]{32}", codigo) else None


def guardar_pedido(lineas, historial, firma_imagen="", **campos):
    """
    Guarda el pedido con sus líneas e historial y le da el número siguiente.

    lineas: campos de cada LineaPedido. historial: (estado, texto, responsable).
    campos: los del modelo Pedido. Devuelve el Pedido.

    Si ya hay un pedido con el mismo código de envío (campos["envio"]: el
    cliente pulsó dos veces "Firmar y enviar" con internet lento), no crea
    otro: lanza PedidoRepetido con el que ya existe. Las vistas lo atrapan y
    muestran ese pedido. La columna es única: la base tampoco dejaría guardarlo.
    """
    # El contador se crea antes, fuera del bloqueo: dos "crear" a la vez sobre
    # una fila que no existe terminan en un bloqueo mutuo (deadlock) de MariaDB.
    try:
        ContadorPedido.objects.get_or_create(pk=1, defaults={"ultimo_numero": 0})
    except IntegrityError:
        pass                                  # otro pedido lo creó en ese instante
    with transaction.atomic():
        # Un pedido a la vez: el contador queda bloqueado hasta terminar
        contador = ContadorPedido.objects.select_for_update().get(pk=1)
        repetido = Pedido.objects.filter(envio=campos["envio"]).first() if campos.get("envio") else None
        if repetido:
            registro.info("Pedido repetido: se devuelve %s en vez de crear otro", repetido.numero)
            raise PedidoRepetido(repetido)

        firma_archivo = guardar_imagen_firma(firma_imagen) if firma_imagen else ""
        ultimo = Pedido.objects.order_by("-pk").values_list("pk", flat=True).first() or 0
        numero = max(contador.ultimo_numero, ultimo) + 1

        nuevo = Pedido.objects.create(pk=numero, firma_archivo=firma_archivo, **campos)
        LineaPedido.objects.bulk_create(LineaPedido(pedido=nuevo, **linea) for linea in lineas)
        HistorialPedido.objects.bulk_create(
            HistorialPedido(pedido=nuevo, estado=estado, texto=texto, responsable=responsable)
            for estado, texto, responsable in historial
        )
        contador.ultimo_numero = numero
        contador.save(update_fields=["ultimo_numero"])
    return nuevo


# =============================================================================
# PEDIDO ENVIADO
# =============================================================================
@solo_clientes
def pedido_enviado(request):
    pedido = presentar.buscar(request.session.get("pedido_enviado", ""), request.user.pedidos.all())
    if not pedido:
        return redirect("usuarios:inicio_cliente")
    return render(request, "pedidos/pedido_enviado.html", {
        "pedido": presentar.pedido_dict(pedido),
        "cuentas_transferencia": DatosTransferencia.activas(),
        "url_estado": reverse("pedidos:detalle", args=[pedido.numero]),
    })


# =============================================================================
# MIS PEDIDOS Y ESTADO DEL PEDIDO (HU13, HU11, HU14)
# =============================================================================
# Etapas del pedido en orden. "autorizado" solo existe con convenio.
ETAPAS = [
    ("recibido", "Pedido recibido"),
    ("firmado", "Presupuesto aceptado"),
    ("autorizado", "Autorizado por tu empresa"),
    ("en_laboratorio", "En laboratorio"),
    ("listo", "Listo para retiro"),
    ("retirado", "Retirado"),
]

# Etapa a la que llega cada estado del pedido (RF11)
ETAPA_DEL_ESTADO = {
    "recibido": "firmado",
    "por_autorizar": "firmado",
    "en_laboratorio": "en_laboratorio",
    "listo": "listo",
    "retirado": "retirado",
}

def mi_pedido(request, numero):
    """El Pedido de este cliente con ese número (404 si es de otro)."""
    pedido = presentar.buscar(numero, request.user.pedidos.all())
    if pedido is None:
        raise Http404("No encontramos ese pedido.")
    return pedido


def buscar_pedido(request, numero):
    return presentar.pedido_dict(mi_pedido(request, numero))


def linea_de_tiempo(pedido):
    """Etapas del pedido marcadas como hecha, actual o pendiente.

    - Las etapas hasta la que alcanzó el estado quedan "hecha".
    - En laboratorio y listo: esa etapa es la "actual" (está pasando ahora).
    - Recibido y por autorizar: la "actual" es la etapa que sigue.
    - No autorizado (estado "rechazado"): la etapa de la empresa se marca
      "no_autorizada" y dice "No autorizado por tu empresa".
    """
    etapas = [e for e in ETAPAS if pedido["con_convenio"] or e[0] != "autorizado"]
    claves = [clave for clave, _ in etapas]
    fechas = {h["estado"]: h["fecha"] for h in pedido.get("historial", [])}

    alcanzada = claves.index(ETAPA_DEL_ESTADO.get(pedido["estado"], "firmado"))
    # Autorizado por la empresa, pero aún sin enviar a laboratorio
    if pedido["estado"] == "recibido" and pedido.get("respuesta_empresa") == "autorizado" and "autorizado" in claves:
        alcanzada = claves.index("autorizado")
    if pedido["estado"] in ("en_laboratorio", "listo"):
        actual = alcanzada
        alcanzada -= 1
    elif pedido["estado"] in ("recibido", "por_autorizar"):
        actual = alcanzada + 1
    else:                                   # retirado, rechazado o cancelado
        actual = None

    resultado = []
    for indice, (clave, texto) in enumerate(etapas):
        if indice <= alcanzada:
            estado = "hecha"
        elif indice == actual:
            estado = "actual"
        else:
            estado = "pendiente"
        fecha = fechas.get(clave, "")
        # La empresa no autorizó: esa etapa se marca en rojo
        if clave == "autorizado" and pedido["estado"] == "rechazado":
            estado, texto, fecha = "no_autorizada", "No autorizado por tu empresa", fechas.get("rechazado", "")
        resultado.append({"clave": clave, "texto": texto, "estado": estado, "fecha": fecha})
    return resultado


@solo_clientes
def mis_pedidos(request):
    return render(request, "pedidos/mis_pedidos.html", {"pedidos": presentar.pedidos_del_cliente(request.user)})


@solo_clientes
def detalle_pedido(request, numero):
    pedido = buscar_pedido(request, numero)

    return render(request, "pedidos/detalle_pedido.html", {
        "pedido": pedido,
        "cuentas_transferencia": DatosTransferencia.activas(),
        "etapas": linea_de_tiempo(pedido),
        "volver_url": reverse("pedidos:mis_pedidos"),
    })


@solo_clientes
def imprimir_pedido(request, numero):
    """Resumen del pedido para descargar o imprimir. No es boleta ni factura."""
    return render(request, "pedidos/imprimir_pedido.html", {"pedido": buscar_pedido(request, numero)})


@solo_clientes
def decidir_rechazado(request, numero):
    """Si la empresa rechaza, el cliente paga el 100 % o cancela (HU11, RF11)."""
    if request.method != "POST":
        return redirect("pedidos:detalle", numero=numero)
    pedido = mi_pedido(request, numero)
    if pedido.estado != "rechazado":
        return redirect("pedidos:detalle", numero=numero)

    # La decisión queda en HistorialPedido con fecha, hora y nombre
    nombre = presentar.nombre_de(request.user)
    if request.POST.get("decision") == "pagar_total":
        # Sin convenio: paga el total con la seña del 50 % (tipo_cliente queda como se firmó)
        with transaction.atomic():
            pedido.validar_transicion("recibido")
            pedido.estado, pedido.convenio, pedido.cubre, pedido.cuotas = "recibido", None, 0, 0
            pedido.descuento_texto = pedido.mes_inicio = ""
            pedido.save(update_fields=["estado", "convenio", "cubre", "cuotas", "descuento_texto", "mes_inicio"])
            pedido.registrar("El cliente pagará el 100 %", nombre, "pago_total")
        messages.success(request, "Listo: pagarás el valor completo y la óptica sigue con tu pedido.")
    elif request.POST.get("decision") == "cancelar":
        pedido.cambiar_estado("cancelado", "El cliente canceló el pedido", nombre)
        messages.info(request, "Cancelamos tu pedido.")
    return redirect("pedidos:detalle", numero=numero)


# =============================================================================
# SEÑA DEL 50 % (particular y empresa sin convenio)
# El cliente elige cómo pagará la seña:
#   - "presencial": paga en la óptica dentro de 5 días hábiles. Queda una nota
#     en el historial para que el personal lo tenga presente.
#   - "comprobante": transfiere y sube el comprobante (foto o PDF).
# Si no elige nada ("lo haré después"), el pedido queda con la seña pendiente
# y se le recuerda en Inicio y en Mis pedidos.
# Se guarda como un Pago de la seña con recibido=False (y el archivo en
# multimedia/comprobantes/); el personal lo completa al registrar la seña.
# =============================================================================
@solo_clientes
def elegir_pago(request, numero):
    if request.method != "POST":
        return redirect("pedidos:detalle", numero=numero)
    pedido = mi_pedido(request, numero)
    # Siempre vuelve al estado del pedido (ahí se ve lo que eligió)
    volver = reverse("pedidos:detalle", args=[numero])
    return registrar_pago(request, pedido, presentar.nombre_de(request.user), volver)


def registrar_pago(request, pedido, nombre, volver):
    """
    Guarda cómo pagará la seña: en la óptica o con el comprobante de la transferencia.

    La usan elegir_pago (cliente con cuenta) y views_invitado.pago_invitado.
    pedido: el Pedido. volver: a dónde vuelve.
    """
    pago = presentar.pedido_dict(pedido)["pago"]
    if not pago or pago["estado"] != "falta_adelanto":
        return redirect(volver)

    accion = request.POST.get("accion")
    aviso = {"tipo": "sena", "monto": pago["adelanto"], "recibido": False, "registrado_por": nombre}

    if accion == "presencial":
        Pago.objects.update_or_create(pedido=pedido, tipo="sena", defaults=dict(aviso, comprobante=""))
        pedido.registrar(f"El cliente pagará la seña del 50 % ({pago['adelanto_clp']}) "
                         f"en la óptica, antes del {pago['limite']}", nombre, "pago_presencial")
        messages.success(request, f"Listo. Te esperamos en la óptica antes del {pago['limite']} para pagar la seña.")

    elif accion == "comprobante":
        archivo = request.FILES.get("comprobante")
        extension = Path(archivo.name).suffix.lower().lstrip(".") if archivo else ""
        if not archivo:
            messages.error(request, "Elige la foto o el PDF del comprobante.")
            return redirect(volver)
        if extension not in opciones.EXTENSIONES_COMPROBANTE:
            messages.error(request, "El comprobante debe ser una foto (JPG o PNG) o un PDF.")
            return redirect(volver)
        if archivo.size > opciones.TAMANO_COMPROBANTE_MB * 1024 * 1024:
            messages.error(request, f"El comprobante no puede pesar más de {opciones.TAMANO_COMPROBANTE_MB} MB.")
            return redirect(volver)
        if not contenido_valido(archivo, extension):          # PS-09: no basta la extensión
            messages.error(request, "El archivo no es una foto ni un PDF válido. Sube el comprobante de nuevo.")
            return redirect(volver)
        # Nombre al azar: el comprobante tiene datos bancarios del cliente
        archivo.name = f"{pedido.numero}_{uuid4().hex}.{extension}"
        Pago.objects.update_or_create(pedido=pedido, tipo="sena",
                                      defaults=dict(aviso, medio="Transferencia", comprobante=archivo))
        pedido.registrar(f"El cliente envió el comprobante de la seña ({pago['adelanto_clp']})",
                         nombre, "pago_comprobante")
        messages.success(request, "Recibimos tu comprobante. La óptica lo revisa y empieza a fabricar.")
    return redirect(volver)


@login_required(login_url="usuarios:ingresar")
def ver_comprobante(request, numero):
    """El comprobante solo lo ven el cliente del pedido y el personal de la óptica."""
    pedido = presentar.buscar(numero)
    sena = pedido.pagos.filter(tipo="sena").exclude(comprobante="").first() if pedido else None
    es_dueno = pedido and pedido.cliente_id == request.user.pk
    es_personal = request.user.rol in ("trabajador", "gerente")
    if not sena or not (es_dueno or es_personal):
        raise Http404("No encontramos ese comprobante.")
    return FileResponse(sena.comprobante.open("rb"))


@never_cache
@login_required(login_url="usuarios:ingresar_personal")
def ver_firma_pedido(request, numero):
    """Muestra la imagen únicamente a personal activo de la óptica."""
    if (
        not request.user.is_active
        or request.user.rol not in ("trabajador", "gerente")
    ):
        raise PermissionDenied

    pedido = presentar.buscar(numero)

    if pedido is None:
        raise Http404("No encontramos ese pedido.")

    nombre = pedido.firma_archivo

    # Solo permite nombres generados por guardar_imagen_firma.
    if not re.fullmatch(NOMBRE_FIRMA, nombre):
        raise Http404("Este pedido no tiene una firma dibujada guardada.")

    ruta = carpeta_firmas() / nombre
    if ruta.exists() and not firma_integra(nombre):        # PS-10: la imagen cambió desde que se firmó
        return archivo_alterado(f"firma del pedido {pedido.numero}")

    try:
        archivo = ruta.open("rb")
    except FileNotFoundError:
        raise Http404("No encontramos la imagen de la firma.")

    respuesta = FileResponse(
        archivo,
        content_type="image/png",
    )
    respuesta["Cache-Control"] = "private, no-store"
    respuesta["X-Content-Type-Options"] = "nosniff"
    return respuesta
