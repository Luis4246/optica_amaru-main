"""Formularios del catálogo (HU35)."""

from django import forms

from apps.nucleo.archivos import contenido_valido

from .models import Armazon, ArmazonVariante, Banner, Certificacion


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

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # La certificación se elige de las que cargó la gerente (Catálogo >
        # Certificaciones). Si el armazón tiene una que ya no está activa, se
        # mantiene en la lista para no perderla al editar.
        nombres = list(Certificacion.objects.filter(activa=True).values_list("nombre", flat=True))
        actual = self.instance.certificacion if self.instance.pk else ""
        if actual and actual not in nombres:
            nombres.append(actual)
        self.fields["certificacion"] = forms.ChoiceField(
            label="Certificación",
            choices=[("", "Sin certificación")] + [(nombre, nombre) for nombre in nombres],
            required=False,
            widget=forms.Select(attrs={"class": "formulario__control"}),
        )


class CertificacionForm(FormularioCatalogo):
    """Nombre y qué certifica (Catálogo > Certificaciones)."""

    class Meta:
        model = Certificacion
        fields = ["nombre", "detalle", "archivo"]
        labels = {"nombre": "Nombre de la certificación", "detalle": "Qué certifica (opcional)",
                  "archivo": "Documento (opcional)"}
        widgets = {
            "nombre": forms.TextInput(attrs={"placeholder": "Ej.: ISO 12312-1"}),
            "detalle": forms.TextInput(attrs={"placeholder": "Ej.: Lentes de sol con filtro UV"}),
        }

    def clean_nombre(self):
        nombre = self.cleaned_data["nombre"].strip()
        repetida = Certificacion.objects.filter(nombre__iexact=nombre).exclude(pk=self.instance.pk)
        if repetida.exists():
            raise forms.ValidationError("Esa certificación ya está en la lista.")
        return nombre

    def clean_archivo(self):
        """Que el PDF o la imagen sean de verdad lo que dice su extensión (PS-09)."""
        archivo = self.cleaned_data.get("archivo")
        if archivo and hasattr(archivo, "content_type"):              # recién subido
            extension = archivo.name.rsplit(".", 1)[-1]
            if not contenido_valido(archivo, extension):
                raise forms.ValidationError("El archivo no es un PDF, JPG o PNG válido.")
        return archivo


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


class BannerForm(FormularioCatalogo):
    """Imagen de publicidad (Panel > Banners). Al editar, la imagen es opcional (se mantiene la que había).

    "posicion" no es un campo del modelo: es dónde va el banner en el
    carrusel (1, 2, ...) o vacío = automática (al final si es nuevo, o donde
    estaba si se edita). La vista corre los demás para que no se repita
    (views.ordenar_banners).
    """

    posicion = forms.TypedChoiceField(label="Posición", required=False, coerce=int, empty_value=None,
                                      help_text="El 1 se muestra primero. Los demás se corren solos.")

    class Meta:
        model = Banner
        fields = ["imagen", "texto", "destino", "ajuste", "enfoque", "desde", "hasta"]
        labels = {"imagen": "Imagen del banner"}
        help_texts = {
            "texto": "Lo que dice la imagen, para quien no la puede ver. Ej.: 20% de descuento en lentes de sol.",
            "ajuste": "Completa sirve para cualquier forma de imagen (no se corta el texto del afiche).",
        }
        widgets = {
            "texto": forms.TextInput(attrs={"placeholder": "Ej.: 20% de descuento en lentes de sol"}),
            "desde": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "hasta": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Posiciones posibles: tantas como banners habrá (el nuevo suma uno)
        total = Banner.objects.count() + (0 if self.instance.pk else 1)
        vacia = "Donde está ahora" if self.instance.pk else "Automática (al final)"
        self.fields["posicion"].choices = [("", vacia)] + [(n, str(n)) for n in range(1, total + 1)]
        self.fields["posicion"].widget.attrs["class"] = "formulario__control"
        if self.instance.pk:
            self.fields["imagen"].required = False
            self.initial["posicion"] = self.instance.orden

    def clean_imagen(self):
        """Que sea de verdad una imagen JPG o PNG (PS-09)."""
        imagen = self.cleaned_data.get("imagen")
        if imagen and hasattr(imagen, "content_type"):              # recién subida
            if not contenido_valido(imagen, imagen.name.rsplit(".", 1)[-1]):
                raise forms.ValidationError("La imagen no es un JPG o PNG válido.")
        return imagen

    def clean(self):
        datos = super().clean()
        desde, hasta = datos.get("desde"), datos.get("hasta")
        if desde and hasta and hasta < desde:
            self.add_error("hasta", "La fecha de término no puede ser antes de la de inicio.")
        return datos
