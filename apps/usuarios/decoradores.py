"""Decoradores para proteger las vistas según el rol."""

from django.contrib.auth.decorators import user_passes_test

# Si no cumple, lo envía al login del personal. is_authenticated va primero porque el
# visitante sin sesión no tiene el campo rol.
solo_gerente = user_passes_test(
    lambda usuario: usuario.is_authenticated and usuario.rol == "gerente",
    login_url="usuarios:ingresar_personal",
)
