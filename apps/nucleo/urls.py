"""Rutas generales del sitio."""

from django.urls import path

from . import views

app_name = "nucleo"

urlpatterns = [
    # Redirige al inicio que corresponde según el rol del usuario
    path("inicio/", views.redirigir_inicio, name="inicio"),
    # Acerca de la app (enlace de la franja de abajo, con o sin sesión)
    path("acerca/", views.acerca, name="acerca"),
]
