"""Vistas generales del sitio."""

from django.shortcuts import redirect


def redirigir_inicio(request):
    """
    Envía a cada usuario a su página de inicio según su rol.

    PENDIENTE (backend): cuando el inicio de sesión funcione, redirigir
    a cliente, trabajador o gerencia según request.user.rol.
    """
    if not request.user.is_authenticated:
        return redirect("usuarios:ingresar")

    destinos = {
        "cliente": "usuarios:inicio_cliente",
        "trabajador": "usuarios:inicio_trabajador",
        "gerente": "usuarios:inicio_gerencia",
    }
    return redirect(destinos.get(request.user.rol, "usuarios:ingresar"))
