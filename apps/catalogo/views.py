"""Catálogo de armazones (HU34 a HU36)."""

from django.contrib import messages
from django.db import transaction
from django.db.models import Sum
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.usuarios.decoradores import solo_gerente

from .forms import ArmazonForm, ArmazonVarianteFormSet, BannerForm, CertificacionForm
from .models import MAXIMO_BANNERS, Armazon, ArmazonVariante, Banner, Certificacion


def listado(request):
    """Catálogo visible para todos: solo armazones activos, con filtros (HU34)."""
    armazones = Armazon.objects.filter(activo=True).prefetch_related("variantes")

    tipo = request.GET.get("tipo", "")
    color = request.GET.get("color", "")
    talla = request.GET.get("talla", "")

    if tipo:
        armazones = armazones.filter(tipo_uso=tipo)

    # Van en un solo filter para que el color y la talla sean de la misma variante.
    filtros = {}
    if color:
        filtros["variantes__color"] = color
    if talla:
        filtros["variantes__talla"] = talla
    if filtros:
        armazones = armazones.filter(**filtros).distinct()

    # Los agotados van al final: primero lo que el cliente sí puede pedir.
    # sorted() mantiene el orden por modelo dentro de cada grupo.
    armazones = sorted(armazones, key=lambda armazon: not armazon.tiene_stock())

    opciones = ArmazonVariante.objects.filter(armazon__activo=True)
    contexto = {
        "armazones": armazones,
        "tipos": Armazon.TIPOS_USO,
        "colores": opciones.values_list("color", flat=True).distinct().order_by("color"),
        "tallas": opciones.values_list("talla", flat=True).distinct().order_by("talla"),
        "tipo": tipo,
        "color": color,
        "talla": talla,
    }
    return render(request, "catalogo/listado.html", contexto)


@solo_gerente
def administrar(request):
    """Todos los armazones con su stock total, incluidos los desactivados, con filtros (HU35)."""
    # Coalesce deja en 0 a los armazones sin variantes, que para Sum valen NULL.
    armazones = Armazon.objects.annotate(stock_total=Coalesce(Sum("variantes__stock"), 0))

    tipo = request.GET.get("tipo", "")
    estado = request.GET.get("estado", "")
    stock = request.GET.get("stock", "")
    q = request.GET.get("q", "").strip()

    if tipo:
        armazones = armazones.filter(tipo_uso=tipo)
    if estado in ("activo", "inactivo"):
        armazones = armazones.filter(activo=estado == "activo")
    if stock == "con":
        armazones = armazones.filter(stock_total__gt=0)
    elif stock == "sin":
        armazones = armazones.filter(stock_total=0)
    if q:
        armazones = armazones.filter(modelo__icontains=q)

    # Números del catálogo completo (sin filtros), arriba de la lista
    todos = list(Armazon.objects.annotate(stock_total=Coalesce(Sum("variantes__stock"), 0)))
    cifras = {
        "productos": len(todos),
        "a_la_venta": sum(1 for a in todos if a.activo),
        "con_stock": sum(1 for a in todos if a.activo and a.stock_total > 0),
        "sin_stock": sum(1 for a in todos if a.activo and a.stock_total == 0),
    }

    contexto = {
        "armazones": armazones,
        "cifras": cifras,
        "tipos": Armazon.TIPOS_USO,
        "tipo": tipo,
        "estado": estado,
        "stock": stock,
        "q": q,
    }
    return render(request, "catalogo/administrar.html", contexto)


