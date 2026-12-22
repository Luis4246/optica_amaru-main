"""Recetas: la del cliente (HU05) y la revisión de la óptica (HU06).

Las plantillas reciben cada receta como diccionario (Receta.como_dict).
"""

import logging

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache

from apps.nucleo.archivos import archivo_alterado
from apps.pedidos import correos
from apps.pedidos.views_personal import panel_de, solo_personal

from .forms import GraduacionForm, RecetaForm
from .models import HistorialReceta, Receta, TransicionNoPermitida

registro = logging.getLogger(__name__)

RECETAS_POR_PAGINA = 25     # pendientes en pantalla (Evaluación 4: la lista sin paginar se caía con 3.000)
ULTIMAS_REVISADAS = 20      # "Ya revisadas" muestra solo las más recientes


def mostrar_errores(request, formulario):
    """Un mensaje por campo con error (las plantillas muestran los mensajes arriba)."""
    for errores in formulario.errors.values():
        messages.error(request, errores[0])


# =============================================================================
# MI RECETA (cliente · HU05)
# Aquí el cliente sube SU receta. La de una carga familiar se sube al
# solicitar lentes para esa persona (paso 1).
# =============================================================================
@never_cache
@login_required(login_url="usuarios:ingresar")
def mi_receta(request):
    if request.user.rol != "cliente":
        raise PermissionDenied

    if request.method == "POST":
        formulario = RecetaForm(request.POST, request.FILES)
        if formulario.is_valid():
            formulario.guardar(request.user)
            messages.success(request, "Recibimos tu receta. La óptica revisará su fecha.")
        else:
            mostrar_errores(request, formulario)
        return redirect("recetas:mi_receta")

    receta = request.user.recetas.filter(beneficiario__isnull=True).first()   # la más reciente

    # La última receta de cada carga familiar (para que vea si alguna venció)
    cargas = []
    for beneficiario in request.user.beneficiarios.all():
        ultima = beneficiario.recetas.first()
        if ultima:
            cargas.append({"nombre": beneficiario.nombre, "receta": ultima.como_dict()})

    return render(request, "recetas/mi_receta.html", {
        "receta": receta.como_dict() if receta else None,
        "cargas": cargas,
    })


# =============================================================================
# RECETAS POR REVISAR (personal · HU06)
# La óptica no aprueba ni rechaza la receta: solo revisa que no tenga más
# de un año. Si la tiene, la marca vencida y el cliente debe agendar.
# =============================================================================
@solo_personal
def por_revisar(request):
    """Pendientes de a RECETAS_POR_PAGINA (las más antiguas primero, para
    atenderlas en orden) y las últimas revisadas. Solo se arma el diccionario
    de las recetas que se ven: con miles de recetas la página no se cae."""
    recetas = Receta.objects.select_related("titular", "invitado", "beneficiario", "revisada_por")
    pagina = Paginator(recetas.filter(estado="por_revisar").order_by("subida_en", "pk"),
                       RECETAS_POR_PAGINA).get_page(request.GET.get("pagina"))
    return render(request, "recetas/por_revisar.html", {
        "pendientes": [r.como_dict() for r in pagina],
        "pagina": pagina,
        "total_pendientes": pagina.paginator.count,
        "revisadas": [r.como_dict() for r in recetas.exclude(estado="por_revisar").order_by("-revisada_en", "-pk")[:ULTIMAS_REVISADAS]],
        "panel": panel_de(request.user),
    })


# =============================================================================
# VER EL ARCHIVO DE LA RECETA (dato de salud)
# Solo el titular que la subió y el personal de la óptica. A cualquier otro
# se le responde "no existe", para no revelar que la receta está ahí.
# El archivo está en privado/archivos/recetas/ (sin URL pública): esta vista
# es la única forma de verlo. Cada vez que lo abre el personal queda en el
# registro de actividad (HistorialReceta).
# =============================================================================
@never_cache
@login_required(login_url="usuarios:ingresar")
def ver_receta(request, pk):
    receta = get_object_or_404(Receta, pk=pk)
    es_personal = request.user.rol in ("trabajador", "gerente")
    if receta.titular_id != request.user.pk and not es_personal:
        raise Http404("No encontramos esa receta.")
    # PS-10: si el archivo cambió desde que se subió, no se entrega
    if not receta.archivo_integro():
        return archivo_alterado(f"receta {receta.pk}")
    if es_personal:                       # queda en el registro de actividad: quién vio el dato de salud
        HistorialReceta.anotar(receta, request.user, "Abrió el archivo de la receta")
    # inline: el navegador la abre (PDF o imagen) en vez de descargarla
    respuesta = FileResponse(receta.archivo.open("rb"), filename=receta.nombre_original, as_attachment=False)
    respuesta["X-Content-Type-Options"] = "nosniff"    # el navegador no adivina otro tipo de archivo
    return respuesta


