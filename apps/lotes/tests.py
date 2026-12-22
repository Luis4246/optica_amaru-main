"""Pruebas de los lotes y la autorización de descuento (HU28, HU37).

Usan el script de datos ficticios: esperan autorización, sin lote, OA-0011
(Empresa Vigente, 55.555.555-5) y OA-0012 (Minera Ejemplo, 77.777.777-7).
"""

from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase
from django.urls import reverse

from apps.pedidos.models import Lote, Pedido
from apps.pedidos.presentar import texto_autorizacion
from apps.pedidos.tests import ConDatosDelScript, cuenta, guardado
from apps.nucleo.archivos_prueba import PDF_PRUEBA


class LotesPruebas(ConDatosDelScript):
    def setUp(self):
        super().setUp()
        self.trabajador = cuenta("22.222.222-2")
        self.gerente = cuenta("11.111.111-1")
        self.client.force_login(self.trabajador)

    def armar_lote(self, empresa, *pedidos):
        """Arma el lote y lo devuelve (el número lo da la base)."""
        self.client.force_login(self.trabajador)
        respuesta = self.client.post(reverse("lotes:lista"), {"empresa": empresa, "pedidos": list(pedidos)})
        lote = Lote.objects.latest("pk")
        self.assertRedirects(respuesta, reverse("lotes:detalle", args=[lote.numero]))
        return lote

    def enviar(self, lote):
        self.client.force_login(self.gerente)
        self.client.post(reverse("lotes:accion", args=[lote.numero]), {"accion": "enviar"})
        self.client.force_login(self.trabajador)

    def test_lista_agrupa_por_empresa(self):
        respuesta = self.client.get(reverse("lotes:lista"))
        # Una tarjeta por empresa, cada una con su botón "Armar lote"
        self.assertContains(respuesta, 'aria-label="Armar lote de Empresa Vigente"')
        self.assertContains(respuesta, 'aria-label="Armar lote de Minera Ejemplo"')
        for numero in ("L-0001", "L-0002", "L-0003"):              # los respondidos del script
            self.assertContains(respuesta, numero)

    def test_armar_lote(self):
        lote = self.armar_lote("Empresa Vigente", "OA-0011")
        self.assertEqual(lote.estado, "por_revisar")
        self.assertEqual(guardado("OA-0011")["folio"], f"{lote.numero}/01")
        self.assertEqual(guardado("OA-0011")["lote"], lote.numero)
        self.assertEqual(guardado("OA-0011")["historial"][-1]["texto"], f"Agregado al lote {lote.numero}")

    def test_no_mezcla_empresas(self):
        lote = self.armar_lote("Empresa Vigente", "OA-0011", "OA-0012")
        self.assertEqual([p.numero for p in lote.pedidos.all()], ["OA-0011"])
        self.assertEqual(guardado("OA-0012")["lote"], "")

    def test_solo_la_gerente_envia(self):
        lote = self.armar_lote("Empresa Vigente", "OA-0011")
        url = reverse("lotes:accion", args=[lote.numero])
        self.assertEqual(self.client.post(url, {"accion": "enviar"}).status_code, 403)
        self.enviar(lote)
        lote.refresh_from_db()
        self.assertEqual((lote.estado, lote.enviado_por), ("enviado", "Gerente Prueba"))

    def test_respuestas_de_la_empresa(self):
        vigente = self.armar_lote("Empresa Vigente", "OA-0011")
        minera = self.armar_lote("Minera Ejemplo", "OA-0012")
        self.enviar(vigente)
        self.enviar(minera)
        self.client.post(reverse("lotes:accion", args=[vigente.numero]),
                         {"accion": "responder", "pedido": "OA-0011", "respuesta": "autorizado"})
        self.client.post(reverse("lotes:accion", args=[minera.numero]),
                         {"accion": "responder", "pedido": "OA-0012", "respuesta": "rechazado"})
        self.assertEqual(guardado("OA-0011")["estado"], "recibido")
        self.assertEqual(guardado("OA-0011")["historial"][-1]["estado"], "autorizado")
        self.assertEqual(guardado("OA-0012")["estado"], "rechazado")
        vigente.refresh_from_db()
        self.assertEqual(vigente.estado, "respondido")
        # HU19: los dos reciben correo; el no autorizado, con el enlace para decidir
        self.assertEqual(len(mail.outbox), 2)
        autorizado, no_autorizado = mail.outbox
        self.assertEqual(autorizado.to, [cuenta("55.555.555-5").email])
        self.assertIn("autorizó el pedido OA-0011", autorizado.subject)
        self.assertEqual(no_autorizado.to, [cuenta("77.777.777-7").email])
        self.assertIn("OA-0012", no_autorizado.subject)
        self.assertIn("Minera Ejemplo no autorizó", no_autorizado.body)
        self.assertIn(reverse("pedidos:detalle", args=["OA-0012"]), no_autorizado.body)

    def test_quitar_el_ultimo_pedido_borra_el_lote(self):
        lote = self.armar_lote("Empresa Vigente", "OA-0011")
        self.client.post(reverse("lotes:accion", args=[lote.numero]), {"accion": "quitar", "pedido": "OA-0011"})
        self.assertEqual(guardado("OA-0011")["lote"], "")
        self.assertFalse(Lote.objects.filter(pk=lote.pk).exists())

    def test_pdf_y_autorizacion(self):
        respuesta = self.client.get(reverse("lotes:imprimir", args=["L-0003"]))
        self.assertContains(respuesta, "Autorización de descuento por planilla", count=1)     # un pedido: OA-0006
        autorizacion = self.client.get(reverse("lotes:autorizacion", args=["OA-0011"]))
        self.assertContains(autorizacion, "55.555.555-5")
        self.assertContains(autorizacion, "Empresa Vigente")
        # Un pedido particular no tiene autorización de descuento
        self.assertEqual(self.client.get(reverse("lotes:autorizacion", args=["OA-0013"])).status_code, 404)

    def test_la_autorizacion_lleva_la_firma_de_la_app(self):
        """La firma que dibujó el trabajador al aceptar va sobre la línea, con su respaldo."""
        Pedido.objects.filter(pk=11).update(firma_archivo="sha256-" + "a" * 28 + ".png",
                                            presupuesto_huella="b" * 64)
        respuesta = self.client.get(reverse("lotes:autorizacion", args=["OA-0011"]))
        self.assertContains(respuesta, 'class="hoja__firma-imagen"')
        self.assertContains(respuesta, reverse("pedidos:personal_firma", args=["OA-0011"]))
        self.assertContains(respuesta, "Firmado electrónicamente por")
        self.assertContains(respuesta, "(firma dibujada)")
        self.assertContains(respuesta, "b" * 16)                 # código de verificación del presupuesto
        # Sin imagen guardada (datos del script) no hay imagen, pero sí el respaldo
        Pedido.objects.filter(pk=11).update(firma_archivo="")
        respuesta = self.client.get(reverse("lotes:autorizacion", args=["OA-0011"]))
        self.assertNotContains(respuesta, 'class="hoja__firma-imagen"')
        self.assertContains(respuesta, "Firmado electrónicamente por")


