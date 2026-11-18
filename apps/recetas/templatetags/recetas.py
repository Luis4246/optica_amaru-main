"""Etiquetas de plantilla de las recetas.

Uso:  {% load recetas %}
      {% recetas_vencidas user as vencidas %}
"""

from django import template

register = template.Library()


@register.simple_tag
def recetas_vencidas(usuario):
    """Aviso de HU06: de quiénes venció la receta (el titular o sus cargas).

    Solo cuenta la última receta de cada persona: si ya subió una nueva,
    no hay nada que avisar. Devuelve una lista de nombres; None es el titular.
    """
    ultimas = {}
    for receta in usuario.recetas.select_related("beneficiario"):       # la más reciente primero
        ultimas.setdefault(receta.beneficiario_id, receta)
    return [
        receta.beneficiario.nombre if receta.beneficiario else None
        for receta in ultimas.values()
        if receta.estado == "vencida" or receta.esta_vencida()
    ]
