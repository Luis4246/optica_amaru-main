"""Pruebas de garantía y reclamos (HU17, HU38)."""

import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from . import temporal
from .views_garantia import buscar


class GarantiaPruebas(TestCase):

    def setUp(self):
        carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, carpeta, ignore_errors=True)
        ajuste = override_settings(MEDIA_ROOT=carpeta)
        ajuste.enable()
        self.addCleanup(ajuste.disable)
        # Un pedido de ejemplo queda "retirado" para su cliente
        datos = temporal.leer()
        pedido = datos["pedidos"][0]
        pedido["estado"] = "retirado"
        temporal.guardar(datos)
        self.numero = pedido["numero"]
        Usuario = get_user_model()
        self.cliente = Usuario.objects.create_user(username=pedido["cliente"]["rut"], password="x", rol="cliente",
                                                   tipo_cliente="particular", email="c@correo.cl", first_name="Ana")
        self.trabajador = Usuario.objects.create_user(username="22.222.222-2", password="x", rol="trabajador",
                                                      email="t@optica.cl", first_name="Luis")

    def reclamar(self, **cambios):
        self.client.force_login(self.cliente)
        datos = {"pedido": self.numero, "motivo": "Cristal rayado o dañado",
                 "detalle": "Se rayó el cristal derecho sin golpes.", **cambios}
        return self.client.post(reverse("pedidos:nueva_garantia"), datos)

    def accion(self, numero, **datos):
        self.client.force_login(self.trabajador)
        return self.client.post(reverse("pedidos:personal_garantia", args=[numero]), datos)

    def test_el_cliente_hace_un_reclamo_con_foto(self):
        foto = SimpleUploadedFile("foto.jpg", b"\xff\xd8\xff prueba", content_type="image/jpeg")
        self.assertRedirects(self.reclamar(foto=foto), reverse("pedidos:mis_garantias"))
        respuesta = self.client.get(reverse("pedidos:mis_garantias"))
        self.assertContains(respuesta, "G-0001")
        self.assertContains(respuesta, "Recibida")
        self.assertEqual(self.client.get(reverse("pedidos:garantia_foto", args=["G-0001"])).status_code, 200)

    def test_sin_detalle_no_se_guarda(self):
        self.assertContains(self.reclamar(detalle="malo"), "Cuéntanos un poco más")

    def test_solo_pedidos_retirados(self):
        datos = temporal.leer()
        datos["pedidos"][0]["estado"] = "listo"
        temporal.guardar(datos)
        self.client.force_login(self.cliente)
        self.assertContains(self.client.get(reverse("pedidos:nueva_garantia")), "lentes que ya retiraste")

    def test_seguimiento_con_el_laboratorio(self):
        self.reclamar()
        self.accion("G-0001", accion="revisar")
        self.accion("G-0001", accion="laboratorio", laboratorio=temporal.LABORATORIOS[0])
        self.assertEqual(buscar(temporal.leer(), "G-0001")["estado"], "en_laboratorio")
        self.accion("G-0001", accion="resolver", accion_realizada="Cambio de cristales", respuesta="Listos para retirar.")
        garantia = buscar(temporal.leer(), "G-0001")
        self.assertEqual(garantia["estado"], "resuelta")
        self.assertEqual([p["responsable"] for p in garantia["historial"]][-1], "Luis")
        # El cliente ve la respuesta
        self.client.force_login(self.cliente)
        self.assertContains(self.client.get(reverse("pedidos:mis_garantias")), "Listos para retirar.")

    def test_rechazar_pide_explicacion(self):
        self.reclamar()
        self.accion("G-0001", accion="revisar")
        self.accion("G-0001", accion="rechazar", respuesta="")
        self.assertEqual(buscar(temporal.leer(), "G-0001")["estado"], "en_revision")
        self.accion("G-0001", accion="rechazar", respuesta="El daño es por un golpe.")
        self.assertEqual(buscar(temporal.leer(), "G-0001")["estado"], "rechazada")

    def test_el_cliente_no_entra_al_panel(self):
        self.client.force_login(self.cliente)
        self.assertEqual(self.client.get(reverse("pedidos:personal_garantias")).status_code, 403)

    def test_otro_cliente_no_ve_la_foto(self):
        foto = SimpleUploadedFile("foto.jpg", b"\xff\xd8\xff prueba", content_type="image/jpeg")
        self.reclamar(foto=foto)
        otro = get_user_model().objects.create_user(username="33.333.333-3", password="x", rol="cliente", email="o@o.cl")
        self.client.force_login(otro)
        self.assertEqual(self.client.get(reverse("pedidos:garantia_foto", args=["G-0001"])).status_code, 404)

    def test_panel_lista_y_detalle(self):
        self.reclamar()
        self.client.force_login(self.trabajador)
        self.assertContains(self.client.get(reverse("pedidos:personal_garantias")), "G-0001")
        self.assertContains(self.client.get(reverse("pedidos:personal_garantia", args=["G-0001"])), "Empezar la revisión")
