"""Formulario para que la gerente edite los datos de contacto (HU33)."""

import re
from urllib.parse import urlparse

from django import forms

from .models import DatosContacto


def dominio(enlace):
    """"https://www.facebook.com/abc" -> "facebook.com"."""
    return urlparse(enlace).netloc.lower().removeprefix("www.").removeprefix("m.")


class DatosContactoForm(forms.ModelForm):
    """Todos los campos de DatosContacto, con ejemplos y limpieza básica."""

    class Meta:
        model = DatosContacto
        fields = [
            "whatsapp", "telefono", "telefono_2",
            "instagram_usuario", "facebook_nombre", "facebook_enlace", "linktree_enlace",
            "direccion", "horario_semana", "horario_sabado", "horario_domingo",
        ]
        # type="tel" abre el teclado numérico en el celular
        widgets = {
            "whatsapp": forms.TextInput(attrs={"type": "tel", "placeholder": "+56 9 9876 1823"}),
            "telefono": forms.TextInput(attrs={"type": "tel", "placeholder": "+56 55 212 3456"}),
            "telefono_2": forms.TextInput(attrs={"type": "tel", "placeholder": "Opcional"}),
            "instagram_usuario": forms.TextInput(attrs={"placeholder": "opticaamaru"}),
            "facebook_nombre": forms.TextInput(attrs={"placeholder": "Óptica Amaru"}),
            "facebook_enlace": forms.URLInput(attrs={"placeholder": "https://www.facebook.com/..."}),
            "linktree_enlace": forms.URLInput(attrs={"placeholder": "https://linktr.ee/... (opcional)"}),
            "direccion": forms.TextInput(attrs={"placeholder": "Av. Granaderos 1234, Calama"}),
            "horario_semana": forms.TextInput(attrs={"placeholder": "10:00 a 19:00"}),
            "horario_sabado": forms.TextInput(attrs={"placeholder": "10:00 a 14:00"}),
            "horario_domingo": forms.TextInput(attrs={"placeholder": "Cerrado"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for campo in self.fields.values():
            campo.widget.attrs["class"] = "formulario__control"

    # ----- Limpieza de cada campo -----
    def clean_instagram_usuario(self):
        """Acepta "@opticaamaru" o el enlace completo y deja solo "opticaamaru"."""
        valor = self.cleaned_data["instagram_usuario"].strip()
        coincidencia = re.search(r"instagram\.com/([^/?#]+)", valor)
        if coincidencia:
            valor = coincidencia.group(1)
        return valor.lstrip("@")

    def clean_facebook_enlace(self):
        enlace = self.cleaned_data["facebook_enlace"]
        if dominio(enlace) not in ("facebook.com", "fb.com", "fb.me"):
            raise forms.ValidationError("El enlace debe ser de Facebook (facebook.com).")
        return enlace

    def clean_linktree_enlace(self):
        enlace = self.cleaned_data["linktree_enlace"]
        if enlace and dominio(enlace) != "linktr.ee":
            raise forms.ValidationError("El enlace debe ser de Linktree (linktr.ee).")
        return enlace