class FormatoSindicatoPruebas(ConDatosDelScript):
    """HU37: el formato de cada sindicato y la autorización escaneada."""

    def setUp(self):
        super().setUp()
        self.client.force_login(cuenta("22.222.222-2"))
        self.url = reverse("lotes:autorizacion", args=["OA-0011"])

    def test_texto_y_huella_del_sindicato(self):
        convenio = Pedido.objects.get(pk=11).convenio
        convenio.sindicato, convenio.pide_huella = "Sindicato N°1 Vigente", True
        convenio.texto_autorizacion = "Yo, {nombre}, RUT {rut}, autorizo descontar {monto} en {cuotas} cuotas. {otra}"
        convenio.save()
        respuesta = self.client.get(self.url)
        self.assertContains(respuesta, "Sindicato N°1 Vigente")
        self.assertContains(respuesta, "RUT 55.555.555-5, autorizo descontar")
        self.assertContains(respuesta, "{otra}")                   # una marca desconocida queda igual
        self.assertContains(respuesta, "la pide el sindicato")

    def test_sin_texto_usa_el_de_la_optica(self):
        respuesta = self.client.get(self.url)
        self.assertContains(respuesta, "según el convenio vigente")
        self.assertNotContains(respuesta, "la pide el sindicato")

    def test_adjuntar_la_escaneada(self):
        subir = reverse("lotes:subir_autorizacion", args=["OA-0011"])
        self.client.post(subir, {"escaneada": SimpleUploadedFile("a.exe", b"x")})
        self.assertFalse(Pedido.objects.get(pk=11).autorizacion_escaneada)

        self.client.post(subir, {"escaneada": SimpleUploadedFile("firmada.pdf", PDF_PRUEBA)})
        self.assertTrue(Pedido.objects.get(pk=11).autorizacion_escaneada)
        self.assertEqual(self.client.get(reverse("lotes:ver_autorizacion", args=["OA-0011"])).status_code, 200)

        self.client.force_login(cuenta("55.555.555-5"))           # el cliente no la ve
        self.assertEqual(self.client.get(reverse("lotes:ver_autorizacion", args=["OA-0011"])).status_code, 403)


class TextoAutorizacionPruebas(SimpleTestCase):
    def test_llaves_sueltas_no_rompen(self):
        datos = {"cliente": {"nombre": "Ana", "rut": "1-9", "domicilio": ""}, "empresa": "E", "paga_clp": "$1",
                 "cuotas": 2, "valor_cuota_clp": "$1", "mes_inicio": "Enero", "beneficiario": "Ana", "boleta": "",
                 "folio": ""}
        self.assertEqual(texto_autorizacion("Yo {nombre} {", datos), "Yo {nombre} {")
        self.assertEqual(texto_autorizacion("Yo {nombre}, {cuotas} cuotas", datos), "Yo Ana, 2 cuotas")
