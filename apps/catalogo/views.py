"""Catálogo de armazones (HU34 a HU36)."""

from django.contrib import messages
from django.db import transaction
from django.db.models import Sum
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.usuarios.decoradores import solo_gerente

from .forms import ArmazonForm, ArmazonVarianteFormSet
from .models import Armazon, ArmazonVariante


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

    contexto = {
        "armazones": armazones,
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
