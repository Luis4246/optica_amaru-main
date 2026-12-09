"""Rutas de las cuentas del personal."""

from django.urls import path

from . import views

app_name = "personal"

urlpatterns = [
    path("", views.listado_cuentas, name="listado"),
    path("nueva/", views.formulario_cuenta, name="nueva"),
    path("<int:pk>/editar/", views.formulario_cuenta, name="editar"),
    path("<int:pk>/estado/", views.cambiar_estado, name="estado"),
    path("correo-cliente/", views.correo_cliente, name="correo_cliente"),
]
