"""Sección Contáctanos (HU33)."""

from django.contrib import messages
from django.shortcuts import redirect, render

from apps.usuarios.decoradores import solo_gerente

from .forms import DatosContactoForm
from .models import DatosContacto


def contacto(request):
    """WhatsApp, redes sociales, teléfonos, dirección y horario de la óptica.

    Los datos vienen de la base de datos (los edita la gerente). Si aún no
    se han guardado, se crean con los valores por defecto del modelo.
    """
    return render(request, "contacto/contacto.html", {"datos": DatosContacto.obtener()})


@solo_gerente
def editar(request):
    """La gerente cambia los datos de contacto que ven los clientes."""
    datos = DatosContacto.obtener()
    form = DatosContactoForm(request.POST or None, instance=datos)

    if form.is_valid():
        form.save()
        messages.success(request, "Los datos de contacto se guardaron correctamente.")
        return redirect("contacto:editar")

    return render(request, "contacto/editar.html", {"form": form, "datos": datos})
