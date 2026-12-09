"""Garantías y reclamos de los lentes (HU17 cliente, HU38 personal).

Del cliente:
    garantia/                   sus reclamos y en qué van
    garantia/nueva/             elegir un pedido retirado, el motivo, el
                                detalle y una foto opcional (JPG o PNG)
Del personal:
    personal/garantias/                 lista con filtros (abiertas, en
                                        laboratorio, cerradas, todas)
    personal/garantias/<numero>/        revisar, enviar a laboratorio (con
                                        el folio), recibir del laboratorio,
                                        resolver (con la acción), entregar
                                        (con firma, código o QR) o rechazar
                                        (con el motivo para el cliente)
    garantia/<numero>/foto/<n>/         las fotos (solo el dueño o el personal)

Estados: recibida -> en_revision [-> en_laboratorio -> recibida_laboratorio]
         -> resuelta -> entregada, o rechazada.
Cada paso queda en HistorialGarantia con fecha y responsable.

Modelos: Garantia, HistorialGarantia y ArchivoGarantia (models.py).
Los laboratorios salen del modelo Laboratorio (opciones.laboratorios()).
"""

import calendar
from pathlib import Path
from uuid import uuid4

from django.contrib import messages
from django.core.files.storage import default_storage
from django.db import transaction
from django.http import FileResponse, Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone

from apps.nucleo.archivos import contenido_valido
from apps.usuarios.views import enmascarar_correo

from . import correos, opciones, presentar, whatsapp
from .archivos_firma import guardar_imagen_firma
from .models import ArchivoGarantia, Garantia, HistorialGarantia, Pedido, PoliticaGarantia, Retiro
from .views import solo_clientes
from .views_personal import panel_de, solo_personal
from .views_retiro import METODOS, revisar_conformidad


# Motivos de la ficha de garantía de la óptica (HU17)
MOTIVOS = [
    "Error de graduación",
    "Desprendimiento de tratamiento",
    "Falla de fotocromático",
    "Cristal rayado de fábrica",
    "Error de fabricación",
    "Error de montaje",
    "Armazón defectuoso",
    "Garantía comercial",
    "Otro",
]
MAXIMO_FOTOS = 3

ESTADOS_GARANTIA = dict(Garantia.ESTADOS)
CERRADAS = ("entregada", "rechazada")

# Lo que se hizo con los lentes (HU38)
ACCIONES = [
    "Reparación",
    "Reemplazo de cristal",
    "Reemplazo de armazón",
    "Reembolso",
    "Otro",
]

MESES_GARANTIA = 6          # si la gerente no ha dejado ninguna garantía activa


def meses_garantia():
    """Hasta cuántos meses desde el retiro se puede reclamar: el plazo más largo de las garantías activas."""
    return max(PoliticaGarantia.objects.filter(activa=True).values_list("meses", flat=True), default=MESES_GARANTIA)
FILTROS = [
    ("abiertas", "Abiertas"),
    ("en_laboratorio", "En laboratorio"),
    ("resuelta", "Por entregar"),
    ("cerradas", "Cerradas"),
    ("todas", "Todas"),
]


def _id_desde_numero(numero, prefijo):
    """Convierte "G-0001" u "OA-0005" en su id (1, 5); None si no calza."""
    try:
        inicio, valor = numero.split("-", 1)
        if inicio == prefijo and valor.isdigit():
            return int(valor)
    except (AttributeError, ValueError):
        pass
    return None


def _buscar_garantia(numero):
    """La garantía activa con ese número (G-0001) o None."""
    pk = _id_desde_numero(numero, "G")
    if pk is None:
        return None
    return (
        Garantia.objects
        .filter(pk=pk, activa=True)
        .select_related("pedido", "pedido__cliente", "pedido__invitado")
        .first()
    )


def _hace_meses(fecha, meses):
    """La misma fecha `meses` atrás; si ese día no existe, el último del mes (31/08 → 28/02)."""
    total = fecha.year * 12 + fecha.month - 1 - meses
    anio, mes = divmod(total, 12)
    dia = min(fecha.day, calendar.monthrange(anio, mes + 1)[1])
    return fecha.replace(year=anio, month=mes + 1, day=dia)


