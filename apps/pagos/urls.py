"""Rutas de pagos (solo gerencia)."""

from django.urls import path

from . import views

app_name = "pagos"

urlpatterns = [
    path("cuentas/", views.cuentas, name="cuentas"),
    path("cuentas/nueva/", views.formulario_cuenta, name="nueva"),
    path("cuentas/<int:pk>/editar/", views.formulario_cuenta, name="editar"),
    path("cuentas/<int:pk>/estado/", views.cambiar_estado, name="estado"),
]
