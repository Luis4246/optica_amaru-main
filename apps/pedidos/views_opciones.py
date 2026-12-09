"""Servicios de la óptica: cristales, tratamientos, laboratorios y garantías que edita la gerente.

Es un mini menú para no llenar el panel de gerencia: la entrada muestra tres
partes y cada una tiene su página.

    personal/opciones/                      Servicios: Lentes, Laboratorios y Garantía
    personal/opciones/lentes/               cristales y tratamientos
    personal/opciones/laboratorios/         laboratorios, con "Agregar laboratorio"
    personal/opciones/garantia/             las garantías de la óptica
    personal/opciones/nueva/?tipo=cristal   agregar un cristal o tratamiento
    personal/opciones/<pk>/editar/          editar nombre, detalle, precio y plazo
    personal/opciones/garantias/nueva/      agregar una garantía de la óptica
    personal/opciones/garantias/<pk>/editar/ editar qué cubre y por cuántos meses
    personal/opciones/<modelo>/<pk>/estado/ desactivar o activar (no se borran)

Los pedidos ya firmados no cambian: copian el nombre y el precio al firmarse.
Lo desactivado deja de ofrecerse al pedir lentes o al elegir el laboratorio.
Modelos: OpcionLente, Laboratorio y PoliticaGarantia (models.py).
"""

from django import forms
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.text import slugify
from django.views.decorators.http import require_POST

from apps.usuarios.decoradores import solo_gerente

from .models import Laboratorio, OpcionLente, PoliticaGarantia


class OpcionLenteForm(forms.ModelForm):
    class Meta:
        model = OpcionLente
        fields = ["tipo", "nombre", "detalle", "precio", "plazo", "dias_plazo"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for campo in self.fields.values():
            campo.widget.attrs["class"] = "formulario__control"
        if self.instance.pk:                     # el tipo no cambia después de crearla
            del self.fields["tipo"]

    def clean(self):
        datos = super().clean()
        tipo = self.instance.tipo if self.instance.pk else datos.get("tipo")
        if tipo == "cristal" and (not datos.get("plazo") or not datos.get("dias_plazo")):
            raise forms.ValidationError("Un cristal necesita su plazo de entrega y el máximo de días hábiles.")
        if tipo == "tratamiento":
            datos["plazo"], datos["dias_plazo"] = "", 0
        if not self.instance.pk:
            valor = slugify(datos.get("nombre", "")).replace("-", "_")[:20]
            if not valor or OpcionLente.objects.filter(valor=valor).exists():
                raise forms.ValidationError("Ya hay una opción con ese nombre: edítala o actívala.")
            self.instance.valor = valor
        return datos


class PoliticaGarantiaForm(forms.ModelForm):
    class Meta:
        model = PoliticaGarantia
        fields = ["nombre", "cobertura", "meses"]
        widgets = {"cobertura": forms.Textarea(attrs={"rows": 4})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for campo in self.fields.values():
            campo.widget.attrs["class"] = "formulario__control"

    def clean_meses(self):
        meses = self.cleaned_data["meses"]
        if not 1 <= meses <= 60:
            raise forms.ValidationError("Escribe entre 1 y 60 meses.")
        return meses


# Página de cada tipo, para volver a ella después de guardar o desactivar
PAGINA_DE = {"opcion": "pedidos:opciones_lentes", "laboratorio": "pedidos:opciones_laboratorios",
             "garantia": "pedidos:opciones_garantias"}


@solo_gerente
def inicio_opciones(request):
    """Servicios: las tres partes con cuántos activos tiene cada una."""
    return render(request, "opciones/inicio.html", {
        "lentes": OpcionLente.objects.filter(activo=True).count(),
        "laboratorios": Laboratorio.objects.filter(activo=True).count(),
        "garantias": PoliticaGarantia.objects.filter(activa=True).count(),
    })


@solo_gerente
def lentes(request):
    """Cristales y tratamientos, cada uno con Editar y Desactivar."""
    opciones_lente = OpcionLente.objects.all()
    return render(request, "opciones/lentes.html", {
        "secciones": [("Cristales", "cristal", [o for o in opciones_lente if o.tipo == "cristal"]),
                      ("Tratamientos", "tratamiento", [o for o in opciones_lente if o.tipo == "tratamiento"])],
    })


@solo_gerente
def garantias(request):
    """Las garantías de la óptica."""
    return render(request, "opciones/garantias.html", {"politicas": PoliticaGarantia.objects.all()})


@solo_gerente
def laboratorios(request):
    """Los laboratorios. POST con "nombre": agrega uno."""
    if request.method == "POST":                 # agregar laboratorio
        nombre = request.POST.get("nombre", "").strip()[:100]
        if not nombre:
            messages.error(request, "Escribe el nombre del laboratorio.")
        elif Laboratorio.objects.filter(nombre__iexact=nombre).exists():
            messages.error(request, "Ese laboratorio ya está en la lista.")
        else:
            Laboratorio.objects.create(nombre=nombre)
            messages.success(request, f"Agregaste el laboratorio {nombre}.")
        return redirect("pedidos:opciones_laboratorios")
    return render(request, "opciones/laboratorios.html", {"laboratorios": Laboratorio.objects.all()})


@solo_gerente
def formulario_opcion(request, pk=None):
    opcion = get_object_or_404(OpcionLente, pk=pk) if pk else None
    inicial = {"tipo": request.GET.get("tipo", "cristal")}
    form = OpcionLenteForm(request.POST or None, instance=opcion, initial=inicial)
    if form.is_valid():
        guardada = form.save()
        messages.success(request, f"Se guardó {guardada}.")
        return redirect("pedidos:opciones_lentes")
    return render(request, "opciones/opcion.html", {"form": form, "opcion": opcion})


@solo_gerente
def formulario_garantia(request, pk=None):
    politica = get_object_or_404(PoliticaGarantia, pk=pk) if pk else None
    form = PoliticaGarantiaForm(request.POST or None, instance=politica)
    if form.is_valid():
        guardada = form.save()
        messages.success(request, f"Se guardó la garantía {guardada}.")
        return redirect("pedidos:opciones_garantias")
    return render(request, "opciones/opcion.html", {"form": form, "opcion": politica, "es_garantia": True})


@solo_gerente
@require_POST
def cambiar_estado(request, modelo, pk):
    # (modelo, campo que dice si está activo)
    clase, campo = {"opcion": (OpcionLente, "activo"), "laboratorio": (Laboratorio, "activo"),
                    "garantia": (PoliticaGarantia, "activa")}.get(modelo, (None, None))
    if clase is None:
        return redirect("pedidos:opciones")                      # tipo desconocido: a Servicios
    objeto = get_object_or_404(clase, pk=pk)
    setattr(objeto, campo, not getattr(objeto, campo))
    objeto.save(update_fields=[campo])
    messages.success(request, f"Se {'activó' if getattr(objeto, campo) else 'desactivó'} {objeto}.")
    return redirect(PAGINA_DE[modelo])
