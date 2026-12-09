"""Mi cuenta: los datos del cliente y lo que puede cambiar él mismo.

Se separó de views.py para no mezclarlo con el ingreso y el registro.
El cliente ve su nombre, RUT, correo y tipo de cliente, y puede cambiar
su teléfono y su domicilio. El nombre, el RUT y el correo no se cambian
aquí: el RUT identifica la cuenta y el correo se verifica con un código.

Convenio: el trabajador que dejó la empresa pasa su cuenta a particular
("dejar_convenio"), y el particular (o quien cambió de empresa) liga su
cuenta a un convenio vigente con el código. No se crea una segunda cuenta:
el RUT es único y así conserva sus recetas y pedidos.

Empresa sin convenio: la cuenta es de la empresa (entra con su RUT). Cuando
cambia el encargado, se cambian aquí su nombre, RUT y cargo ("encargado").
"""

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache

from .forms import MENSAJE_CODIGO_CONVENIO, convenio_con_codigo
from .validadores import normalizar_rut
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


class CodigoConvenioForm(forms.Form):
    """Código del convenio al que se liga la cuenta (el mismo del registro)."""

    codigo = forms.CharField(label="Código de convenio", max_length=30,
                             error_messages={"required": "Ingresa el código de convenio de tu empresa o sindicato."},
                             widget=forms.TextInput(attrs={"class": "formulario__control"}))

    def clean_codigo(self):
        convenio = convenio_con_codigo(self.cleaned_data["codigo"].strip().upper())
        if convenio is None:
            raise forms.ValidationError(MENSAJE_CODIGO_CONVENIO)
        return convenio


class EncargadoForm(forms.Form):
    """Quién hace los pedidos de la empresa (se cambia cuando cambia la persona)."""

    nombres = forms.CharField(max_length=100, error_messages={"required": "Ingresa los nombres del encargado."})
    apellidos = forms.CharField(max_length=100, error_messages={"required": "Ingresa los apellidos del encargado."})
    rut = forms.CharField(label="RUT del encargado", max_length=12,
                          error_messages={"required": "Ingresa el RUT del encargado."})
    cargo = forms.CharField(max_length=80, error_messages={"required": "Ingresa el cargo del encargado."})

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for campo in self.fields.values():
            campo.widget.attrs["class"] = "formulario__control"

    def clean_rut(self):
        return normalizar_rut(self.cleaned_data["rut"])


def cambiar_convenio(usuario, convenio):
    """Liga la cuenta a "convenio", o la deja particular con None.
    Los pedidos anteriores no cambian: cada uno guarda su tipo y su convenio."""
    usuario.convenio = convenio
    usuario.tipo_cliente = "convenio" if convenio else "particular"
    usuario.save(update_fields=["convenio", "tipo_cliente"])


@never_cache
@login_required(login_url="usuarios:ingresar")
def mi_cuenta(request):
    if request.user.rol != "cliente":
        raise PermissionDenied

    # La cuenta de una empresa sin convenio no se liga a convenios
    puede_cambiar_convenio = request.user.tipo_cliente in ("convenio", "particular")
    accion = request.POST.get("accion")     # sin "accion": teléfono y domicilio
    form_codigo = CodigoConvenioForm(request.POST if accion == "codigo_convenio" and puede_cambiar_convenio else None)

    if accion == "dejar_convenio" and request.user.tipo_cliente == "convenio":
        cambiar_convenio(request.user, None)
        messages.success(request, "Tu cuenta ahora es particular. La próxima vez ingresa como «Particular».")
        return redirect("usuarios:mi_cuenta")

    if form_codigo.is_valid():
        convenio = form_codigo.cleaned_data["codigo"]
        cambiar_convenio(request.user, convenio)
        messages.success(request, f"Tu cuenta quedó con el convenio de {convenio.empresa}. "
                                  "La próxima vez ingresa como «Empresa en convenio».")
        return redirect("usuarios:mi_cuenta")

    # Empresa que entra con su RUT: datos del encargado
    empresa = DatosEmpresa.objects.filter(usuario=request.user).first()
    form_encargado = None
    if empresa and empresa.encargado_rut:
        u = request.user
        form_encargado = EncargadoForm(
            request.POST if accion == "encargado" else None,
            initial={"nombres": u.first_name, "apellidos": u.last_name, "rut": empresa.encargado_rut,
                     "cargo": empresa.cargo})
        if form_encargado.is_valid():
            datos = form_encargado.cleaned_data
            u.first_name, u.last_name = datos["nombres"], datos["apellidos"]
            u.save(update_fields=["first_name", "last_name"])
            empresa.encargado_rut, empresa.cargo = datos["rut"], datos["cargo"]
            empresa.save(update_fields=["encargado_rut", "cargo"])
            messages.success(request, "Guardamos los datos del encargado.")
            return redirect("usuarios:mi_cuenta")

    form = ContactoClienteForm(None if accion else (request.POST or None), instance=request.user)
    if form.is_valid():
        if form.has_changed():
            form.save()
            messages.success(request, "Guardamos tus datos de contacto.")
        return redirect("usuarios:mi_cuenta")

    return render(request, "usuarios/mi_cuenta.html", {
        "form": form,
        "form_codigo": form_codigo,
        "puede_cambiar_convenio": puede_cambiar_convenio,
        "empresa": empresa,
        "form_encargado": form_encargado,
    })
