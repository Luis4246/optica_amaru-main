"""Cuentas para transferencias de la seña del 50 % (solo gerencia).

La gerente puede tener varias cuentas, agregarlas, editarlas y
desactivarlas (no se borran). El cliente ve las activas.
"""

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.usuarios.decoradores import solo_gerente

from .forms import DatosTransferenciaForm
from .models import DatosTransferencia


@solo_gerente
def cuentas(request):
    """Todas las cuentas, activas primero."""
    DatosTransferencia.activas()                 # la primera vez crea la de ejemplo
    return render(request, "pagos/cuentas.html", {"cuentas": DatosTransferencia.objects.all()})


@solo_gerente
def formulario_cuenta(request, pk=None):
    """Agregar una cuenta nueva (sin pk) o editar una existente."""
    cuenta = get_object_or_404(DatosTransferencia, pk=pk) if pk else None
    form = DatosTransferenciaForm(request.POST or None, instance=cuenta)

    if form.is_valid():
        guardada = form.save()
        messages.success(request, f"Se guardó la cuenta {guardada}.")
        return redirect("pagos:cuentas")

    return render(request, "pagos/cuenta.html", {"form": form, "cuenta": cuenta})


@solo_gerente
@require_POST
def cambiar_estado(request, pk):
    """Desactivar o activar una cuenta. No se borra."""
    cuenta = get_object_or_404(DatosTransferencia, pk=pk)
    cuenta.activa = not cuenta.activa
    cuenta.save(update_fields=["activa"])
    estado = "activó" if cuenta.activa else "desactivó"
    messages.success(request, f"Se {estado} la cuenta {cuenta}.")
    return redirect("pagos:cuentas")
