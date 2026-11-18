"""Modo invitado: pedir lentes o revisar el estado de un pedido SIN crear una cuenta.

Historias: HU32 (modo invitado) y HU39 (consulta de estado sin cuenta).

Desde "Entrar como invitado" (pantalla de ingreso) hay dos caminos:

    Revisar el estado de mi pedido
        invitado/estado/            N° del pedido y RUT de quien lo pidió
        invitado/estado/<numero>/   el estado (la misma pantalla del cliente)
        Se pide también el RUT para que nadie vea un pedido ajeno solo con
        adivinar el número. Si falta la seña, puede elegir cómo pagarla.

    Hacer un pedido
        catálogo (catalogo:listado) -> "Pedir este modelo"
        invitado/pedido/            1. Tus datos, receta y Ley N° 21.719
        invitado/pedido/verificar/  código de 6 dígitos al correo (correos.py)
        invitado/pedido/lente/      2. Tu lente (misma plantilla del cliente)
        invitado/pedido/resumen/    3. Resumen (misma plantilla del cliente)
        invitado/pedido/firmar/     firma del presupuesto
        invitado/pedido/enviado/    N° de seguimiento y crear cuenta
        Al aceptar el presupuesto, el N° del pedido y su detalle llegan a su
        correo (igual que a todos los pedidos).

El invitado pide solo para sí mismo: no hay "para otra persona" (cargas) ni
convenio. Es un pedido particular con la seña del 50 %.

Mientras llena los pasos, los datos del invitado van en la sesión
(request.session["invitado"]) y el archivo de la receta en
multimedia/temporal/recetas_invitado/. Al firmar se guardan en la base de
datos: un ClienteInvitado y su Receta (apps/recetas), que pasa por
"Recetas por revisar" como las demás.
TEMPORAL: el pedido queda en temporal.py con "invitado": True,
"invitado_id" y "receta_id". PENDIENTE (backend · Jorge): modelo Pedido.
"""

from datetime import datetime
from pathlib import Path
from uuid import uuid4

from django import forms
from django.conf import settings
from django.contrib import messages
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.files import File
from django.core.files.storage import default_storage
from django.db import transaction
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache

from apps.pagos.models import DatosTransferencia
from apps.recetas.forms import RecetaForm
from apps.recetas.models import ClienteInvitado, Receta, un_anio_despues
from apps.usuarios.validadores import normalizar_rut
from apps.usuarios.views import enmascarar_correo

from . import correos, opciones, temporal
from .views import (armar_resumen, armazon_elegido, datos_armazon, datos_codigo_firma, datos_pedido_nuevo,
                    guardar_solicitud, leer_solicitud, linea_de_tiempo, registrar_pago, revisar_firma)


# =============================================================================
# AYUDAS
# =============================================================================
def solo_invitados(vista):
    """
    Solo sin sesión. Quien ya entró con su cuenta va a su propio inicio:
    el cliente pide desde "Solicitar lentes" y el personal no pide lentes.
    """
    @never_cache
    def envoltura(request, *args, **kwargs):
        if request.user.is_authenticated:
            destino = "usuarios:inicio_cliente" if request.user.rol == "cliente" else "usuarios:ingresar_personal"
            return redirect(destino)
        # El catálogo usa esta marca para volver al inicio del invitado
        request.session["modo_invitado"] = True
        return vista(request, *args, **kwargs)
    return envoltura


def datos_invitado(request):
    """Los datos que el invitado escribió en el paso 1 (TEMPORAL: sesión), o None."""
    return request.session.get("invitado")


def invitado_verificado(request):
    """
    Los datos del invitado si ya verificó su correo, o la página a la que debe ir:
    sin datos al paso 1; con datos pero sin verificar, a verificar el correo.
    Devuelve (datos, None) o (None, redirección).
    """
    invitado = datos_invitado(request)
    if invitado is None:
        return None, redirect("pedidos:invitado_pedido")
    if not invitado.get("correo_verificado"):
        return None, redirect("pedidos:invitado_verificar")
    return invitado, None


def pedidos_verificados(request):
    """N° de los pedidos que este invitado puede ver: los que pidió o consultó con su RUT."""
    return request.session.get("invitado_pedidos", [])


