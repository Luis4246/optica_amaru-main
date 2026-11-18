"""Rutas de los convenios."""

from django.urls import path

from . import views

app_name = "convenios"

urlpatterns = [
    path("", views.listado, name="listado"),
    path("nuevo/", views.formulario, name="nuevo"),
    path("<int:pk>/editar/", views.formulario, name="editar"),
]
