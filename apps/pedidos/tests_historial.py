"""Pruebas del historial de pedidos y del informe anual (HU29)."""

import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from . import temporal


class HistorialPruebas(TestCase):

    def setUp(self):
        carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, carpeta, ignore_errors=True)
        ajuste = override_settings(MEDIA_ROOT=carpeta)
        ajuste.enable()
        self.addCleanup(ajuste.disable)
        Usuario = get_user_model()
        self.gerente = Usuario.objects.create_user(username="11.111.111-1", password="x", rol="gerente", email="g@o.cl")
        self.trabajador = Usuario.objects.create_user(username="22.222.222-2", password="x", rol="trabajador", email="t@o.cl")
        self.pedidos = temporal.todos_los_pedidos()

    def test_solo_la_gerente(self):
        self.client.force_login(self.trabajador)
        self.assertEqual(self.client.get(reverse("pedidos:historial")).status_code, 403)
        self.client.force_login(self.gerente)
        self.assertEqual(self.client.get(reverse("pedidos:historial")).status_code, 200)

    def test_muestra_todos_los_pedidos(self):
        self.client.force_login(self.gerente)
        respuesta = self.client.get(reverse("pedidos:historial"))
        self.assertEqual(respuesta.context["totales"]["cantidad"], len(self.pedidos))

    def test_filtra_por_estado_y_tipo(self):
        self.client.force_login(self.gerente)
        respuesta = self.client.get(reverse("pedidos:historial"), {"estado": "listo"})
        self.assertTrue(all(p["estado"] == "listo" for p in respuesta.context["pedidos"]))
        respuesta = self.client.get(reverse("pedidos:historial"), {"tipo": "convenio"})
        self.assertTrue(all(p["con_convenio"] for p in respuesta.context["pedidos"]))

    def test_filtra_por_fechas(self):
        self.client.force_login(self.gerente)
        respuesta = self.client.get(reverse("pedidos:historial"), {"desde": "2099-01-01"})
        self.assertEqual(respuesta.context["pedidos"], [])
        self.assertContains(respuesta, "No hay pedidos con esos filtros")

    def test_informe_anual(self):
        self.client.force_login(self.gerente)
        respuesta = self.client.get(reverse("pedidos:informe_anual"))
        self.assertContains(respuesta, "Informe anual de pedidos")
        self.assertEqual(len(respuesta.context["meses"]), 12)
        self.assertContains(respuesta, self.pedidos[0]["numero"])