def recordar_pedido(request, numero):
    """Deja ver ese pedido en esta sesión (después de comprobar el RUT o de pedirlo)."""
    numeros = pedidos_verificados(request)
    if numero not in numeros:
        request.session["invitado_pedidos"] = [*numeros, numero]


# =============================================================================
# FORMULARIOS
# =============================================================================
class DatosInvitadoForm(forms.Form):
    """Mini registro del invitado: sus datos de contacto y la Ley N° 21.719."""

    nombres = forms.CharField(max_length=60, error_messages={"required": "Ingresa tus nombres."})
    apellidos = forms.CharField(max_length=60, error_messages={"required": "Ingresa tus apellidos."})
    rut = forms.CharField(max_length=12, error_messages={"required": "Ingresa tu RUT."})
    correo = forms.EmailField(error_messages={"required": "Ingresa tu correo.",
                                              "invalid": "Revisa tu correo, por ejemplo nombre@correo.cl."})
    telefono = forms.CharField(max_length=15, error_messages={"required": "Ingresa tu teléfono."})
    # Ley N° 21.719: toma de conocimiento de cómo se usan sus datos (HU27)
    acepto_datos = forms.BooleanField(error_messages={"required": "Marca la casilla para continuar."})

    def clean_rut(self):
        """Valida el dígito verificador y lo deja con puntos y guion."""
        try:
            return normalizar_rut(self.cleaned_data["rut"])
        except ValidationError:
            raise forms.ValidationError("Revisa tu RUT, por ejemplo 15.234.678-9.")


class ConsultaEstadoForm(forms.Form):
    """N° del pedido y RUT de quien lo pidió (HU39)."""

    numero = forms.CharField(max_length=10, error_messages={"required": "Ingresa el N° de tu pedido."})
    rut = forms.CharField(max_length=12, error_messages={"required": "Ingresa tu RUT."})

    def clean_numero(self):
        """Acepta "oa-8", "OA 0008" u "8" y lo deja como OA-0008."""
        numero = self.cleaned_data["numero"].upper().replace("OA", "").replace("-", "").replace(" ", "")
        if not numero.isdigit():
            raise forms.ValidationError("El N° del pedido es como OA-0008.")
        return f"OA-{int(numero):04d}"

    def clean_rut(self):
        try:
            return normalizar_rut(self.cleaned_data["rut"])
        except ValidationError:
            raise forms.ValidationError("Revisa el RUT, por ejemplo 15.234.678-9.")


# =============================================================================
# INICIO DEL INVITADO: dos caminos
# =============================================================================
@solo_invitados
def inicio_invitado(request):
    return render(request, "invitado/inicio.html")


# =============================================================================
# REVISAR EL ESTADO DE UN PEDIDO (HU39)
# =============================================================================
# Los N° de pedido son correlativos: sin un tope se podrían probar RUT hasta
# acertar. Después de 5 consultas fallidas, esa conexión espera 15 minutos.
# ponytail: cuenta por IP en la caché de Django (en memoria, por proceso).
# Si el sitio se publica detrás de un proxy o con varios procesos, usar una
# caché compartida y la IP real del visitante.
MAX_CONSULTAS_FALLIDAS = 5
ESPERA_CONSULTAS_MINUTOS = 15


@solo_invitados
def consultar_estado(request):
    form = ConsultaEstadoForm(request.POST or None)
    clave = f"consultas_fallidas:{request.META.get('REMOTE_ADDR')}"
    fallidas = cache.get(clave, 0)

    if request.method == "POST" and fallidas >= MAX_CONSULTAS_FALLIDAS:
        # No se busca nada: ni el dato correcto sirve hasta que pase la espera
        form.add_error(None, f"Hiciste demasiados intentos. Espera {ESPERA_CONSULTAS_MINUTOS} minutos y vuelve a probar.")
    elif form.is_valid():
        numero, rut = form.cleaned_data["numero"], form.cleaned_data["rut"]
        pedido = temporal.buscar_pedido(temporal.leer(), numero)
        # El mismo mensaje si no existe o si el RUT no coincide: no se revela nada del pedido
        if pedido is None or pedido["cliente"]["rut"] != rut:
            cache.set(clave, fallidas + 1, ESPERA_CONSULTAS_MINUTOS * 60)
            form.add_error(None, "No encontramos un pedido con ese número y RUT. Revisa los datos.")
        else:
            recordar_pedido(request, numero)
            return redirect("pedidos:invitado_estado_pedido", numero=numero)

    return render(request, "invitado/estado.html", {"form": form})


