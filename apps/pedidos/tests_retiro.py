"""Pruebas del retiro de los lentes y de la firma con código (HU16, HU25, HU26, HU30, HU31)."""

import re

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase
from django.urls import reverse

from .models import Pedido, Retiro
from .tests import ConDatosDelScript, cuenta, firma_dibujada, guardado
from .views_retiro import run_del_qr, serie_del_qr

# OA-0008 del script está "listo" para retiro (33.333.333-3, particular, falta el saldo)
QR = "https://portal.sidiv.registrocivil.cl/docstatus?RUN={}&type=CEDULA&serial=A1&mrz=x"


class RetiroBase(ConDatosDelScript):

    def setUp(self):
        super().setUp()
        self.client.force_login(cuenta("22.222.222-2"))
        self.numero = "OA-0008"
        # Que el titular tenga un correo propio de la prueba para el código y el aviso
        get_user_model().objects.filter(username="33.333.333-3").update(email="titular@correo.cl")
        self.pedido = guardado(self.numero)
        self.url = reverse("pedidos:personal_retiro", args=[self.numero])

    def guardado(self):
        return guardado(self.numero)

    def registrar(self, **datos):
        base = {"accion": "registrar", "quien": "titular", "metodo": "dibujo", "firma": firma_dibujada(),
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
        self.assertEqual(pedido["retiro"]["responsable"], "Trabajador Prueba")
        self.assertEqual(pedido["pago"]["estado"], "pagado")                 # el saldo se cobró al retirar
        self.assertRegex(Retiro.objects.get(pedido_id=8).firma_archivo, r"^sha256-[0-9a-f]{28}\.png$")

    def test_firma_vacia_no_registra(self):
        self.assertContains(self.registrar(firma="data:image/png;base64,x"), "Falta la firma dibujada.")
        self.assertEqual(self.guardado()["estado"], "listo")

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
        self.registrar(metodo="qr", firma="", acepto_qr="on", qr_cedula=QR.format(rut.replace(".", "")))
        self.assertEqual(self.guardado()["retiro"]["metodo"], "QR de la cédula")
        self.assertEqual(self.guardado()["retiro"]["serie_cedula"], "A1")

    def test_qr_sin_acepto_no_registra(self):
        rut = self.pedido["cliente"]["rut"]
        respuesta = self.registrar(metodo="qr", firma="", qr_cedula=QR.format(rut.replace(".", "")))
        self.assertContains(respuesta, "acepta recibir")
        self.assertEqual(self.guardado()["estado"], "listo")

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
        self.client.force_login(cuenta("33.333.333-3"))
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_leer_el_run_del_qr(self):
        self.assertEqual(run_del_qr(QR.format("15234678-6")), "15.234.678-6")
        self.assertEqual(run_del_qr("texto cualquiera"), "")
        self.assertEqual(serie_del_qr(QR.format("15234678-6")), "A1")

    def test_leer_el_run_de_otros_formatos_de_qr(self):
        # Clave en minúscula, RUN con puntos, o el RUN suelto en el texto
        self.assertEqual(run_del_qr("https://x.cl/doc?run=15.234.678-6&serie=B2"), "15.234.678-6")
        self.assertEqual(serie_del_qr("https://x.cl/doc?run=15.234.678-6&serie=B2"), "B2")
        self.assertEqual(run_del_qr("CEDULA 15234678-6 CHILE"), "15.234.678-6")
        self.assertEqual(run_del_qr("CEDULA 15234678-5 CHILE"), "")          # dígito verificador malo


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
        self.assertEqual(Pedido.objects.get(invitado__rut="18.765.432-7").get_metodo_firma_display(), "Código por correo")

    def test_codigo_incorrecto_no_firma(self):
        self.client.post(self.firmar, {"accion": "enviar_codigo"})
        self.client.post(self.firmar, {"metodo": "codigo", "codigo": "000000", "acepto": "on"})
        self.assertFalse(Pedido.objects.filter(invitado__rut="18.765.432-7").exists())
