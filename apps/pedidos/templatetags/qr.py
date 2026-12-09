"""QR del pedido que lleva al formulario de garantía (HU17).

    {% load qr %}
    {% qr_garantia pedido.numero %}

Dibuja un SVG con la librería segno (sin imágenes guardadas). El enlace es
absoluto (con el dominio desde el que se abrió la página) para que funcione
al escanearlo desde el celular.
"""

import segno
from django import template
from django.urls import reverse
from django.utils.safestring import mark_safe

register = template.Library()


@register.simple_tag(takes_context=True)
def qr_garantia(context, numero, escala=3):
    enlace = context["request"].build_absolute_uri(f"{reverse('pedidos:nueva_garantia')}?pedido={numero}")
    return mark_safe(segno.make(enlace, error="m").svg_inline(scale=escala, title=f"Garantía del pedido {numero}"))
