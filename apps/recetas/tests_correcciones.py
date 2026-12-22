"""Correcciones del módulo de recetas tras la Evaluación 4 (informe de testing).

Cada clase prueba una corrección que antes era solo una propuesta:
antigüedad en meses del calendario, Recetas por revisar paginada, estados
según el diagrama, un solo correo aunque marquen a la vez, borrar la cuenta
con recetas, PDF falso rechazado, registro de quién abre una receta y la
limpieza de recetas vencidas.
"""

import threading
from pathlib import Path
from datetime import date, timedelta
from io import StringIO

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import connection
from django.test import Client
from django.urls import reverse

from apps.nucleo.archivos import pdf_valido
from apps.nucleo.archivos_prueba import PDF_PRUEBA
from apps.nucleo.pruebas import ConcurrenciaTestCase
from apps.pedidos.tests import ConCarpeta

from .models import HistorialReceta, Receta, TransicionNoPermitida, meses_entre


def usuario(rut, rol="cliente", **datos):
    return get_user_model().objects.create_user(username=rut, password="x", rol=rol, email=f"{rut}@correo.cl",
                                                first_name=datos.pop("nombre", "Ana"), last_name="Soto", **datos)


def receta(titular, emitida=None, estado="por_revisar"):
    nueva = Receta.objects.create(titular=titular, fecha_emision=emitida or date.today() - timedelta(days=30),
                                  archivo=SimpleUploadedFile("receta.pdf", PDF_PRUEBA))
    if estado != "por_revisar":
        Receta.objects.filter(pk=nueva.pk).update(estado=estado)
        nueva.refresh_from_db()
    return nueva


class MesesDelCalendario(ConCarpeta):
    def test_meses_completos(self):
        self.assertEqual(meses_entre(date(2026, 10, 9), date(2026, 12, 8)), 1)
        self.assertEqual(meses_entre(date(2025, 12, 10), date(2026, 12, 8)), 11)
        self.assertEqual(meses_entre(date(2025, 12, 8), date(2026, 12, 8)), 12)


class RecetasPorRevisarPaginada(ConCarpeta):
    def setUp(self):
        super().setUp()
        cliente = usuario("15.234.678-9")
        for _ in range(30):
            receta(cliente)
        for _ in range(25):
            receta(cliente, estado="revisada")
        self.client.force_login(usuario("22.222.222-2", rol="trabajador"))

    def test_de_a_25_con_el_total(self):
        pagina = self.client.get(reverse("recetas:por_revisar"))
        self.assertEqual(len(pagina.context["pendientes"]), 25)
        self.assertEqual(pagina.context["total_pendientes"], 30)
        self.assertEqual(len(pagina.context["revisadas"]), 20)
        self.assertContains(pagina, "Página 1 de 2")
        segunda = self.client.get(reverse("recetas:por_revisar") + "?pagina=2")
        self.assertEqual(len(segunda.context["pendientes"]), 5)


class EstadosSegunElDiagrama(ConCarpeta):
    def setUp(self):
        super().setUp()
        self.cliente = usuario("15.234.678-9")
        self.trabajador = usuario("22.222.222-2", rol="trabajador")

    def test_transiciones_permitidas(self):
        r = receta(self.cliente)
        self.assertFalse(r.marcar("revisada", self.trabajador))
        self.assertTrue(r.marcar("vencida", self.trabajador))       # recién vencida: hay que avisar
        with self.assertRaises(TransicionNoPermitida):
            r.marcar("vencida", self.trabajador)                     # ya estaba vencida
        self.assertFalse(r.marcar("revisada", self.trabajador))     # marcada por error: vuelve a revisada

    def test_una_receta_de_mas_de_un_anio_no_queda_revisada(self):
        r = receta(self.cliente, emitida=date.today() - timedelta(days=400), estado="vencida")
        with self.assertRaises(TransicionNoPermitida):
            r.marcar("revisada", self.trabajador)

    def test_marcar_dos_veces_vencida_avisa_una_vez(self):
        r = receta(self.cliente)
        self.client.force_login(self.trabajador)
        for _ in range(2):
            self.client.post(reverse("recetas:marcar", args=[r.pk]), {"estado": "vencida"})
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(HistorialReceta.objects.filter(receta=r).count(), 1)


