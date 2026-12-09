"""Pruebas de garantía y reclamos (HU17, HU38)."""

import shutil
import tempfile
from datetime import datetime, timedelta

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from . import opciones
from .models import Pedido, Garantia, PoliticaGarantia, Retiro
from .tests import firma_dibujada, foto_jpg, foto_jpg
from .views_garantia import MOTIVOS, _hace_meses

QR = "https://portal.sidiv.registrocivil.cl/docstatus?RUN={}&type=CEDULA&serial=106123456&mrz=x"

class GarantiaPruebas(TestCase):
    def setUp(self):
        carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, carpeta, ignore_errors=True)

        ajuste = override_settings(MEDIA_ROOT=carpeta)
        ajuste.enable()
        self.addCleanup(ajuste.disable)

        Usuario = get_user_model()

        self.cliente = Usuario.objects.create_user(
            username="33.333.333-3",
            password="x",
            rol="cliente",
            tipo_cliente="particular",
            email="c@correo.cl",
            first_name="Ana",
        )

        self.trabajador = Usuario.objects.create_user(
            username="22.222.222-2",
            password="x",
            rol="trabajador",
            email="t@optica.cl",
            first_name="Luis",
        )

        # Pedido real registrado en la base de datos.
        self.pedido = Pedido.objects.create(
            cliente=self.cliente,
            tipo_cliente="particular",
            cristal="monofocal",
            plazo="5 días hábiles",
            total=50000,
            metodo_firma="dibujo",
            estado="retirado",
        )

        self.retiro = Retiro.objects.create(pedido=self.pedido, quien="titular", nombre="Ana", rut="33.333.333-3",
                                            metodo="dibujo", responsable="Luis")
        self.numero = self.pedido.numero

    def retirado_hace(self, dias):
        Retiro.objects.filter(pk=self.retiro.pk).update(fecha=timezone.now() - timedelta(days=dias))

    def test_hace_meses(self):
        self.assertEqual(_hace_meses(datetime(2026, 8, 31), 6), datetime(2026, 2, 28))
        self.assertEqual(_hace_meses(datetime(2026, 3, 15), 6), datetime(2025, 9, 15))
        self.assertEqual(_hace_meses(datetime(2026, 6, 10), 6), datetime(2025, 12, 10))

    def test_dentro_de_los_6_meses_se_puede_reclamar(self):
        self.retirado_hace(170)
        self.assertRedirects(self.reclamar(), reverse("pedidos:mis_garantias"))

    def test_pasados_los_6_meses_no_se_puede_reclamar(self):
        self.retirado_hace(200)
        self.assertContains(self.reclamar(), "lentes que ya retiraste")
        self.assertFalse(Garantia.objects.exists())

    def test_el_cliente_ve_las_garantias_de_la_optica(self):
        PoliticaGarantia.objects.create(nombre="Armazón", cobertura="Soldaduras y bisagras.", meses=12)
        PoliticaGarantia.objects.create(nombre="Antigua", cobertura="x", meses=24, activa=False)
        self.client.force_login(self.cliente)
        respuesta = self.client.get(reverse("pedidos:mis_garantias"))
        self.assertContains(respuesta, "Soldaduras y bisagras.")
        self.assertNotContains(respuesta, "Antigua")
        self.assertEqual(respuesta.context["meses"], 12)

    def test_una_garantia_mas_larga_alarga_el_plazo(self):
        self.retirado_hace(300)
        self.assertContains(self.reclamar(), "lentes que ya retiraste")         # con la de 6 meses
        PoliticaGarantia.objects.create(nombre="Armazón", cobertura="Soldaduras.", meses=12)
        self.assertRedirects(self.reclamar(), reverse("pedidos:mis_garantias"))

    def test_muestra_la_fecha_del_retiro(self):
        self.retirado_hace(10)
        fecha = timezone.localtime(Retiro.objects.get(pk=self.retiro.pk).fecha).strftime("%d/%m/%Y")
        self.client.force_login(self.cliente)
        self.assertContains(self.client.get(reverse("pedidos:nueva_garantia")), fecha)
        self.reclamar()
        numero = Garantia.objects.get(pedido=self.pedido).numero
        self.client.force_login(self.trabajador)
        self.assertContains(self.client.get(reverse("pedidos:personal_garantia", args=[numero])), f"Retirado el {fecha}")


    def reclamar(self, **cambios):
        self.client.force_login(self.cliente)
        datos = {"pedido": self.numero, "motivo": "Cristal rayado de fábrica",
                 "detalle": "Se rayó el cristal derecho sin golpes.", **cambios}
        return self.client.post(reverse("pedidos:nueva_garantia"), datos)

    def accion(self, numero, **datos):
        self.client.force_login(self.trabajador)
        return self.client.post(reverse("pedidos:personal_garantia", args=[numero]), datos)

    # ----- Lo primero: pedir al cliente que traiga los lentes (correo y WhatsApp) -----

    def test_al_reclamar_le_llega_el_correo_para_traer_los_lentes(self):
        from django.core import mail
        mail.outbox.clear()
        self.reclamar()
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("trae tus lentes", mail.outbox[0].subject)
        self.assertEqual(mail.outbox[0].to, ["c@correo.cl"])

    def test_el_personal_ve_el_boton_para_pedir_los_lentes(self):
        self.cliente.telefono = "+56 9 9876 1823"
        self.cliente.save(update_fields=["telefono"])
        self.reclamar()
        numero = Garantia.objects.get(pedido=self.pedido).numero
        self.client.force_login(self.trabajador)
        respuesta = self.client.get(reverse("pedidos:personal_garantia", args=[numero]))
        self.assertContains(respuesta, "Pedir que traiga los lentes")
        self.assertContains(respuesta, "https://wa.me/56998761823?text=")
        self.assertContains(respuesta, "Ya trajo los lentes: empezar la revisión")

    def test_el_cliente_hace_un_reclamo_con_foto(self):
        foto = SimpleUploadedFile("foto.jpg", foto_jpg(), content_type="image/jpeg")
        self.assertRedirects(self.reclamar(foto=foto), reverse("pedidos:mis_garantias"))
        # El número lo da la base (en MariaDB no vuelve atrás entre pruebas)
        numero = Garantia.objects.get(pedido=self.pedido).numero
        respuesta = self.client.get(reverse("pedidos:mis_garantias"))
        self.assertContains(respuesta, numero)
        self.assertContains(respuesta, "Recibida")
        self.assertEqual(self.client.get(reverse("pedidos:garantia_foto", args=[numero])).status_code, 200)

    def test_sin_detalle_no_se_guarda(self):
        self.assertContains(self.reclamar(detalle="malo"), "Cuéntanos un poco más")

    def test_solo_pedidos_retirados(self):
        self.pedido.estado = "listo"
        self.pedido.save(update_fields=["estado"])

        self.client.force_login(self.cliente)

        respuesta = self.client.get(
            reverse("pedidos:nueva_garantia")
        )

        self.assertContains(
            respuesta,
            "lentes que ya retiraste"
        )


    def test_seguimiento_con_el_laboratorio(self):
        self.reclamar()

        garantia = Garantia.objects.get(pedido=self.pedido)

        self.accion(garantia.numero, accion="revisar")
        # Sin folio no se envía
        self.accion(garantia.numero, accion="laboratorio", laboratorio=opciones.laboratorios()[0])
        garantia.refresh_from_db()
        self.assertEqual(garantia.estado, "en_revision")

        self.accion(garantia.numero, accion="laboratorio", laboratorio=opciones.laboratorios()[0], folio="45821")
        garantia.refresh_from_db()
        self.assertEqual(garantia.estado, "en_laboratorio")
        self.assertEqual(garantia.folio_laboratorio, "45821")
        self.assertIsNotNone(garantia.enviada_laboratorio)

        # No se resuelve mientras está en el laboratorio
        self.accion(garantia.numero, accion="resolver", accion_realizada="Reemplazo de cristal")
        garantia.refresh_from_db()
        self.assertEqual(garantia.estado, "en_laboratorio")

        self.accion(garantia.numero, accion="recibir")
        garantia.refresh_from_db()
        self.assertEqual(garantia.estado, "recibida_laboratorio")
        self.assertIsNotNone(garantia.recibida_laboratorio)

        self.accion(
            garantia.numero,
            accion="resolver",
            accion_realizada="Reemplazo de cristal",
            respuesta="Listos para retirar.",
        )

        garantia.refresh_from_db()

        self.assertEqual(garantia.estado, "resuelta")

        ultimo = garantia.historial.last()
        self.assertEqual(ultimo.responsable, "Luis")

        self.client.force_login(self.cliente)

        self.assertContains(
            self.client.get(reverse("pedidos:mis_garantias")),
            "Listos para retirar.",
        )



    def resuelta(self):
        self.reclamar()
        garantia = Garantia.objects.get(pedido=self.pedido)
        Garantia.objects.filter(pk=garantia.pk).update(estado="resuelta", accion="Reparación")
        return garantia.numero

    def test_entrega_con_firma(self):
        numero = self.resuelta()
        self.accion(numero, accion="entregar", metodo="dibujo", firma=firma_dibujada())
        garantia = Garantia.objects.get(pedido=self.pedido)
        self.assertEqual(garantia.estado, "entregada")
        self.assertEqual(garantia.entregada_por, "Luis")
        self.assertTrue(garantia.entrega_firma)

    def test_entrega_sin_firma_no_se_registra(self):
        numero = self.resuelta()
        self.accion(numero, accion="entregar", metodo="dibujo", firma="")
        self.assertEqual(Garantia.objects.get(pedido=self.pedido).estado, "resuelta")

    def test_entrega_con_qr_de_la_cedula(self):
        numero = self.resuelta()
        self.accion(numero, accion="entregar", metodo="qr", acepto_qr="on", qr_cedula=QR.format("33333333-3"))
        garantia = Garantia.objects.get(pedido=self.pedido)
        self.assertEqual(garantia.estado, "entregada")
        self.assertEqual(garantia.entrega_serie_cedula, "106123456")

    def test_entrega_con_qr_de_otra_persona(self):
        numero = self.resuelta()
        self.accion(numero, accion="entregar", metodo="qr", acepto_qr="on", qr_cedula=QR.format("15234678-6"))
        self.assertEqual(Garantia.objects.get(pedido=self.pedido).estado, "resuelta")

    def test_motivos_de_la_ficha(self):
        self.assertIn("Falla de fotocromático", MOTIVOS)
        self.assertEqual(len(MOTIVOS), 9)

    def test_varias_fotos(self):
        fotos = [SimpleUploadedFile(f"f{n}.jpg", foto_jpg(), content_type="image/jpeg") for n in range(4)]
        self.reclamar(foto=fotos)
        garantia = Garantia.objects.get(pedido=self.pedido)
        self.assertEqual(garantia.archivos.count(), 3)          # MAXIMO_FOTOS
        url = reverse("pedidos:garantia_foto", args=[garantia.numero, 3])
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.client.get(reverse("pedidos:garantia_foto", args=[garantia.numero, 4])).status_code, 404)

    def test_rechazar_pide_explicacion(self):
        self.reclamar()

        garantia = Garantia.objects.get(pedido=self.pedido)

        self.accion(garantia.numero, accion="revisar")

        self.accion(
            garantia.numero,
            accion="rechazar",
            respuesta="",
        )

        garantia.refresh_from_db()
        self.assertEqual(garantia.estado, "en_revision")

        self.accion(
            garantia.numero,
            accion="rechazar",
            respuesta="El daño es por un golpe.",
        )

        garantia.refresh_from_db()
        self.assertEqual(garantia.estado, "rechazada")


    def test_el_cliente_no_entra_al_panel(self):
        self.client.force_login(self.cliente)
        self.assertEqual(self.client.get(reverse("pedidos:personal_garantias")).status_code, 403)

    def test_otro_cliente_no_ve_la_foto(self):
        foto = SimpleUploadedFile(
            "foto.jpg",
            foto_jpg(),
            content_type="image/jpeg",
        )

        self.reclamar(foto=foto)
        garantia = Garantia.objects.get(pedido=self.pedido)

        otro = get_user_model().objects.create_user(
            username="44.444.444-4",
            password="x",
            rol="cliente",
            tipo_cliente="particular",
            email="o@o.cl",
        )

        self.client.force_login(otro)

        respuesta = self.client.get(
            reverse("pedidos:garantia_foto", args=[garantia.numero])
        )

        self.assertEqual(respuesta.status_code, 404)

    def test_panel_lista_y_detalle(self):
        self.assertRedirects(
            self.reclamar(),
            reverse("pedidos:mis_garantias"),
        )

        garantia = Garantia.objects.get(pedido=self.pedido)

        self.client.force_login(self.trabajador)

        respuesta_lista = self.client.get(
            reverse("pedidos:personal_garantias")
        )

        self.assertContains(
            respuesta_lista,
            garantia.numero,
        )

        respuesta_detalle = self.client.get(
            reverse(
                "pedidos:personal_garantia",
                args=[garantia.numero],
            )
        )

        self.assertContains(
            respuesta_detalle,
            "Ya trajo los lentes: empezar la revisión",
        )

    def test_detalle_en_cada_estado(self):
        self.reclamar()
        garantia = Garantia.objects.get(pedido=self.pedido)
        url = reverse("pedidos:personal_garantia", args=[garantia.numero])
        textos = {"en_laboratorio": "Volvió del laboratorio", "recibida_laboratorio": "¿Qué se hizo?",
                  "resuelta": "Registrar entrega", "entregada": "No hay nada pendiente"}
        self.client.force_login(self.trabajador)
        for estado, texto in textos.items():
            Garantia.objects.filter(pk=garantia.pk).update(estado=estado, entregada=timezone.now())
            self.assertContains(self.client.get(url), texto)
        self.client.force_login(self.cliente)
        self.assertContains(self.client.get(reverse("pedidos:mis_garantias")), "Entregada")

    def test_qr_del_pedido_lleva_a_la_garantia(self):
        self.client.force_login(self.cliente)
        respuesta = self.client.get(reverse("pedidos:imprimir", args=[self.numero]))
        self.assertContains(respuesta, f"Garantía del pedido {self.numero}")
        self.client.force_login(self.trabajador)
        self.assertContains(self.client.get(reverse("pedidos:personal_detalle", args=[self.numero])), "QR de la garantía")
        # El enlace del QR abre el formulario con el pedido ya elegido
        self.client.force_login(self.cliente)
        self.assertContains(self.client.get(reverse("pedidos:nueva_garantia") + f"?pedido={self.numero}"), self.numero)