def _fecha_texto(fecha):
    """Fecha en hora de Chile como texto: 24/11/2026."""
    if not fecha:
        return ""
    return timezone.localtime(fecha).strftime("%d/%m/%Y")


def _datos_cliente(pedido):
    """Nombre, RUT, correo y teléfono de quien pidió (cliente o invitado)."""
    comprador = pedido.comprador()
    if comprador is None:
        return {"nombre": "", "rut": "", "correo": "", "telefono": ""}

    obtener_nombre = getattr(comprador, "get_full_name", None)
    nombre = obtener_nombre().strip() if obtener_nombre else ""
    nombre = nombre or getattr(comprador, "nombre", "") or getattr(comprador, "username", "")

    return {
        "nombre": nombre,
        "rut": getattr(comprador, "username", "") or getattr(comprador, "rut", ""),
        "correo": getattr(comprador, "email", "") or getattr(comprador, "correo", ""),
        "telefono": getattr(comprador, "telefono", ""),
    }


def _descripcion_pedido(pedido):
    """Las líneas del pedido en una sola frase (armazón · cristales · ...)."""
    lineas = pedido.lineas.all()
    descripcion = " · ".join(linea.descripcion for linea in lineas)
    return descripcion or pedido.cristal or "Lentes"


def _presentar_pedido(pedido):
    """Lo que muestra la plantilla de un pedido retirado: número, detalle y fecha del retiro."""
    return {
        "numero": pedido.numero,
        "descripcion": _descripcion_pedido(pedido),
        "fecha": _fecha_texto(pedido.retiro.fecha),
    }


def _presentar_garantia(garantia):
    """Diccionario con lo que muestran las plantillas de garantías."""
    historial = [
        {
            "texto": paso.texto,
            "fecha": timezone.localtime(paso.fecha).strftime("%d/%m · %H:%M"),
            "responsable": paso.responsable,
            "estado": paso.estado,
        }
        for paso in garantia.historial.all()
    ]

    return {
        "numero": garantia.numero,
        "fecha": _fecha_texto(garantia.creada),
        "pedido": garantia.pedido.numero,
        "descripcion_pedido": _descripcion_pedido(garantia.pedido),
        "cliente": _datos_cliente(garantia.pedido),
        "motivo": garantia.motivo,
        "detalle": garantia.detalle,
        "estado": garantia.estado,
        "estado_texto": ESTADOS_GARANTIA.get(garantia.estado, garantia.estado),
        "abierta": garantia.estado not in CERRADAS,
        "laboratorio": garantia.laboratorio,
        "folio_laboratorio": garantia.folio_laboratorio,
        "enviada_laboratorio": _fecha_texto(garantia.enviada_laboratorio),
        "recibida_laboratorio": _fecha_texto(garantia.recibida_laboratorio),
        "accion": garantia.accion,
        "respuesta": garantia.respuesta,
        "entrega": {
            "metodo": garantia.get_entrega_metodo_display(), "fecha": _fecha_texto(garantia.entregada),
            "responsable": garantia.entregada_por, "serie_cedula": garantia.entrega_serie_cedula,
        } if garantia.entregada else None,
        "foto": garantia.archivos.exists(),
        "fotos": [
            reverse("pedidos:garantia_foto", args=[garantia.numero, indice])
            for indice, _ in enumerate(garantia.archivos.all(), start=1)
        ],
        "historial": historial,
    }


def _registrar(garantia, texto, responsable, estado=""):
    """Agrega un paso al historial y, si se indica, cambia el estado."""
    if estado:
        garantia.estado = estado
        garantia.save(update_fields=["estado"])

    HistorialGarantia.objects.create(
        garantia=garantia,
        estado=estado,
        texto=texto,
        responsable=responsable,
    )


