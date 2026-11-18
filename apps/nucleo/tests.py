"""Pruebas del núcleo."""

from django.test import TestCase
from django.urls import reverse


class RedireccionInicioPruebas(TestCase):
    """La ruta /inicio/ envía al inicio de sesión si no hay sesión iniciada."""

    def test_sin_sesion_va_a_ingresar(self):
        respuesta = self.client.get(reverse("nucleo:inicio"))
        self.assertRedirects(respuesta, reverse("usuarios:ingresar"))
