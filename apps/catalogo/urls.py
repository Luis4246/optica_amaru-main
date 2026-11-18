"""Rutas del catálogo."""

from django.urls import path

from . import views

app_name = "catalogo"

urlpatterns = [
    path("", views.listado, name="listado"),
    path("administrar/", views.administrar, name="administrar"),
    path("administrar/nuevo/", views.formulario_armazon, name="nuevo"),
    path("administrar/<int:pk>/editar/", views.formulario_armazon, name="editar"),
    path("administrar/<int:pk>/estado/", views.cambiar_estado, name="estado"),
]