@solo_gerente
def formulario_armazon(request, pk=None):
    """Agregar o editar un armazón con sus colores y tallas (HU35)."""
    armazon = get_object_or_404(Armazon, pk=pk) if pk else Armazon()

    if request.method == "POST":
        form = ArmazonForm(request.POST, request.FILES, instance=armazon)
        variantes = ArmazonVarianteFormSet(request.POST, instance=armazon)
        # all() valida ambos, para mostrar todos los errores de una vez.
        if all([form.is_valid(), variantes.is_valid()]):
            with transaction.atomic():
                form.save()
                variantes.save()
            messages.success(request, "El armazón se guardó correctamente.")
            return redirect("catalogo:administrar")
    else:
        form = ArmazonForm(instance=armazon)
        variantes = ArmazonVarianteFormSet(instance=armazon)

    contexto = {"form": form, "variantes": variantes, "editando": pk is not None}
    return render(request, "catalogo/formulario_armazon.html", contexto)


@solo_gerente
@require_POST
def cambiar_estado(request, pk):
    """Desactivar o activar un armazón. No se borra, para conservar los pedidos (HU35)."""
    armazon = get_object_or_404(Armazon, pk=pk)
    armazon.activo = not armazon.activo
    armazon.save(update_fields=["activo"])
    estado = "activó" if armazon.activo else "desactivó"
    messages.success(request, f"Se {estado} el armazón {armazon.modelo}.")
    return redirect("catalogo:administrar")


# =============================================================================
# CERTIFICACIONES (Catálogo > Certificaciones · solo gerencia)
# La gerente las agrega, edita, desactiva o elimina; al crear un armazón se
# elige una de la lista (forms.ArmazonForm).
# =============================================================================
@solo_gerente
def certificaciones(request):
    """Lista de certificaciones. POST: agrega una nueva."""
    form = CertificacionForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        nueva = form.save()
        messages.success(request, f"Agregaste la certificación {nueva}.")
        return redirect("catalogo:certificaciones")
    lista = [{"certificacion": c, "armazones": c.armazones_que_la_usan()} for c in Certificacion.objects.all()]
    return render(request, "catalogo/certificaciones.html", {"form": form, "certificaciones": lista})


@solo_gerente
@require_POST
def editar_certificacion(request, pk):
    """Cambia el nombre o el detalle. Los armazones que la usan toman el nombre nuevo."""
    certificacion = get_object_or_404(Certificacion, pk=pk)
    nombre_anterior = certificacion.nombre
    form = CertificacionForm(request.POST, request.FILES, instance=certificacion, prefix=f"c{pk}")
    if form.is_valid():
        with transaction.atomic():
            guardada = form.save()
            if guardada.nombre != nombre_anterior:
                Armazon.objects.filter(certificacion=nombre_anterior).update(certificacion=guardada.nombre)
        messages.success(request, f"Se guardó la certificación {guardada}.")
    else:
        for errores in form.errors.values():
            for error in errores:
                messages.error(request, error)
    return redirect("catalogo:certificaciones")


@solo_gerente
@require_POST
def estado_certificacion(request, pk):
    """Desactivar o activar: la desactivada ya no se ofrece al crear armazones."""
    certificacion = get_object_or_404(Certificacion, pk=pk)
    certificacion.activa = not certificacion.activa
    certificacion.save(update_fields=["activa"])
    messages.success(request, f"Se {'activó' if certificacion.activa else 'desactivó'} {certificacion}.")
    return redirect("catalogo:certificaciones")


@solo_gerente
@require_POST
def eliminar_certificacion(request, pk):
    """Elimina una certificación que ningún armazón usa."""
    certificacion = get_object_or_404(Certificacion, pk=pk)
    usan = certificacion.armazones_que_la_usan()
    if usan:
        cuantos = "1 armazón" if usan == 1 else f"{usan} armazones"
        messages.error(request, f"{certificacion} la usa{'n' if usan != 1 else ''} {cuantos}: "
                                "cámbiala en ellos primero o desactívala.")
    else:
        certificacion.delete()
        messages.success(request, f"Eliminaste la certificación {certificacion.nombre}.")
    return redirect("catalogo:certificaciones")



