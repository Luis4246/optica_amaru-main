"""Pruebas de integración del módulo de recetas (Evaluación 4).

Recorren vistas, formularios, modelos, MariaDB, la carpeta multimedia/, los
correos y el módulo de pedidos con los datos del script del equipo
(apps.pedidos.tests.ConDatosDelScript). Necesitan MariaDB.
"""

from datetime import date
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError
from django.urls import reverse

from apps.nucleo.archivos import sha256
from apps.nucleo.archivos_prueba import PDF_PRUEBA
from apps.pedidos.tests import ConDatosDelScript, cuenta
from apps.pedidos.views import receta_vigente
from apps.recetas.models import Receta


class RecetaDePuntaAPunta(ConDatosDelScript):

    def test_cliente_sube_y_la_optica_la_ve(self):
        """HU05 + HU06: la receta queda en la base y en la carpeta, y aparece en Recetas por revisar."""
        cliente = cuenta("33.333.333-3")
        self.client.force_login(cliente)
        archivo = SimpleUploadedFile("receta dr perez.pdf", PDF_PRUEBA, content_type="application/pdf")
        self.client.post(reverse("recetas:mi_receta"), {"archivo_receta": archivo, "fecha_emision": "2026-11-20"})

        receta = cliente.recetas.first()                                   # la más reciente
        self.assertEqual((receta.estado, receta.nombre_original), ("por_revisar", "receta dr perez.pdf"))
        guardado = Path(receta.archivo.path)
        self.assertNotIn("perez", guardado.name)                          # nombre al azar en multimedia/recetas/
        self.assertEqual(sha256(receta.archivo.open("rb")), receta.sha256)

        self.client.force_login(cuenta("22.222.222-2"))
        pagina = self.client.get(reverse("recetas:por_revisar"))
        self.assertIn(receta.pk, [r["pk"] for r in pagina.context["pendientes"]])
        self.assertEqual(self.client.get(reverse("recetas:ver", args=[receta.pk])).status_code, 200)

    def test_marcar_vencida_avisa_y_pedidos_deja_de_usarla(self):
        """HU06 + HU19: correo al titular y la solicitud de lentes ya no usa esa receta."""
        receta = Receta.objects.get(pk=4)                                   # Carla Vega, carga de 76.123.456-0
        titular, carga = receta.titular, receta.beneficiario
        self.assertEqual(receta_vigente(titular, carga), receta)

        self.client.force_login(cuenta("22.222.222-2"))
        self.client.post(reverse("recetas:marcar", args=[4]), {"estado": "vencida"})

        receta.refresh_from_db()
        self.assertEqual((receta.estado, receta.revisada_por.username), ("vencida", "22.222.222-2"))
        self.assertEqual([m.to for m in mail.outbox], [[titular.email]])
        self.assertIn("Carla Vega", mail.outbox[0].body)
        self.assertIsNone(receta_vigente(titular, carga))

    def test_graduacion_llega_a_la_orden_de_trabajo(self):
        """HU06 + HU12: lo que copia el personal sale impreso en la orden de OA-0003."""
        self.client.force_login(cuenta("22.222.222-2"))
        self.client.post(reverse("recetas:graduacion", args=[3]), {
            "od_esfera": "-2.25", "od_cilindro": "-0.50", "od_eje": "175", "oi_esfera": "-2.00",
            "distancia_pupilar": "63"})
        orden = self.client.get(reverse("pedidos:personal_orden", args=["OA-0003"]))
        for texto in ("-2.25", "-0.50", "175°", "-2.00", "63"):
            self.assertContains(orden, texto)

    def test_archivo_alterado_no_se_entrega(self):
        """PS-10: si el archivo cambia en el disco después de subirlo, la vista responde 409 y lo registra."""
        cliente = cuenta("33.333.333-3")
        self.client.force_login(cliente)
        archivo = SimpleUploadedFile("receta.pdf", PDF_PRUEBA, content_type="application/pdf")
        self.client.post(reverse("recetas:mi_receta"), {"archivo_receta": archivo, "fecha_emision": "2026-11-20"})
        receta = cliente.recetas.first()
        Path(receta.archivo.path).write_bytes(PDF_PRUEBA + b"% alterado")

        with self.assertLogs("apps.nucleo.archivos", "WARNING"):
            respuesta = self.client.get(reverse("recetas:ver", args=[receta.pk]))
        self.assertEqual(respuesta.status_code, 409)

    def test_borrar_la_cuenta_borra_sus_recetas(self):
        """Ley N° 21.719 (supresión): al borrar la cuenta de un cliente se borran sus recetas en cascada."""
        cliente = get_user_model().objects.create_user(username="15.234.678-9", email="carlos@correo.cl",
                                                       rol="cliente", tipo_cliente="particular")
        Receta.objects.create(titular=cliente, archivo="recetas/x.pdf", fecha_emision=date(2026, 11, 20),
                              nombre_original="x.pdf", sha256="0" * 64)
        error = None
        try:
            cliente.delete()
        except IntegrityError as problema:
            error = str(problema)
        self.assertIsNone(error, "MariaDB no dejó borrar la cuenta")
        self.assertFalse(Receta.objects.filter(nombre_original="x.pdf").exists())

    def test_mariadb_exige_titular_o_invitado(self):
        """La restricción CHECK receta_de_titular_o_invitado vive en la base de datos."""
        with self.assertRaises(IntegrityError):
            Receta.objects.create(archivo="recetas/x.pdf", fecha_emision=date(2026, 11, 20),
                                  nombre_original="x.pdf", sha256="0" * 64)
