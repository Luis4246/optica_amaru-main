"""Pruebas unitarias del módulo de recetas (Evaluación 4).

Unidades: el vencimiento de la receta, la validación de las dioptrías, el
texto de la graduación, los formularios y la antigüedad en meses que ve el
personal en Recetas por revisar.
"""

from datetime import date, timedelta
from decimal import Decimal
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase
from django.utils import timezone

from apps.nucleo.archivos_prueba import PDF_PRUEBA
from apps.recetas.forms import GraduacionForm, RecetaForm
from apps.recetas.models import Receta, un_anio_despues, validar_cuarto

HOY = date(2026, 12, 8)


def receta(emitida, **graduacion):
    """Una receta en memoria (sin base de datos) de un cliente cualquiera."""
    cliente = get_user_model()(username="15.234.678-9", first_name="Carlos", last_name="Rojas")
    return Receta(pk=1, titular=cliente, fecha_emision=emitida, subida_en=timezone.now(), **graduacion)


def pdf(tamano=None):
    contenido = PDF_PRUEBA if tamano is None else PDF_PRUEBA + b"0" * (tamano - len(PDF_PRUEBA))
    return SimpleUploadedFile("receta.pdf", contenido, content_type="application/pdf")


@mock.patch("django.utils.timezone.localdate", return_value=HOY)
class VencimientoDeLaReceta(SimpleTestCase):
    """HU06: una receta vale un año desde su emisión."""

    def test_vence_un_anio_despues(self, _):
        self.assertEqual(receta(date(2026, 3, 15)).vence(), date(2027, 3, 15))

    def test_emitida_un_29_de_febrero(self, _):
        self.assertEqual(un_anio_despues(date(2028, 2, 29)), date(2029, 2, 28))

    def test_el_dia_que_vence_todavia_sirve(self, _):
        self.assertFalse(receta(date(2025, 12, 8)).esta_vencida())

    def test_al_dia_siguiente_esta_vencida(self, _):
        self.assertTrue(receta(date(2025, 12, 7)).esta_vencida())

    def test_meses_de_antiguedad_en_todo_el_anio(self, _):
        """El personal ve "Hace N meses": deben ser meses completos del calendario."""
        errores = []
        for dias in range(366):
            emitida = HOY - timedelta(days=dias)
            esperado = (HOY.year - emitida.year) * 12 + HOY.month - emitida.month - (HOY.day < emitida.day)
            mostrado = receta(emitida).como_dict()["meses"]
            if mostrado != esperado:
                errores.append(f"{emitida:%d/%m/%Y}: dice {mostrado}, son {esperado}")
        # Se espera 0: ninguna fecha de emisión con la antigüedad equivocada
        self.assertEqual(len(errores), 0, "fechas con meses equivocados (hoy 08/12/2026):\n"
                         + "\n".join(errores[:3] + ["..."] + errores[-3:]))


class DioptriasYGraduacion(SimpleTestCase):
    def test_dioptrias_de_cuarto_en_cuarto(self):
        for valor in ("-1.75", "0", "2.50"):
            validar_cuarto(Decimal(valor))                     # no lanza error
        with self.assertRaises(ValidationError):
            validar_cuarto(Decimal("-1.30"))

    def test_texto_de_la_graduacion(self):
        datos = receta(HOY, od_esfera=Decimal("1.25"), od_cilindro=Decimal("-0.50"), od_eje=90,
                       distancia_pupilar=Decimal("62.0")).graduacion()
        self.assertEqual(datos["od"], {"esfera": "+1.25", "cilindro": "-0.50", "eje": "90°", "adicion": ""})
        self.assertEqual(datos["dp"], "62")

    def test_sin_graduacion_devuelve_none(self):
        self.assertIsNone(receta(HOY).graduacion())


class Formularios(SimpleTestCase):
    def graduacion(self, **datos):
        return GraduacionForm(data=datos, instance=receta(HOY))

    def test_cilindro_sin_eje_se_rechaza(self):
        formulario = self.graduacion(od_cilindro="-0.75")
        self.assertFalse(formulario.is_valid())
        self.assertIn("od_eje", formulario.errors)

    def test_fuera_de_rango_se_rechaza(self):
        formulario = self.graduacion(od_esfera="20.25", oi_eje="181", distancia_pupilar="90")
        self.assertFalse(formulario.is_valid())
        self.assertEqual(set(formulario.errors), {"od_esfera", "oi_eje", "distancia_pupilar"})

    @mock.patch("django.utils.timezone.localdate", return_value=HOY)
    def test_receta_valida(self, _):
        self.assertTrue(RecetaForm({"fecha_emision": "2026-11-30"}, {"archivo_receta": pdf()}).is_valid())

    @mock.patch("django.utils.timezone.localdate", return_value=HOY)
    def test_fecha_futura_se_rechaza(self, _):
        formulario = RecetaForm({"fecha_emision": "2026-12-09"}, {"archivo_receta": pdf()})
        self.assertIn("fecha_emision", formulario.errors)

    @mock.patch("django.utils.timezone.localdate", return_value=HOY)
    def test_archivo_de_mas_de_5_mb(self, _):
        formulario = RecetaForm({"fecha_emision": "2026-11-30"}, {"archivo_receta": pdf(5 * 1024 * 1024 + 1)})
        self.assertIn("5 MB", formulario.errors["archivo_receta"][0])