# =============================================================================
# BANNERS: publicidad de la óptica que ven los clientes (solo gerencia)
# =============================================================================
def ordenar_banners(movido=None, posicion=None):
    """
    Deja las posiciones 1, 2, 3... sin repetir. Si se movió un banner, va en
    "posicion" y los demás se corren; sin posición se queda donde estaba
    (o al final, si es nuevo).
    """
    otros = list(Banner.objects.exclude(pk=getattr(movido, "pk", None)).order_by("orden", "creado"))
    if movido is not None:
        if posicion is None:
            # Donde estaba: delante del primero que tenía su misma posición o una mayor
            posicion = next((n for n, b in enumerate(otros, 1) if b.orden >= movido.orden), len(otros) + 1)
        posicion = min(max(posicion, 1), len(otros) + 1)
        otros.insert(posicion - 1, movido)
    for numero, banner in enumerate(otros, 1):
        if banner.orden != numero:
            Banner.objects.filter(pk=banner.pk).update(orden=numero)


@solo_gerente
def banners(request):
    """Lista de banners. POST: sube uno nuevo (máximo MAXIMO_BANNERS)."""
    lleno = Banner.objects.count() >= MAXIMO_BANNERS
    form = BannerForm(request.POST or None, request.FILES or None)
    if request.method == "POST":
        if lleno:
            messages.error(request, f"Ya hay {MAXIMO_BANNERS} banners, el máximo. Elimina uno para subir otro.")
            return redirect("catalogo:banners")
        if form.is_valid():
            nuevo = form.save(commit=False)
            nuevo.orden = MAXIMO_BANNERS + 1                  # al final mientras se ordena
            nuevo.save()
            ordenar_banners(nuevo, form.cleaned_data["posicion"])
            messages.success(request, f"Agregaste el banner «{nuevo}».")
            return redirect("catalogo:banners")
    lista = [{"banner": b, "form": BannerForm(instance=b, prefix=f"b{b.pk}")} for b in Banner.objects.all()]
    return render(request, "catalogo/banners.html", {
        "form": form, "banners": lista, "visibles": Banner.visibles().count(),
        "lleno": lleno, "maximo": MAXIMO_BANNERS,
        # Desde "Agregar banner" del panel: el formulario ya abierto
        "abrir": request.GET.get("nuevo") == "1",
    })


@solo_gerente
@require_POST
def editar_banner(request, pk):
    """Cambia el texto, a dónde lleva, el período, la posición o la imagen."""
    banner = get_object_or_404(Banner, pk=pk)
    imagen_anterior = banner.imagen.name
    form = BannerForm(request.POST, request.FILES, instance=banner, prefix=f"b{pk}")
    if form.is_valid():
        guardado = form.save()
        ordenar_banners(guardado, form.cleaned_data["posicion"])
        # Imagen nueva: se borra la anterior para no dejar archivos sueltos
        if imagen_anterior and guardado.imagen.name != imagen_anterior:
            guardado.imagen.storage.delete(imagen_anterior)
        messages.success(request, f"Se guardó el banner «{guardado}».")
    else:
        for errores in form.errors.values():
            for error in errores:
                messages.error(request, error)
    return redirect("catalogo:banners")


@solo_gerente
@require_POST
def estado_banner(request, pk):
    """Desactivar o activar: el desactivado ya no lo ven los clientes."""
    banner = get_object_or_404(Banner, pk=pk)
    banner.activo = not banner.activo
    banner.save(update_fields=["activo"])
    messages.success(request, f"Se {'activó' if banner.activo else 'desactivó'} el banner «{banner}».")
    return redirect("catalogo:banners")


@solo_gerente
@require_POST
def eliminar_banner(request, pk):
    """Elimina el banner y su imagen."""
    banner = get_object_or_404(Banner, pk=pk)
    banner.imagen.delete(save=False)
    banner.delete()
    ordenar_banners()                     # los de atrás suben un lugar
    messages.success(request, f"Eliminaste el banner «{banner.texto}».")
    return redirect("catalogo:banners")