@solo_clientes
def mis_garantias(request):
    """Los reclamos del cliente, del más nuevo al más antiguo (HU17)."""
    registros = (
        Garantia.objects
        .filter(pedido__cliente=request.user, activa=True)
        .select_related("pedido", "pedido__cliente", "pedido__invitado")
        .prefetch_related("historial", "archivos")
        .order_by("-creada")
    )

    return render(request, "garantia/mis_garantias.html", {
        "garantias": [_presentar_garantia(g) for g in registros],
        "meses": meses_garantia(),
        "politicas": PoliticaGarantia.objects.filter(activa=True),
    })


@solo_clientes
def nueva_garantia(request):
    """Formulario del reclamo: solo pedidos del cliente retirados dentro del plazo de garantía."""
    meses = meses_garantia()
    pedidos_retirados = (
        Pedido.objects
        .filter(cliente=request.user, estado="retirado",
                retiro__fecha__gte=_hace_meses(timezone.localtime(), meses))
        .select_related("retiro")
        .prefetch_related("lineas")
        .order_by("-retiro__fecha")
    )
    retirados = [_presentar_pedido(p) for p in pedidos_retirados]
    errores = []

    if request.method == "POST":
        numero_pedido = request.POST.get("pedido", "")
        motivo = request.POST.get("motivo", "")
        detalle = request.POST.get("detalle", "").strip()
        fotos = request.FILES.getlist("foto")[:MAXIMO_FOTOS]

        pedido_pk = _id_desde_numero(numero_pedido, "OA")
        pedido = pedidos_retirados.filter(pk=pedido_pk).first() if pedido_pk else None

        if pedido is None:
            errores.append("Elige el pedido de los lentes con problemas.")
        if motivo not in MOTIVOS:
            errores.append("Elige qué le pasó a tus lentes.")
        if len(detalle) < 10:
            errores.append("Cuéntanos un poco más qué pasó (al menos 10 letras).")

        for foto in fotos:
            foto.extension = Path(foto.name).suffix.lower().lstrip(".")
            if foto.extension not in ("jpg", "jpeg", "png") or not contenido_valido(foto, foto.extension):
                errores.append("Las fotos deben ser imágenes JPG o PNG.")
                break
            if foto.size > opciones.TAMANO_COMPROBANTE_MB * 1024 * 1024:
                errores.append(f"Cada foto puede pesar hasta {opciones.TAMANO_COMPROBANTE_MB} MB.")
                break

        if not errores:
            nombre = _datos_cliente(pedido)["nombre"]

            with transaction.atomic():
                garantia = Garantia.objects.create(
                    pedido=pedido,
                    tipo="garantia",
                    motivo=motivo,
                    detalle=detalle,
                    estado="recibida",
                )
                _registrar(
                    garantia,
                    f"Reclamo recibido desde la app: {motivo.lower()}",
                    nombre,
                    "recibida",
                )

                for foto in fotos:
                    ruta = default_storage.save(f"garantias/{uuid4().hex}.{foto.extension}", foto)
                    ArchivoGarantia.objects.create(
                        garantia=garantia,
                        archivo=ruta,
                        tipo_archivo=foto.extension,
                        tamano=foto.size,
                    )

            # Lo primero: que traiga los lentes a la óptica (correo automático)
            correos.enviar_aviso_garantia(request, _presentar_garantia(garantia), "recibida")
            messages.success(
                request,
                f"Recibimos tu reclamo {garantia.numero}. Trae tus lentes a la óptica para revisarlos: "
                "te enviamos la dirección y el horario a tu correo.",
            )
            return redirect("pedidos:mis_garantias")

    return render(request, "garantia/nueva.html", {
        "retirados": retirados,
        "motivos": MOTIVOS,
        "maximo_fotos": MAXIMO_FOTOS,
        "errores": errores,
        "datos": request.POST,
        "elegido": request.GET.get("pedido", ""),
        "meses": meses,
    })


