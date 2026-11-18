"""Pruebas del retiro de los lentes y de la firma con código (HU16, HU25, HU26, HU30, HU31)."""

import re
import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse

from . import temporal
from .views_retiro import run_del_qr

# OA-0005 de los datos de ejemplo está "listo" para retiro
QR = "https://portal.sidiv.registrocivil.cl/docstatus?RUN={}&type=CEDULA&serial=A1&mrz=x"


class RetiroBase(TestCase):

    def setUp(self):
        carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, carpeta, ignore_errors=True)
        ajuste = override_settings(MEDIA_ROOT=carpeta)
        ajuste.enable()
        self.addCleanup(ajuste.disable)
        self.trabajador = get_user_model().objects.create_user(
            username="22.222.222-2", password="x", rol="trabajador", email="t@optica.cl", first_name="Luis")
        self.client.force_login(self.trabajador)
        datos = temporal.leer()
        self.pedido = next(p for p in temporal.todos_los_pedidos(datos) if p["estado"] == "listo")
        # Que el titular tenga correo para el código y el aviso
        for p in datos["pedidos"]:
            if p["numero"] == self.pedido["numero"]:
                p["cliente"]["correo"] = "titular@correo.cl"
        temporal.guardar(datos)
        self.numero = self.pedido["numero"]
        self.url = reverse("pedidos:personal_retiro", args=[self.numero])

    def guardado(self):
        return temporal.buscar_pedido(temporal.leer(), self.numero)

    def registrar(self, **datos):
        base = {"accion": "registrar", "quien": "titular", "metodo": "dibujo", "firma": "data:image/png;base64,x",
                "cedula_revisada": "on", "medio_saldo": "Efectivo"}
        return self.client.post(self.url, {**base, **datos})


class RetiroPruebas(RetiroBase):

    def test_muestra_el_formulario(self):
        respuesta = self.client.get(self.url)
        self.assertContains(respuesta, "Registrar retiro")
        self.assertContains(respuesta, "QR cédula")

    def test_el_detalle_lleva_al_retiro(self):
        respuesta = self.client.get(reverse("pedidos:personal_detalle", args=[self.numero]))
        self.assertContains(respuesta, self.url)

    def test_retiro_del_titular_con_firma(self):
        self.assertRedirects(self.registrar(), reverse("pedidos:personal_detalle", args=[self.numero]))
        pedido = self.guardado()
        self.assertEqual(pedido["estado"], "retirado")
        self.assertEqual(pedido["retiro"]["metodo"], "firma dibujada")
        self.assertEqual(pedido["retiro"]["responsable"], "Luis")

    def test_sin_cedula_revisada_no_registra(self):
        respuesta = self.registrar(cedula_revisada="")
        self.assertContains(respuesta, "revisaste la cédula")
        self.assertEqual(self.guardado()["estado"], "listo")

    def test_tercero_avisa_al_titular(self):
        self.registrar(quien="tercero", tercero_nombre="Ana Soto", tercero_rut="15.234.678-6", tercero_relacion="Pareja")
        pedido = self.guardado()
        self.assertEqual(pedido["retiro"]["quien"], "tercero")
        self.assertEqual(pedido["retiro"]["rut"], "15.234.678-6")
        self.assertEqual(mail.outbox[-1].to, ["titular@correo.cl"])
        self.assertIn("Ana Soto", mail.outbox[-1].body)

    def test_tercero_sin_datos(self):
        respuesta = self.registrar(quien="tercero")
        self.assertContains(respuesta, "nombre de quien retira")
        self.assertEqual(self.guardado()["estado"], "listo")

    def test_qr_de_la_cedula(self):
        rut = self.pedido["cliente"]["rut"]
        self.registrar(metodo="qr", firma="", qr_cedula=QR.format(rut.replace(".", "")))
        self.assertEqual(self.guardado()["retiro"]["metodo"], "QR de la cédula")

    def test_qr_de_otra_persona(self):
        respuesta = self.registrar(metodo="qr", firma="", qr_cedula=QR.format("15234678-6"))
        self.assertContains(respuesta, "no es de quien retira")

    def test_codigo_al_correo_del_titular(self):
        self.client.post(self.url, {"accion": "enviar_codigo", "metodo": "codigo"})
        codigo = re.search(r"\b(\d{6})\b", mail.outbox[-1].body).group(1)
        self.assertEqual(mail.outbox[-1].to, ["titular@correo.cl"])
        self.registrar(metodo="codigo", firma="", codigo=codigo)
        self.assertEqual(self.guardado()["retiro"]["metodo"], "código por correo")

    def test_codigo_incorrecto(self):
        self.client.post(self.url, {"accion": "enviar_codigo", "metodo": "codigo"})
        self.assertContains(self.registrar(metodo="codigo", firma="", codigo="000000"), "no es correcto")

    def test_solo_pedidos_listos(self):
        self.registrar()
        self.assertRedirects(self.client.get(self.url), reverse("pedidos:personal_detalle", args=[self.numero]))

    def test_cliente_no_entra(self):
        cliente = get_user_model().objects.create_user(username="33.333.333-3", password="x", rol="cliente", email="c@c.cl")
        self.client.force_login(cliente)
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_leer_el_run_del_qr(self):
        self.assertEqual(run_del_qr(QR.format("15234678-6")), "15.234.678-6")
        self.assertEqual(run_del_qr("texto cualquiera"), "")


class FirmaConCodigoPruebas(TestCase):
    """Firmar el presupuesto con el código que llega al correo (HU31)."""

    def setUp(self):
        from .tests_invitado import InvitadoBase
        self.base = InvitadoBase(methodName="setUp")
        self.base.client = self.client
        self.base.setUp()
        self.base.paso1()
        self.base.verificar()
        self.client.post(reverse("pedidos:invitado_lente"), {"color": "Negro", "talla": "M", "cristal": "monofocal"})
        self.firmar = reverse("pedidos:invitado_firmar")

    def tearDown(self):
        self.base.doCleanups()

    def test_pide_el_codigo_y_firma_con_el(self):
        respuesta = self.client.post(self.firmar, {"accion": "enviar_codigo"})
        self.assertRedirects(respuesta, self.firmar + "?metodo=codigo")
        self.assertContains(self.client.get(self.firmar + "?metodo=codigo"), "Reenviar código")
        codigo = re.search(r"\b(\d{6})\b", mail.outbox[-1].body).group(1)
        self.client.post(self.firmar, {"metodo": "codigo", "codigo": codigo, "acepto": "on"})
        self.assertEqual(temporal.pedidos_del_cliente("18.765.432-7")[0]["metodo_firma"], "Código por correo")

    def test_codigo_incorrecto_no_firma(self):
        self.client.post(self.firmar, {"accion": "enviar_codigo"})
        self.client.post(self.firmar, {"metodo": "codigo", "codigo": "000000", "acepto": "on"})
        self.assertEqual(temporal.pedidos_del_cliente("18.765.432-7"), [])
