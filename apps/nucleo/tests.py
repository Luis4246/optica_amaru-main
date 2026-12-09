"""Pruebas del núcleo."""

from django.test import TestCase, override_settings
from django.urls import reverse


class RedireccionInicioPruebas(TestCase):
    """La ruta /inicio/ envía al inicio de sesión si no hay sesión iniciada."""

    def test_sin_sesion_va_a_ingresar(self):
        respuesta = self.client.get(reverse("nucleo:inicio"))
        self.assertRedirects(respuesta, reverse("usuarios:ingresar"))


class FranjaYAcercaPruebas(TestCase):
    """Los créditos salen al final de todas las páginas y llevan a Acerca de."""

    def test_los_creditos_salen_aunque_la_pagina_no_tenga_pie(self):
        # El ingreso no tiene pie propio, pero los créditos igual aparecen
        respuesta = self.client.get(reverse("usuarios:ingresar"))
        self.assertContains(respuesta, 'class="creditos"')
        self.assertContains(respuesta, "Desarrollado por")
        self.assertContains(respuesta, "Grupo JEG")
        self.assertContains(respuesta, reverse("nucleo:acerca"))

    def test_acerca_de_se_abre_sin_sesion(self):
        respuesta = self.client.get(reverse("nucleo:acerca"))
        self.assertEqual(respuesta.status_code, 200)
        for texto in ("Qué puedes hacer", "Para quién es", "Tus datos", "Ley N° 21.719"):
            self.assertContains(respuesta, texto)
        self.assertContains(respuesta, "Desarrollada por Grupo JEG")


class VistaPruebaPruebas(TestCase):
    """El botón "Ver en celular" sale salvo que se oculte en el .env."""

    @override_settings(MOSTRAR_VISTA_PRUEBA=True)
    def test_sale_el_boton_ver_en_celular(self):
        respuesta = self.client.get(reverse("nucleo:acerca"))
        self.assertContains(respuesta, "data-vista-prueba")
        self.assertContains(respuesta, "js/vista_prueba.js")
        self.assertContains(respuesta, "Ver en celular")

    @override_settings(MOSTRAR_VISTA_PRUEBA=False)
    def test_oculto_no_sale(self):
        respuesta = self.client.get(reverse("nucleo:acerca"))
        self.assertNotContains(respuesta, "data-vista-prueba")