def ver_foto(request, numero, indice=1):
    """Entrega la foto N° `indice` del reclamo al dueño o al personal; a nadie más."""
    if not request.user.is_authenticated:
        raise Http404("No encontramos esa foto.")

    garantia = _buscar_garantia(numero)
    archivos = list(garantia.archivos.order_by("id")) if garantia else []
    archivo = archivos[indice - 1] if 0 < indice <= len(archivos) else None

    es_dueno = garantia and garantia.pedido.cliente_id == request.user.pk
    es_personal = getattr(request.user, "rol", "") in ("trabajador", "gerente")

    if not garantia or not archivo or not (es_dueno or es_personal):
        raise Http404("No encontramos esa foto.")

    return FileResponse(archivo.archivo.open("rb"))


@solo_personal
def lista_garantias(request):
    """Reclamos de todos los clientes para el personal, con filtros (HU38)."""
    registros = list(
        Garantia.objects
        .filter(activa=True)
        .select_related("pedido", "pedido__cliente", "pedido__invitado")
        .prefetch_related("archivos", "historial")
        .order_by("-creada")
    )
    filtro = request.GET.get("estado", "abiertas")

    def filtrar(valor):
        if valor == "abiertas":
            return [g for g in registros if g.estado not in CERRADAS]
        if valor == "cerradas":
            return [g for g in registros if g.estado in CERRADAS]
        if valor in ("en_laboratorio", "resuelta"):
            return [g for g in registros if g.estado == valor]
        return registros

    return render(request, "garantia/personal_lista.html", {
        "garantias": [_presentar_garantia(g) for g in filtrar(filtro)],
        "filtros": [
            (valor, texto, len(filtrar(valor)))
            for valor, texto in FILTROS
        ],
        "filtro": filtro,
        "panel": panel_de(request.user),
    })


def clave_codigo(numero):
    """Código de la entrega de cada garantía en la sesión del trabajador."""
    return f"codigo_garantia_{numero}"


