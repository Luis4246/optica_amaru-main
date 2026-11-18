"""Convenios con empresas y sindicatos (HU04). Solo la gerente los administra."""

from django.contrib import messages
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from apps.usuarios.decoradores import solo_gerente

from . import areas as areas_convenio   # HU43
from .forms import ConvenioForm
from .models import Convenio


@solo_gerente
def listado(request):
    """Convenios con su número de clientes, con filtros por estado y texto."""
    convenios = Convenio.objects.annotate(num_clientes=Count("clientes")).order_by("empresa")

    estado = request.GET.get("estado", "")
    q = request.GET.get("q", "").strip()
    hoy = timezone.localdate()

    # El último día de vigencia todavía cuenta como vigente (Convenio.esta_vigente).
    if estado == "vigente":
        convenios = convenios.filter(vigente_hasta__gte=hoy)
    elif estado == "vencido":
        convenios = convenios.filter(vigente_hasta__lt=hoy)
    if q:
        convenios = convenios.filter(Q(empresa__icontains=q) | Q(codigo__icontains=q))

    contexto = {"convenios": convenios, "estado": estado, "q": q}
    return render(request, "convenios/listado.html", contexto)


@solo_gerente
def formulario(request, pk=None):
    """Crear o editar un convenio con sus áreas (HU43). No se borra: vence con la fecha "vigente hasta"."""
    convenio = get_object_or_404(Convenio, pk=pk) if pk else None
    form = ConvenioForm(request.POST or None, instance=convenio)

    # Áreas del convenio (HU43): opcionales, se guardan junto con el convenio.
    if request.method == "POST":
        areas, errores_areas = areas_convenio.leer_del_formulario(request.POST)
    else:
        areas, errores_areas = areas_convenio.areas_de(convenio), []

    if form.is_valid() and not errores_areas:
        guardado = form.save()
        areas_convenio.guardar_areas(guardado, areas)
        messages.success(request, "El convenio se guardó correctamente.")
        return redirect("convenios:listado")

    contexto = {
        "form": form,
        "convenio": convenio,
        "areas": areas,
        "errores_areas": errores_areas,
        "tipos_descuento": Convenio.TIPOS_DESCUENTO,
    }
    return render(request, "convenios/formulario.html", contexto)
