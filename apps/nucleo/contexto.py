"""Datos que reciben todas las plantillas (ver TEMPLATES en settings.py)."""

from django.conf import settings


def version_estaticos(request):
    """
    Entrega "version" para los enlaces a CSS y JS (?v={{ version }}),
    "equipo" para los créditos y la página Acerca de, y "vista_prueba"
    para mostrar el botón "Ver en celular".
    """
    return {
        "version": settings.VERSION_ESTATICOS,
        "equipo": settings.EQUIPO_DESARROLLO,
        "vista_prueba": settings.MOSTRAR_VISTA_PRUEBA,
    }