@solo_invitados
def estado_pedido(request, numero):
    """El estado del pedido con la misma pantalla del cliente (detalle_pedido.html)."""
    if numero not in pedidos_verificados(request):
        return redirect("pedidos:invitado_estado")
    pedido = temporal.buscar_pedido(temporal.leer(), numero)
    if pedido is None:
        raise Http404("No encontramos ese pedido.")

    return render(request, "pedidos/detalle_pedido.html", {
        "pedido": pedido,
        "cuentas_transferencia": DatosTransferencia.activas(),
        "etapas": linea_de_tiempo(pedido),
        # Para que la plantilla del cliente lleve al invitado a sus propias páginas
        "invitado": True,
        "volver_url": reverse("pedidos:invitado_estado"),
        "url_inicio": reverse("pedidos:invitado"),
        "url_pago": reverse("pedidos:invitado_pago", args=[numero]),
    })


@solo_invitados
def pago_invitado(request, numero):
    """Pagar la seña en la óptica o subir el comprobante (igual que el cliente, views.registrar_pago)."""
    volver = reverse("pedidos:invitado_estado_pedido", args=[numero])
    if request.method != "POST" or numero not in pedidos_verificados(request):
        return redirect(volver)
    datos = temporal.leer()
    pedido = temporal.buscar_pedido(datos, numero)
    if pedido is None:
        raise Http404("No encontramos ese pedido.")
    return registrar_pago(request, datos, pedido, pedido["cliente"]["nombre"], volver)


# =============================================================================
# HACER UN PEDIDO · PASO 1: tus datos, receta y Ley N° 21.719
# =============================================================================
@solo_invitados
def datos_pedido(request):
    armazon = armazon_elegido(request)            # viene del catálogo con ?armazon=<id>
    if armazon is None:
        messages.info(request, "Primero elige el armazón que quieres en el catálogo.")
        return redirect("catalogo:listado")

    guardados = datos_invitado(request) or {}
    form = DatosInvitadoForm(request.POST or None, initial=guardados)
    receta_form = RecetaForm(request.POST, request.FILES) if request.method == "POST" else None
    # Si vuelve desde el paso 2 ya tiene una receta subida: no se le pide de nuevo
    ya_tiene_receta = bool(guardados.get("receta_ruta"))
    sube_receta = request.method == "POST" and (not ya_tiene_receta or request.FILES.get("archivo_receta"))

    if request.method == "POST":
        datos_ok = form.is_valid()
        receta_ok = receta_form.is_valid() if sube_receta else True
        if sube_receta and not receta_ok:
            for errores in receta_form.errors.values():
                messages.error(request, errores[0])
        elif sube_receta and un_anio_despues(receta_form.cleaned_data["fecha_emision"]) < timezone.localdate():
            receta_ok = False
            messages.error(request, "Esa receta tiene más de un año. Necesitas un examen visual nuevo antes de pedir lentes.")

        if datos_ok and receta_ok:
            invitado = {campo: form.cleaned_data[campo] for campo in ("nombres", "apellidos", "rut", "correo", "telefono")}
            # Ley N° 21.719: qué versión del aviso leyó y cuándo
            invitado.update(aviso_version=settings.VERSION_AVISO_DATOS, aviso_fecha=temporal.ahora(),
                            aviso_leido_en=timezone.now().isoformat())
            if sube_receta:
                archivo = receta_form.cleaned_data["archivo_receta"]
                extension = Path(archivo.name).suffix.lower()
                # Nombre al azar: la receta es un dato de salud
                invitado.update(
                    receta_ruta=default_storage.save(f"temporal/recetas_invitado/{uuid4().hex}{extension}", archivo),
                    receta_nombre=archivo.name,
                    receta_fecha=receta_form.cleaned_data["fecha_emision"].strftime("%d/%m/%Y"),
                )
            else:
                invitado.update({clave: guardados[clave] for clave in ("receta_ruta", "receta_nombre", "receta_fecha")})
            # El correo verificado se mantiene si no lo cambió al volver
            invitado["correo_verificado"] = bool(guardados.get("correo_verificado")) and guardados.get("correo") == invitado["correo"]
            invitado["correo_verificado_en"] = guardados.get("correo_verificado_en") if invitado["correo_verificado"] else None
            request.session["invitado"] = invitado
            guardar_solicitud(request, {
                "beneficiario": "titular",
                "beneficiario_texto": f"{invitado['nombres']} {invitado['apellidos']}",
                "receta": "subir",
                "receta_texto": "Receta subida hoy (por revisar)",
            })
            if invitado["correo_verificado"]:
                return redirect("pedidos:invitado_lente")

            # Correo nuevo: se le envía un código (si cambió el correo, sin esperar el minuto)
            if guardados.get("correo") != invitado["correo"]:
                request.session.pop("codigo_invitado", None)
            enviado, mensaje = correos.enviar_codigo_invitado(request, invitado["correo"])
            (messages.success if enviado else messages.error)(request, mensaje)
            return redirect("pedidos:invitado_verificar")

    return render(request, "invitado/datos.html", {
        "form": form,
        "armazon": datos_armazon(armazon),
        "receta_guardada": guardados if ya_tiene_receta else None,
        "fecha_receta": request.POST.get("fecha_emision", ""),
    })


