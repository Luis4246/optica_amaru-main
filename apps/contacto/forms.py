"""Formulario para que la gerente edite los datos de contacto (HU33)."""

import re
from datetime import time
from urllib.parse import urlparse

from django import forms

from .models import OPCIONES_HORA, DatosContacto, revisar_horario_semana


def dominio(enlace):
    """"https://www.facebook.com/abc" -> "facebook.com"."""
    return urlparse(enlace).netloc.lower().removeprefix("www.").removeprefix("m.")


def campo_hora(etiqueta):
    """Lista de horas cada media hora ("07:00" a "22:00") que entrega un time."""
    return forms.TypedChoiceField(
        label=etiqueta, coerce=time.fromisoformat,
        choices=[(h.strftime("%H:%M"), texto) for h, texto in OPCIONES_HORA],
    )


def horas_como_texto(form):
    """El select marca la hora guardada: necesita "10:00", no time(10, 0)."""
    for nombre in ("abre_semana", "cierra_semana"):
        valor = getattr(form.instance, nombre, None)
        if valor:
            form.initial[nombre] = valor.strftime("%H:%M")


def revisar_horas(form, datos):
    """Abre antes de cerrar y sin dejar citas agendadas fuera (el error va en "Cierra")."""
    abre, cierra = datos.get("abre_semana"), datos.get("cierra_semana")
    if abre and cierra:
        error = revisar_horario_semana(abre, cierra)
        if error:
            form.add_error("cierra_semana", error)
    return datos


class DatosContactoForm(forms.ModelForm):
    """Todos los campos de DatosContacto, con ejemplos y limpieza básica."""

    class Meta:
        model = DatosContacto
        fields = [
            "whatsapp", "telefono", "telefono_2",
            "instagram_usuario", "facebook_nombre", "facebook_enlace", "linktree_enlace",
            "direccion", "abre_semana", "cierra_semana", "horario_sabado", "horario_domingo",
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
            "horario_sabado": forms.TextInput(attrs={"placeholder": "10:00 a 14:00"}),
            "horario_domingo": forms.TextInput(attrs={"placeholder": "Cerrado"}),
        }

    abre_semana = campo_hora("Abre (lunes a viernes)")
    cierra_semana = campo_hora("Cierra (lunes a viernes)")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        horas_como_texto(self)
        for campo in self.fields.values():
            campo.widget.attrs["class"] = "formulario__control"

    # ----- Lunes a viernes: abre antes de cerrar y sin dejar citas fuera -----
    def clean(self):
        return revisar_horas(self, super().clean())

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


class HorarioSemanaForm(forms.ModelForm):
    """Solo la apertura y el cierre de lunes a viernes (desde Horario de citas)."""

    class Meta:
        model = DatosContacto
        fields = ["abre_semana", "cierra_semana"]

    abre_semana = campo_hora("Abre")
    cierra_semana = campo_hora("Cierra")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        horas_como_texto(self)
        for campo in self.fields.values():
            campo.widget.attrs["class"] = "formulario__control"

    def clean(self):
        return revisar_horas(self, super().clean())
