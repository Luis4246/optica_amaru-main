"""Formularios del catálogo (HU35)."""

from django import forms

from .models import Armazon, ArmazonVariante


class FormularioCatalogo(forms.ModelForm):
    """Aplica a todos los campos la clase de componentes.css."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for campo in self.fields.values():
            campo.widget.attrs["class"] = "formulario__control"


class ArmazonForm(FormularioCatalogo):
    """Datos del armazón. El estado activo se cambia desde el listado."""

    class Meta:
        model = Armazon
        fields = ["modelo", "tipo_uso", "certificacion", "precio", "foto"]
        widgets = {"foto": forms.ClearableFileInput(attrs={"accept": "image/jpeg,image/png"})}


class ArmazonVarianteForm(FormularioCatalogo):
    """Color, talla y stock de un armazón."""

    class Meta:
        model = ArmazonVariante
        fields = ["color", "talla", "stock"]

    # Se normaliza aquí y no en el modelo: el formset compara estos valores para
    # detectar variantes repetidas antes de guardar.
    def clean_color(self):
        """Mismo formato para que los filtros no separen "negro" de "Negro"."""
        return self.cleaned_data["color"].strip().capitalize()

    def clean_talla(self):
        """Quita espacios y deja la talla en mayúsculas."""
        return self.cleaned_data["talla"].strip().upper()


# Cada armazón necesita al menos una variante. Las variantes no se borran desde
# aquí: un color agotado queda con stock 0 para no afectar pedidos futuros.
ArmazonVarianteFormSet = forms.inlineformset_factory(
    Armazon, ArmazonVariante, form=ArmazonVarianteForm, extra=2, min_num=1, validate_min=True, can_delete=False
)
