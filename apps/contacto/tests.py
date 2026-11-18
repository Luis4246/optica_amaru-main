"""Pruebas del módulo contacto (HU33)."""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import DatosContacto


class PaginasPruebas(TestCase):
    """Las páginas del módulo cargan sin errores."""

    def test_paginas_responden(self):
        for nombre in "contacto".split(","):
            with self.subTest(pagina=nombre):
                respuesta = self.client.get(reverse(f"contacto:{nombre}"))
                self.assertEqual(respuesta.status_code, 200)


class DatosContactoPruebas(TestCase):
    """El registro único, sus enlaces y el formato de los números."""

    def test_se_crea_con_los_datos_por_defecto(self):
        datos = DatosContacto.obtener()
        self.assertEqual(DatosContacto.objects.count(), 1)
        self.assertEqual(datos.whatsapp_enlace, "https://wa.me/56998761823")
        self.assertEqual(datos.instagram, "@opticaamaru")

    def test_siempre_es_el_mismo_registro(self):
        DatosContacto.obtener()
        DatosContacto(direccion="Otra").save()
        self.assertEqual(DatosContacto.objects.count(), 1)

    def test_formatea_los_numeros(self):
        datos = DatosContacto.obtener()
        datos.whatsapp = "912345678"
        datos.telefono = "552123456"
        datos.save()
        self.assertEqual(datos.whatsapp, "+56 9 1234 5678")
        self.assertEqual(datos.telefono, "+56 55 212 3456")

    def test_contactanos_muestra_lo_guardado(self):
        datos = DatosContacto.obtener()
        datos.instagram_usuario = "amaru.calama"
        datos.save()
        respuesta = self.client.get(reverse("contacto:contacto"))
        self.assertContains(respuesta, "@amaru.calama")
        self.assertContains(respuesta, "https://www.instagram.com/amaru.calama/")


class EditarDatosPruebas(TestCase):
    """Solo la gerente edita los datos, y los cambios llegan a Contáctanos."""

    def setUp(self):
        Usuario = get_user_model()
        self.gerente = Usuario.objects.create_user(
            username="11.111.111-1", password="clave12345", rol="gerente",
            first_name="Ana", last_name="Pérez", email="gerente@correo.cl",
        )
        self.trabajador = Usuario.objects.create_user(
            username="12.345.678-5", password="clave12345", rol="trabajador",
            first_name="Luis", last_name="Soto", email="trabajador@correo.cl",
        )
        self.url = reverse("contacto:editar")
        self.datos_validos = {
            "whatsapp": "+56 9 1111 2222",
            "telefono": "55 212 3456",
            "telefono_2": "",
            "instagram_usuario": "@opticaamaru",
            "facebook_nombre": "Óptica Amaru",
            "facebook_enlace": "https://www.facebook.com/opticaamaru",
            "linktree_enlace": "https://linktr.ee/amaruoptica",
            "direccion": "Av. Granaderos 1234, Calama",
            "horario_semana": "09:30 a 19:00",
            "horario_sabado": "10:00 a 14:00",
            "horario_domingo": "Cerrado",
        }

    def test_sin_sesion_va_al_login_del_personal(self):
        respuesta = self.client.get(self.url)
        self.assertRedirects(
            respuesta, reverse("usuarios:ingresar_personal") + "?next=" + self.url,
            fetch_redirect_response=False,
        )

    def test_trabajador_no_puede_editar(self):
        self.client.force_login(self.trabajador)
        respuesta = self.client.get(self.url)
        self.assertEqual(respuesta.status_code, 302)

    def test_gerente_guarda_y_contactanos_cambia(self):
        self.client.force_login(self.gerente)
        respuesta = self.client.post(self.url, self.datos_validos)
        self.assertRedirects(respuesta, self.url)

        datos = DatosContacto.obtener()
        self.assertEqual(datos.instagram_usuario, "opticaamaru")       # sin la @
        self.assertEqual(datos.telefono, "+56 55 212 3456")

        pagina = self.client.get(reverse("contacto:contacto"))
        self.assertContains(pagina, "https://wa.me/56911112222")
        self.assertContains(pagina, "Av. Granaderos 1234, Calama")
        self.assertContains(pagina, "09:30 a 19:00")

    def test_acepta_el_enlace_de_instagram(self):
        self.client.force_login(self.gerente)
        datos = dict(self.datos_validos, instagram_usuario="https://www.instagram.com/opticaamaru?igsh=abc")
        self.client.post(self.url, datos)
        self.assertEqual(DatosContacto.obtener().instagram_usuario, "opticaamaru")

    def test_rechaza_datos_incorrectos(self):
        self.client.force_login(self.gerente)
        malos = dict(
            self.datos_validos,
            whatsapp="12345",
            facebook_enlace="https://www.google.com/",
            linktree_enlace="https://otra.com/",
        )
        respuesta = self.client.post(self.url, malos)
        self.assertEqual(respuesta.status_code, 200)
        formulario = respuesta.context["form"]
        self.assertIn("whatsapp", formulario.errors)
        self.assertIn("facebook_enlace", formulario.errors)
        self.assertIn("linktree_enlace", formulario.errors)
        self.assertEqual(DatosContacto.obtener().whatsapp, "+56 9 9876 1823")  # no cambió
