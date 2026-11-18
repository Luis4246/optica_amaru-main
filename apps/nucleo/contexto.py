"""Datos que reciben todas las plantillas (ver TEMPLATES en settings.py)."""

from django.conf import settings


def version_estaticos(request):
    """Entrega "version" para los enlaces a CSS y JS: ?v={{ version }}."""
    return {"version": settings.VERSION_ESTATICOS}
