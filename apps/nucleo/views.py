"""Vistas generales del sitio."""

from django.shortcuts import redirect, render


def redirigir_inicio(request):
    """
    Envía a cada usuario a su página de inicio según su rol
    (cliente, trabajador o gerente). Sin sesión, al ingreso del cliente.
    """
    if not request.user.is_authenticated:
        return redirect("usuarios:ingresar")

    destinos = {
        "cliente": "usuarios:inicio_cliente",
        "trabajador": "usuarios:inicio_trabajador",
        "gerente": "usuarios:inicio_gerencia",
    }
    return redirect(destinos.get(request.user.rol, "usuarios:ingresar"))


def acerca(request):
    """
    Acerca de la app: qué es, qué se puede hacer, para quién es y cómo
    cuida los datos (Ley N° 21.719). Se abre desde la franja de abajo,
    con o sin sesión.
    """
    return render(request, "nucleo/acerca.html")
