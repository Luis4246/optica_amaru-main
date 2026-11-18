"""Rutas del módulo usuarios."""

from django.urls import path

from . import views, views_cuenta

app_name = "usuarios"

urlpatterns = [
    # Ingreso y registro
    path("", views.ingresar, name="ingresar"),
    path("ingresar/personal/", views.ingresar_personal, name="ingresar_personal"),
    path("registro/", views.registro, name="registro"),
    path("salir/", views.salir, name="salir"),

    # Verificar correo y recuperar contraseña
    path("verificar-correo/", views.verificar_correo, name="verificar_correo"),
    path("recuperar-contrasena/", views.recuperar_contrasena, name="recuperar_contrasena"),
    path("recuperar-contrasena/nueva/", views.nueva_contrasena, name="nueva_contrasena"),

    # Ley N° 21.719
    path("datos-personales/", views.datos_personales, name="datos_personales"),

    # Inicio según el rol
    path("cliente/inicio/", views.inicio_cliente, name="inicio_cliente"),
    path("cliente/cuenta/", views_cuenta.mi_cuenta, name="mi_cuenta"),     # Mi cuenta (menú del cliente)
    path("trabajador/inicio/", views.inicio_trabajador, name="inicio_trabajador"),
    path("gerencia/inicio/", views.inicio_gerencia, name="inicio_gerencia"),
]
