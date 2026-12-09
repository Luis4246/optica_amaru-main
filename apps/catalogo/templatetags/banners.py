"""Los banners de publicidad que ven los clientes (parciales/_banners.html)."""

from django import template

from apps.catalogo.models import Banner

register = template.Library()


@register.simple_tag
def banners_visibles():
    """Los banners activos y dentro de su período, en orden."""
    return list(Banner.visibles())
