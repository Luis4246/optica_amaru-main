"""Rutas de los lotes y de la autorización de descuento (HU28, HU37)."""

from django.urls import path

from . import views

app_name = "lotes"

urlpatterns = [
    path("", views.lista, name="lista"),
    path("<str:numero>/", views.detalle, name="detalle"),
    path("<str:numero>/accion/", views.accion, name="accion"),
    path("<str:numero>/imprimir/", views.imprimir, name="imprimir"),
    path("autorizacion/<str:numero>/", views.autorizacion, name="autorizacion"),
]
