"""Mi cuenta: los datos del cliente y lo que puede cambiar él mismo.

Se separó de views.py para no mezclarlo con el ingreso y el registro.
El cliente ve su nombre, RUT, correo y tipo de cliente, y puede cambiar
su teléfono y su domicilio. El nombre, el RUT y el correo no se cambian
aquí: el RUT identifica la cuenta y el correo se verifica con un código.
"""

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache

from .models import DatosEmpresa, Usuario


class ContactoClienteForm(forms.ModelForm):
    """Teléfono y domicilio: lo único que el cliente cambia desde "Mi cuenta"."""

    class Meta:
        model = Usuario
        fields = ["telefono", "domicilio"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["telefono"].required = True
        self.fields["telefono"].error_messages["required"] = "Ingresa tu teléfono."
        for campo in self.fields.values():
            campo.widget.attrs["class"] = "formulario__control"


@never_cache
@login_required(login_url="usuarios:ingresar")
def mi_cuenta(request):
    if request.user.rol != "cliente":
        raise PermissionDenied

    form = ContactoClienteForm(request.POST or None, instance=request.user)
    if form.is_valid():
        if form.has_changed():
            form.save()
            messages.success(request, "Guardamos tus datos de contacto.")
        return redirect("usuarios:mi_cuenta")

    return render(request, "usuarios/mi_cuenta.html", {
        "form": form,
        "empresa": DatosEmpresa.objects.filter(usuario=request.user).first(),
    })
