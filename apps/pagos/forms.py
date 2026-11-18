"""Formulario para que la gerente edite la cuenta para transferencias."""

from django import forms

from apps.usuarios.validadores import normalizar_rut

from .models import DatosTransferencia


class DatosTransferenciaForm(forms.ModelForm):
    """Titular, RUT, banco, tipo y número de cuenta, y correo."""

    class Meta:
        model = DatosTransferencia
        fields = ["titular", "rut", "banco", "tipo_cuenta", "numero_cuenta", "correo"]
        widgets = {
            "titular": forms.TextInput(attrs={"placeholder": "Óptica Amaru SpA"}),
            "rut": forms.TextInput(attrs={"placeholder": "76.123.456-7"}),
            "banco": forms.TextInput(attrs={"placeholder": "BancoEstado"}),
            "numero_cuenta": forms.TextInput(attrs={"placeholder": "12345678", "inputmode": "numeric"}),
            "correo": forms.EmailInput(attrs={"placeholder": "pagos@opticaamaru.cl"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for campo in self.fields.values():
            campo.widget.attrs["class"] = "formulario__control"

    def clean_rut(self):
        """Valida el RUT y lo deja con puntos y guion."""
        return normalizar_rut(self.cleaned_data["rut"])