# =============================================================================
# VERIFICAR EL CORREO (código de 6 dígitos, como al crear una cuenta)
# =============================================================================
@solo_invitados
def verificar_correo(request):
    invitado = datos_invitado(request)
    if invitado is None:
        return redirect("pedidos:invitado_pedido")
    if invitado.get("correo_verificado"):
        return redirect("pedidos:invitado_lente")

    if request.method == "POST":
        if request.POST.get("accion") == "reenviar":
            enviado, mensaje = correos.enviar_codigo_invitado(request, invitado["correo"])
            (messages.success if enviado else messages.error)(request, mensaje)
            return redirect("pedidos:invitado_verificar")

        correcto, error = correos.comprobar_codigo_invitado(request, request.POST.get("codigo", ""))
        if correcto:
            invitado["correo_verificado"] = True
            invitado["correo_verificado_en"] = timezone.now().isoformat()
            request.session["invitado"] = invitado
            messages.success(request, "Listo, verificamos tu correo.")
            return redirect("pedidos:invitado_lente")
        messages.error(request, error)
        return redirect("pedidos:invitado_verificar")

    return render(request, "invitado/verificar.html", {
        "correo_enmascarado": enmascarar_correo(invitado["correo"]),
        "segundos_restantes": correos.segundos_restantes(request),
        "segundos_reenvio": correos.segundos_para_reenviar(request),
    })


# =============================================================================
# PASO 2 Y 3: las mismas pantallas del cliente (solicitar_lente y resumen)
# =============================================================================
@solo_invitados
def lente_invitado(request):
    invitado, volver = invitado_verificado(request)
    if volver:
        return volver
    armazon = armazon_elegido(request)

    if request.method == "POST":
        datos = {
            "color": request.POST.get("color", ""),
            "talla": request.POST.get("talla", ""),
            "cristal": request.POST.get("cristal", ""),
            "tratamientos": request.POST.getlist("tratamientos"),
        }
        if not armazon or not datos["color"] or not datos["talla"] or not opciones.buscar(opciones.CRISTALES, datos["cristal"]):
            messages.error(request, "Elige el armazón, el color, la talla y el tipo de cristal.")
            return redirect("pedidos:invitado_lente")
        guardar_solicitud(request, datos)
        return redirect("pedidos:invitado_resumen")

    return render(request, "pedidos/solicitar_lente.html", {
        "armazon": datos_armazon(armazon) if armazon else None,
        "cristales": opciones.CRISTALES,
        "tratamientos": opciones.TRATAMIENTOS,
        "seleccion": leer_solicitud(request),
        "paso_anterior": reverse("pedidos:invitado_pedido"),
        "invitado": True,
    })


@solo_invitados
def resumen_invitado(request):
    invitado, volver = invitado_verificado(request)
    if volver:
        return volver
    pedido = armar_resumen(request)
    if pedido is None:
        return redirect("pedidos:invitado_lente")

    if request.method == "POST":
        return redirect("pedidos:invitado_firmar")

    return render(request, "pedidos/solicitar_resumen.html", {
        "pedido": pedido,
        "paso_anterior": reverse("pedidos:invitado_lente"),
        "invitado": True,
    })


