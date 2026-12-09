"""Formulario de convenios."""

from django import forms

from .models import Convenio


class ConvenioForm(forms.ModelForm):
    """Empresa, código, vigencia y descuento (porcentaje o monto fijo).
    Convenio.clean deja el código en mayúsculas y revisa que el porcentaje no pase de 100."""

    class Meta:
        model = Convenio
        fields = ["empresa", "codigo", "vigente_hasta", "tipo_descuento", "valor_descuento", "cuotas_maximo",
                  "sindicato", "texto_autorizacion", "pide_huella"]
        # format: type="date" solo acepta AAAA-MM-DD; con el formato de es-cl
        # la fecha aparecería vacía al editar.
        widgets = {
            "vigente_hasta": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "valor_descuento": forms.NumberInput(attrs={"min": 0}),
            "cuotas_maximo": forms.NumberInput(attrs={"min": 1, "max": 12}),
            "texto_autorizacion": forms.Textarea(attrs={"rows": 5}),
        }
        error_messages = {
            "codigo": {"unique": "Ya existe un convenio con este código."},
            "cuotas_maximo": {"min_value": "Debe ser al menos 1 cuota.", "max_value": "No pueden ser más de 12 cuotas."},
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for nombre, campo in self.fields.items():
            campo.widget.attrs["class"] = "casilla__control" if nombre == "pide_huella" else "formulario__control"