@solo_personal
def detalle_garantia(request, numero):
    """Ver un reclamo y avanzarlo: revisar, laboratorio, resolver, entregar o rechazar (HU38)."""
    garantia = _buscar_garantia(numero)
    if garantia is None:
        raise Http404("No encontramos ese reclamo.")
    volver = redirect("pedidos:personal_garantia", numero=numero)
    titular = _datos_cliente(garantia.pedido)
    clave = clave_codigo(numero)

    if request.method == "POST":
        accion = request.POST.get("accion", "")
        responsable = presentar.nombre_de(request.user)

        # El código de la entrega va al correo del cliente (no cambia nada en la base)
        if accion in ("enviar_codigo", "reenviar") and garantia.estado == "resuelta":
            enviado, mensaje = correos.enviar_codigo(request, clave, titular["correo"],
                                                     f"confirmar la entrega de la garantía {numero}")
            (messages.success if enviado else messages.error)(request, mensaje)
            return volver

        with transaction.atomic():
            garantia = Garantia.objects.select_for_update().get(pk=garantia.pk)
            estado = garantia.estado

            if accion == "revisar" and estado == "recibida":
                _registrar(garantia, "El cliente trajo los lentes: la óptica los revisa", responsable, "en_revision")
                messages.success(request, "El reclamo quedó en revisión.")

            elif accion == "laboratorio" and estado == "en_revision":
                laboratorio = request.POST.get("laboratorio", "")
                folio = request.POST.get("folio", "").strip()[:30]
                if laboratorio not in opciones.laboratorios() or not folio:
                    messages.error(request, "Elige el laboratorio y escribe el folio que te dio.")
                    return volver
                garantia.laboratorio, garantia.folio_laboratorio = laboratorio, folio
                garantia.enviada_laboratorio = timezone.now()
                garantia.save(update_fields=["laboratorio", "folio_laboratorio", "enviada_laboratorio"])
                _registrar(garantia, f"Enviada al laboratorio {laboratorio} (folio {folio})", responsable,
                           "en_laboratorio")
                messages.success(request, f"Registraste el envío a {laboratorio}.")

            elif accion == "recibir" and estado == "en_laboratorio":
                garantia.recibida_laboratorio = timezone.now()
                garantia.save(update_fields=["recibida_laboratorio"])
                _registrar(garantia, f"Recibida del laboratorio {garantia.laboratorio}", responsable,
                           "recibida_laboratorio")
                messages.success(request, "Registraste que los lentes volvieron del laboratorio.")

            elif accion == "resolver" and estado in ("en_revision", "recibida_laboratorio"):
                hecha = request.POST.get("accion_realizada", "")
                if hecha not in ACCIONES:
                    messages.error(request, "Elige qué se hizo con los lentes.")
                    return volver
                garantia.accion = hecha
                garantia.respuesta = request.POST.get("respuesta", "").strip()
                garantia.save(update_fields=["accion", "respuesta"])
                _registrar(garantia, f"Resuelta: {hecha.lower()}", responsable, "resuelta")
                avisado = correos.enviar_aviso_garantia(request, _presentar_garantia(garantia), "resuelta")
                messages.success(request, "Reclamo resuelto. Cuando el cliente venga, registra la entrega. "
                                 + ("Le avisamos por correo." if avisado else "No pudimos avisarle por correo: avísale por WhatsApp."))

            elif accion == "entregar" and estado == "resuelta":
                metodo = request.POST.get("metodo", "")
                errores = []
                firma, serie = revisar_conformidad(request, metodo, titular["rut"], clave, errores)
                if errores:
                    for error in errores:
                        messages.error(request, error)
                    return volver
                garantia.entrega_metodo, garantia.entrega_serie_cedula = metodo, serie
                garantia.entrega_firma = guardar_imagen_firma(firma) if firma else ""
                garantia.entregada, garantia.entregada_por = timezone.now(), responsable
                garantia.save(update_fields=["entrega_metodo", "entrega_serie_cedula", "entrega_firma",
                                             "entregada", "entregada_por"])
                _registrar(garantia, f"Entregada al cliente · conformidad con {METODOS[metodo]}", responsable,
                           "entregada")
                messages.success(request, f"Registraste la entrega de la garantía {numero}.")

            elif accion == "rechazar" and estado in ("en_revision", "en_laboratorio", "recibida_laboratorio"):
                respuesta = request.POST.get("respuesta", "").strip()
                if not respuesta:
                    messages.error(request, "Explícale al cliente por qué no corresponde la garantía.")
                    return volver
                garantia.respuesta = respuesta
                garantia.save(update_fields=["respuesta"])
                _registrar(garantia, "No corresponde la garantía", responsable, "rechazada")
                avisado = correos.enviar_aviso_garantia(request, _presentar_garantia(garantia), "rechazada")
                messages.success(request, "Registraste que no corresponde la garantía. "
                                 + ("Le avisamos por correo." if avisado else "No pudimos avisarle por correo: avísale por WhatsApp."))

        return volver

    retiro = Retiro.objects.filter(pedido=garantia.pedido).first()
    codigo_enviado = correos.codigo_enviado(request, clave)
    datos_garantia = _presentar_garantia(garantia)
    return render(request, "garantia/personal_detalle.html", {
        "garantia": datos_garantia,
        # Botón "Avisar por WhatsApp" con el mensaje según el estado del reclamo
        "whatsapp": whatsapp.aviso_garantia(request, datos_garantia),
        "pedido": {"retiro": {"fecha": _fecha_texto(retiro.fecha)} if retiro else None},
        "laboratorios": opciones.laboratorios(),
        "acciones": ACCIONES,
        "panel": panel_de(request.user),
        # Conformidad de la entrega (pedidos/personal/_conformidad.html)
        "metodo": "codigo" if codigo_enviado else "dibujo",
        "correo_enmascarado": enmascarar_correo(titular["correo"]) if titular["correo"] else "",
        "codigo_enviado": codigo_enviado,
        "segundos_reenvio": correos.segundos_para_reenviar(request, clave),
        "datos": {},
    })