@solo_personal
def guardar_graduacion(request, pk):
    """
    Guarda la graduación que el personal copia de la receta (sale en la orden
    de trabajo, HU12). POST con los campos de GraduacionForm: od_esfera,
    od_cilindro, od_eje, od_adicion, oi_esfera, oi_cilindro, oi_eje,
    oi_adicion y distancia_pupilar (todos opcionales). "volver" es la
    dirección a la que regresa (por defecto, Recetas por revisar).
    """
    volver = request.POST.get("volver", "")
    if not url_has_allowed_host_and_scheme(volver, allowed_hosts={request.get_host()}):
        volver = reverse("recetas:por_revisar")
    if request.method == "POST":
        formulario = GraduacionForm(request.POST, instance=get_object_or_404(Receta, pk=pk))
        if formulario.is_valid():
            formulario.save()
            HistorialReceta.anotar(formulario.instance, request.user, "Copió la graduación")
            messages.success(request, "Guardamos la graduación de la receta.")
        else:
            for campo, errores in formulario.errors.items():
                etiqueta = formulario.fields[campo].label if campo in formulario.fields else ""
                messages.error(request, f"{etiqueta}: {errores[0]}" if etiqueta else errores[0])
    return redirect(volver)


@solo_personal
def marcar_receta(request, pk):
    """Marca la receta como revisada o vencida, con quién y cuándo."""
    if request.method != "POST":
        return redirect("recetas:por_revisar")
    get_object_or_404(Receta, pk=pk)

    estado = request.POST.get("estado")
    if estado not in ("revisada", "vencida"):
        messages.error(request, "Elige si la receta está revisada o vencida.")
        return redirect("recetas:por_revisar")

    # La receta queda bloqueada mientras se marca: si otro trabajador pulsa al
    # mismo tiempo, espera su turno y la encuentra ya marcada (Evaluación 4:
    # 20 clics a la vez mandaban hasta 4 correos al cliente).
    try:
        with transaction.atomic():
            receta = Receta.objects.select_for_update().get(pk=pk)
            recien_vencida = receta.marcar(estado, request.user)
            HistorialReceta.anotar(receta, request.user, f"La marcó {receta.get_estado_display().lower()}")
    except TransicionNoPermitida:
        receta = Receta.objects.get(pk=pk)
        registro.info("Receta %s: no pasa de %s a %s", pk, receta.estado, estado)
        if estado == "revisada" and receta.esta_vencida():
            messages.error(request, "Esta receta tiene más de un año: márcala como vencida.")
        else:
            messages.info(request, f"Esta receta ya estaba {receta.get_estado_display().lower()}: "
                                   "otro trabajador acaba de revisarla.")
        return redirect("recetas:por_revisar")

    nombre = receta.como_dict()["cliente"]
    if estado == "revisada":
        messages.success(request, f"La receta de {nombre} quedó revisada.")
    else:
        # El cliente se entera por correo y en su inicio (HU19). El correo sale
        # después de guardar la marca y una sola vez: solo quien la dejó vencida.
        avisado = recien_vencida and avisar_vencida(request, receta)
        messages.info(request, f"La receta de {nombre} quedó vencida. El cliente verá el aviso para agendar"
                      + (" y le avisamos por correo." if avisado else ", pero no pudimos avisarle por correo."))
    return redirect("recetas:por_revisar")


def avisar_vencida(request, receta):
    """Correo de receta vencida; si no sale, queda en el registro (ISO/IEC 27002 8.15)."""
    if correos.enviar_receta_vencida(request, receta):
        return True
    registro.warning("No se pudo enviar el aviso de receta vencida (receta %s)", receta.pk)
    return False
