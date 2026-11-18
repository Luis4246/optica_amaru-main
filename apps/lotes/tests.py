"""Pruebas de los lotes y la autorización de descuento (HU28, HU37)."""

from django.contrib.auth import get_user_model
from django.core import mail
from django.urls import reverse

from apps.pedidos import temporal
from apps.pedidos.tests import ConDatosTemporales


class LotesPruebas(ConDatosTemporales):
    def setUp(self):
        super().setUp()
        Usuario = get_user_model()
        self.trabajador = Usuario.objects.create_user(
            username="12.345.678-5", password="clave12345", rol="trabajador",
            first_name="Luis", last_name="Flores", email="t@correo.cl")
        self.gerente = Usuario.objects.create_user(
            username="11.111.111-1", password="clave12345", rol="gerente",
            first_name="Marcela", last_name="Quispe", email="g@correo.cl")

    def armar_lote_minera(self):
        self.client.force_login(self.trabajador)
        return self.client.post(reverse("lotes:lista"), {"empresa": "Minera Norte", "pedidos": ["OA-0007", "OA-0006"]})

    def test_lista_agrupa_por_empresa(self):
        self.client.force_login(self.trabajador)
        respuesta = self.client.get(reverse("lotes:lista"))
        self.assertContains(respuesta, "Armar lote de Minera Norte")
        self.assertContains(respuesta, "Armar lote de Constructora Altiplano")

    def test_armar_lote(self):
        respuesta = self.armar_lote_minera()
        self.assertRedirects(respuesta, reverse("lotes:detalle", args=["L-0003"]))
        datos = temporal.leer()
        self.assertEqual(temporal.buscar_lote(datos, "L-0003")["estado"], "por_revisar")
        self.assertEqual(temporal.buscar_pedido(datos, "OA-0007")["folio"], "L-0003/01")

    def test_no_mezcla_empresas(self):
        self.client.force_login(self.trabajador)
        self.client.post(reverse("lotes:lista"), {"empresa": "Minera Norte", "pedidos": ["OA-0007", "OA-0005"]})
        self.assertEqual(temporal.buscar_lote(temporal.leer(), "L-0003")["pedidos"], ["OA-0007"])

    def test_solo_la_gerente_envia(self):
        self.armar_lote_minera()
        url = reverse("lotes:accion", args=["L-0003"])
        self.assertEqual(self.client.post(url, {"accion": "enviar"}).status_code, 403)
        self.client.force_login(self.gerente)
        self.client.post(url, {"accion": "enviar"})
        self.assertEqual(temporal.buscar_lote(temporal.leer(), "L-0003")["estado"], "enviado")

    def test_respuestas_de_la_empresa(self):
        self.armar_lote_minera()
        url = reverse("lotes:accion", args=["L-0003"])
        self.client.force_login(self.gerente)
        self.client.post(url, {"accion": "enviar"})
        self.client.force_login(self.trabajador)
        self.client.post(url, {"accion": "responder", "pedido": "OA-0007", "respuesta": "autorizado"})
        self.client.post(url, {"accion": "responder", "pedido": "OA-0006", "respuesta": "rechazado"})
        datos = temporal.leer()
        self.assertEqual(temporal.buscar_pedido(datos, "OA-0007")["estado"], "recibido")
        self.assertEqual(temporal.buscar_pedido(datos, "OA-0006")["estado"], "rechazado")
        self.assertEqual(temporal.buscar_lote(datos, "L-0003")["estado"], "respondido")
        # HU19: solo el no autorizado recibe correo, con el enlace para decidir
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["camila.flores@correo.cl"])
        self.assertIn("OA-0006", mail.outbox[0].subject)
        self.assertIn("Minera Norte no autorizó", mail.outbox[0].body)
        self.assertIn(reverse("pedidos:detalle", args=["OA-0006"]), mail.outbox[0].body)

    def test_pdf_y_autorizacion(self):
        self.armar_lote_minera()
        respuesta = self.client.get(reverse("lotes:imprimir", args=["L-0003"]))
        self.assertContains(respuesta, "Autorización de descuento por planilla", count=2)
        autorizacion = self.client.get(reverse("lotes:autorizacion", args=["OA-0007"]))
        self.assertContains(autorizacion, "16.234.561-3")
        self.assertContains(autorizacion, "B-20431")
        # Un pedido particular no tiene autorización de descuento
        self.assertEqual(self.client.get(reverse("lotes:autorizacion", args=["OA-0008"])).status_code, 404)
