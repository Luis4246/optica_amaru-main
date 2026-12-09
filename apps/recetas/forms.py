"""Formularios del beneficiario (HU08) y de la receta (HU05)."""

from pathlib import Path

from django import forms
from django.core.validators import FileExtensionValidator
from django.utils import timezone

from apps.nucleo.archivos import contenido_valido
from apps.pedidos.opciones import PARENTESCOS
from apps.usuarios.validadores import normalizar_rut

from .models import Receta


class BeneficiarioForm(forms.Form):
    """Datos de la otra persona que usará los lentes.

    Es un Form (no ModelForm) porque si el RUT ya está registrado para el
    titular no es un error: se reutiliza ese beneficiario (ver guardar).
    Los nombres de los campos son los de la plantilla solicitar_para_quien.
    """

    nombre_beneficiario = forms.CharField(max_length=150, error_messages={"required": "Escribe el nombre de la persona que usará los lentes."})
    rut_beneficiario = forms.CharField(max_length=12, error_messages={"required": "Escribe el RUT de la persona que usará los lentes."})
    parentesco = forms.ChoiceField(choices=PARENTESCOS, error_messages={"required": "Elige el parentesco.", "invalid_choice": "Elige el parentesco."})

    def clean_rut_beneficiario(self):
        # Deja el RUT como 15.234.678-9 para buscarlo igual que se guardó
        return normalizar_rut(self.cleaned_data["rut_beneficiario"])

    def guardar(self, titular):
        """Crea el beneficiario o, si el titular ya lo registró, actualiza su nombre y parentesco."""
        beneficiario, _ = titular.beneficiarios.update_or_create(
            rut=self.cleaned_data["rut_beneficiario"],
            defaults={"nombre": self.cleaned_data["nombre_beneficiario"], "parentesco": self.cleaned_data["parentesco"]},
        )
        return beneficiario


class GraduacionForm(forms.ModelForm):
    """Graduación que el personal copia de la receta (para la orden de trabajo, HU12).

    Todos los campos son opcionales; los rangos se validan en el modelo.
    """

    class Meta:
        model = Receta
        fields = ["od_esfera", "od_cilindro", "od_eje", "od_adicion",
                  "oi_esfera", "oi_cilindro", "oi_eje", "oi_adicion", "distancia_pupilar"]

    def clean(self):
        datos = super().clean()
        # Un cilindro sin eje no se puede fabricar
        for ojo, nombre in (("od", "derecho"), ("oi", "izquierdo")):
            if datos.get(f"{ojo}_cilindro") and datos.get(f"{ojo}_eje") is None and f"{ojo}_eje" not in self.errors:
                self.add_error(f"{ojo}_eje", f"Escribe el eje del ojo {nombre}: tiene cilindro.")
        return datos


TAMANO_MAXIMO_MB = 5
MENSAJE_ARCHIVO = "Elige una foto (JPG o PNG) o un PDF de tu receta."
MENSAJE_FECHA = "Escribe la fecha de emisión que aparece en la receta."


class RecetaForm(forms.Form):
    """Archivo y fecha de emisión de la receta (HU05).

    Es un Form porque los nombres de los campos son los de las plantillas
    (mi_receta y solicitar_para_quien), distintos a los del modelo.
    """

    archivo_receta = forms.FileField(
        validators=[FileExtensionValidator(["jpg", "jpeg", "png", "pdf"], message=MENSAJE_ARCHIVO)],
        error_messages={"required": MENSAJE_ARCHIVO, "empty": MENSAJE_ARCHIVO, "invalid": MENSAJE_ARCHIVO},
    )
    fecha_emision = forms.DateField(error_messages={"required": MENSAJE_FECHA, "invalid": MENSAJE_FECHA})

    def clean_archivo_receta(self):
        archivo = self.cleaned_data["archivo_receta"]
        if archivo.size > TAMANO_MAXIMO_MB * 1024 * 1024:
            raise forms.ValidationError(f"El archivo no puede pesar más de {TAMANO_MAXIMO_MB} MB.")
        # La extensión no basta: un ejecutable renombrado como .pdf se rechaza (PS-09)
        if not contenido_valido(archivo, Path(archivo.name).suffix):
            raise forms.ValidationError("El archivo no es un PDF ni una imagen válida. Sube la receta de nuevo.")
        return archivo

    def clean_fecha_emision(self):
        fecha = self.cleaned_data["fecha_emision"]
        if fecha > timezone.localdate():
            raise forms.ValidationError(MENSAJE_FECHA)
        return fecha

    def guardar(self, titular, beneficiario=None):
        """Guarda la receta del titular o de su beneficiario. Si tiene más de un año queda vencida (Receta.save)."""
        return Receta.objects.create(
            titular=titular,
            beneficiario=beneficiario,
            archivo=self.cleaned_data["archivo_receta"],
            fecha_emision=self.cleaned_data["fecha_emision"],
        )