# =============================================================================
# FIRMAR EL PRESUPUESTO Y PEDIDO ENVIADO
# =============================================================================
def guardar_invitado(invitado):
    """
    Pasa a la base de datos lo que el invitado llenó en la sesión: crea su
    ClienteInvitado y su Receta (con el archivo que subió en el paso 1) y
    borra el archivo temporal. Devuelve (persona, receta).
    """
    ahora = timezone.now().isoformat()
    with transaction.atomic():
        persona = ClienteInvitado.objects.create(
            nombres=invitado["nombres"], apellidos=invitado["apellidos"], rut=invitado["rut"],
            correo=invitado["correo"], telefono=invitado["telefono"],
            correo_verificado_en=datetime.fromisoformat(invitado.get("correo_verificado_en") or ahora),
            datos_personales_version=invitado["aviso_version"],
            datos_personales_leidos_en=datetime.fromisoformat(invitado.get("aviso_leido_en") or ahora),
        )
        with default_storage.open(invitado["receta_ruta"], "rb") as archivo:
            receta = Receta.objects.create(
                invitado=persona,
                archivo=File(archivo, name=invitado["receta_nombre"]),
                fecha_emision=datetime.strptime(invitado["receta_fecha"], "%d/%m/%Y").date(),
            )
    default_storage.delete(invitado["receta_ruta"])
    return persona, receta



@solo_invitados
def firmar_invitado(request):
    invitado, volver = invitado_verificado(request)
    if volver:
        return volver
    pedido = armar_resumen(request)
    if pedido is None:
        return redirect("pedidos:invitado_lente")

    if request.method == "POST":
        # Código por correo (HU31): enviarlo o comprobarlo antes de guardar
        problema = revisar_firma(request, invitado["correo"], reverse("pedidos:invitado_firmar"))
        if problema:
            return problema

        persona, receta = guardar_invitado(invitado)
        cliente = {"nombre": persona.get_full_name(), "rut": persona.rut, "correo": persona.correo,
                   "domicilio": "", "telefono": persona.telefono}
        nuevo = temporal.agregar_pedido(datos_pedido_nuevo(
            request, pedido, leer_solicitud(request), cliente,
            receta=receta.nombre_original,
            receta_id=receta.pk,
            invitado=True,                                  # sin cuenta (lo ve el personal)
            invitado_id=persona.pk,
            aviso_datos={"version": invitado["aviso_version"], "fecha": invitado["aviso_fecha"]},
        ))
        # La receta ya está en la base de datos: si pide otra vez, sube una nueva
        for clave in ("receta_ruta", "receta_nombre", "receta_fecha"):
            invitado.pop(clave)
        request.session["invitado"] = invitado
        recordar_pedido(request, nuevo["numero"])
        # El N° del pedido y su detalle llegan a su correo; sin cuenta, el
        # enlace lleva a "Ver el estado" (N° del pedido y RUT)
        correos.enviar_pedido_recibido(request, nuevo, reverse("pedidos:invitado_estado"))
        request.session["pedido_enviado"] = nuevo
        request.session.pop("solicitud", None)
        return redirect("pedidos:invitado_enviado")

    return render(request, "pedidos/firmar_presupuesto.html", {
        "pedido": pedido,
        "titular": {"rut": invitado["rut"], "correo_enmascarado": enmascarar_correo(invitado["correo"])},
        "paso_anterior": reverse("pedidos:invitado_resumen"),
        **datos_codigo_firma(request),
    })


@solo_invitados
def enviado_invitado(request):
    pedido = request.session.get("pedido_enviado")
    if not pedido:
        return redirect("pedidos:invitado")
    pedido = temporal.buscar_pedido(temporal.leer(), pedido["numero"]) or pedido
    return render(request, "pedidos/pedido_enviado.html", {
        "pedido": pedido,
        "cuentas_transferencia": DatosTransferencia.activas(),
        "invitado": True,
        "url_estado": reverse("pedidos:invitado_estado_pedido", args=[pedido["numero"]]),
        "url_inicio": reverse("pedidos:invitado"),
        "url_pago": reverse("pedidos:invitado_pago", args=[pedido["numero"]]),
    })
