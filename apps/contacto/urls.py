"""Rutas de la sección Contáctanos."""

from django.urls import path

from . import views

app_name = "contacto"

urlpatterns = [
    path("", views.contacto, name="contacto"),
    path("editar/", views.editar, name="editar"),      # solo gerencia
]