class RegistroDeQuienAbreLaReceta(ConCarpeta):
    def test_el_personal_queda_anotado_y_sale_en_el_registro(self):
        cliente = usuario("15.234.678-9")
        r = receta(cliente)
        self.client.force_login(usuario("11.111.111-1", rol="gerente", nombre="Gerente"))
        respuesta = self.client.get(reverse("recetas:ver", args=[r.pk]))
        self.assertEqual(respuesta["X-Content-Type-Options"], "nosniff")
        self.assertEqual(HistorialReceta.objects.get().texto, "Abrió el archivo de la receta")
        registro = self.client.get(reverse("pedidos:registro_actividad") + "?tipo=recetas")
        self.assertContains(registro, r.numero)

    def test_el_titular_no_queda_anotado(self):
        cliente = usuario("15.234.678-9")
        r = receta(cliente)
        self.client.force_login(cliente)
        self.client.get(reverse("recetas:ver", args=[r.pk]))
        self.assertFalse(HistorialReceta.objects.exists())


class BorrarLaCuenta(ConCarpeta):
    def test_borrar_la_cuenta_borra_sus_recetas(self):
        cliente = usuario("15.234.678-9")
        receta(cliente)
        cliente.delete()
        self.assertFalse(Receta.objects.exists())


class ArchivosPrivados(ConCarpeta):
    def test_la_receta_queda_en_la_carpeta_privada(self):
        r = receta(usuario("15.234.678-9"))
        self.assertTrue(r.archivo.path.startswith(str(settings.CARPETA_PRIVADA)))
        self.assertFalse(r.archivo.path.startswith(str(settings.MEDIA_ROOT)))

    def test_un_archivo_antiguo_de_multimedia_se_mueve_solo(self):
        antigua = Path(settings.MEDIA_ROOT) / "recetas" / "antigua.pdf"
        antigua.parent.mkdir(parents=True, exist_ok=True)
        antigua.write_bytes(PDF_PRUEBA)
        r = Receta.objects.create(titular=usuario("15.234.678-9"), fecha_emision=date.today(),
                                  archivo="recetas/antigua.pdf", nombre_original="antigua.pdf", sha256="")
        self.assertEqual(r.archivo.open("rb").read(), PDF_PRUEBA)
        self.assertFalse(antigua.exists())


class PdfDeVerdad(ConCarpeta):
    def test_pdf_real_si_falso_no(self):
        self.assertTrue(pdf_valido(SimpleUploadedFile("r.pdf", PDF_PRUEBA)))
        self.assertFalse(pdf_valido(SimpleUploadedFile("r.pdf", b"%PDF-MZ\x90\x00" + b"\x00" * 200)))
        self.assertFalse(pdf_valido(SimpleUploadedFile("r.pdf", PDF_PRUEBA.replace(b"/Type /Page", b"/JavaScript (x)", 1))))


class LimpiarRecetasVencidas(ConCarpeta):
    def test_sin_confirmar_no_borra_y_con_confirmar_si(self):
        cliente = usuario("15.234.678-9")
        vieja = receta(cliente, emitida=date.today() - timedelta(days=365 * 4), estado="vencida")
        reciente = receta(cliente)
        salida = StringIO()
        call_command("limpiar_recetas_vencidas", stdout=salida)
        self.assertIn(vieja.numero, salida.getvalue())
        self.assertEqual(Receta.objects.count(), 2)
        call_command("limpiar_recetas_vencidas", "--confirmar", stdout=StringIO())
        self.assertEqual(list(Receta.objects.all()), [reciente])


class MarcarVencidaAlMismoTiempo(ConcurrenciaTestCase):
    """Prueba de estrés de la Evaluación 4: diez trabajadores pulsan Marcar vencida a la vez."""

    def test_un_solo_correo(self):
        cliente = usuario("15.234.678-9")
        r = Receta.objects.create(titular=cliente, fecha_emision=date.today() - timedelta(days=30),
                                  archivo="recetas/x.pdf", nombre_original="x.pdf", sha256="0" * 64)
        trabajador = usuario("22.222.222-2", rol="trabajador")
        partida = threading.Barrier(10)

        def marcar():
            navegador = Client()
            navegador.force_login(trabajador)
            partida.wait()
            navegador.post(reverse("recetas:marcar", args=[r.pk]), {"estado": "vencida"})
            connection.close()

        hilos = [threading.Thread(target=marcar) for _ in range(10)]
        for hilo in hilos:
            hilo.start()
        for hilo in hilos:
            hilo.join()

        r.refresh_from_db()
        self.assertEqual(r.estado, "vencida")
        self.assertEqual(len(mail.outbox), 1)
