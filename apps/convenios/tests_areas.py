"""Pruebas de las áreas del convenio (HU43). Las áreas van en AreaConvenio;
el pedido todavía se guarda en los datos TEMPORALES."""

import shutil
import tempfile
from datetime import date, timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.catalogo.models import Armazon, ArmazonVariante
from apps.pedidos import temporal
from apps.pedidos.tests import firma_dibujada
from apps.usuarios.models import Usuario

from . import areas as areas_convenio
from .models import Convenio

MANTENCION = {"nombre": "Mantención", "tipo_descuento": "porcentaje", "valor_descuento": 60, "cuotas_maximo": 4}
OPERACIONES = {"nombre": "Operaciones", "tipo_descuento": "monto", "valor_descuento": 20000, "cuotas_maximo": 2}


class ConDatosTemporales(TestCase):
    """Cada prueba usa su propia carpeta multimedia (y su archivo temporal)."""

    def setUp(self):
        carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, carpeta, ignore_errors=True)
        ajuste = override_settings(MEDIA_ROOT=carpeta)
        ajuste.enable()
        self.addCleanup(ajuste.disable)
        self.convenio = Convenio.objects.create(empresa="Minera Norte", codigo="MINERA-2026",
                                                vigente_hasta=date.today() + timedelta(days=365))


class FormularioAreasPruebas(ConDatosTemporales):
    """La gerente agrega, edita y quita áreas al editar el convenio."""

    def setUp(self):
        super().setUp()
        gerente = Usuario.objects.create_user(username="11.111.111-1", email="g@ejemplo.cl", rol="gerente")
        self.client.force_login(gerente)
        self.url = reverse("convenios:editar", args=[self.convenio.pk])

    def guardar(self, *filas):
        datos = {"empresa": "Minera Norte", "codigo": "MINERA-2026",
                 "vigente_hasta": self.convenio.vigente_hasta.isoformat(),
                 "tipo_descuento": "porcentaje", "valor_descuento": "50", "cuotas_maximo": "6",
                 "area_nombre": [], "area_tipo": [], "area_valor": [], "area_cuotas": []}
        for nombre, tipo, valor, cuotas in filas:
            datos["area_nombre"].append(nombre)
            datos["area_tipo"].append(tipo)
            datos["area_valor"].append(valor)
            datos["area_cuotas"].append(cuotas)
        return self.client.post(self.url, datos)

    def test_el_formulario_muestra_la_seccion_de_areas(self):
        respuesta = self.client.get(self.url)
        self.assertContains(respuesta, "Áreas del sindicato")
        self.assertContains(respuesta, "Agregar área")
        self.assertContains(respuesta, "js/areas_convenio.js")

    def test_guarda_las_areas(self):
        respuesta = self.guardar(("Mantención", "porcentaje", "60", "4"), ("Operaciones", "monto", "20.000", "2"))
        self.assertRedirects(respuesta, reverse("convenios:listado"))
        self.assertEqual(areas_convenio.areas_de(self.convenio), [MANTENCION, OPERACIONES])

    def test_editar_muestra_las_areas_guardadas(self):
        areas_convenio.guardar_areas(self.convenio, [MANTENCION])
        self.assertContains(self.client.get(self.url), 'value="Mantención"')

    def test_quitar_todas_las_areas(self):
        areas_convenio.guardar_areas(self.convenio, [MANTENCION])
        self.guardar()
        self.assertEqual(areas_convenio.areas_de(self.convenio), [])

    def test_ignora_filas_vacias(self):
        self.guardar(("", "porcentaje", "", ""), ("Mantención", "porcentaje", "60", "4"))
        self.assertEqual(areas_convenio.areas_de(self.convenio), [MANTENCION])

    def test_errores_no_guardan_nada(self):
        casos = [
            (("", "porcentaje", "60", "4"), "escribe el nombre"),
            (("Mantención", "porcentaje", "120", "4"), "no puede ser mayor que 100"),
            (("Mantención", "porcentaje", "sesenta", "4"), "con números"),
            (("Mantención", "porcentaje", "60", "13"), "de 1 a 12"),
        ]
        for fila, error in casos:
            with self.subTest(error=error):
                respuesta = self.guardar(fila)
                self.assertEqual(respuesta.status_code, 200)
                self.assertContains(respuesta, error)
                self.assertEqual(areas_convenio.areas_de(self.convenio), [])

    def test_nombre_repetido(self):
        respuesta = self.guardar(("Mantención", "porcentaje", "60", "4"), ("mantención", "monto", "1000", "2"))
        self.assertContains(respuesta, "ya hay otra área con ese nombre")

    def test_sin_areas_no_crea_el_archivo_temporal(self):
        self.guardar()
        self.assertFalse(temporal.ruta_archivo().exists())


class CoberturaAreaPruebas(TestCase):
    """El descuento de un área se calcula igual que el del convenio."""

    def test_porcentaje_y_monto(self):
        self.assertEqual(areas_convenio.cobertura(MANTENCION, 50000), 30000)
        self.assertEqual(areas_convenio.cobertura(OPERACIONES, 50000), 20000)
        self.assertEqual(areas_convenio.cobertura(OPERACIONES, 15000), 15000)   # nunca más que el total

    def test_textos(self):
        self.assertEqual(areas_convenio.descuento_texto(MANTENCION), "60 %")
        self.assertEqual(areas_convenio.descuento_texto(OPERACIONES), "$20.000")


class ResumenConAreasPruebas(ConDatosTemporales):
    """El trabajador del convenio elige su área y el resumen usa su descuento."""

    def setUp(self):
        super().setUp()
        areas_convenio.guardar_areas(self.convenio, [MANTENCION, OPERACIONES])
        self.cliente = Usuario.objects.create_user(
            username="15.234.678-9", password="Cliente2026!", rol="cliente", tipo_cliente="convenio",
            convenio=self.convenio, first_name="Carlos", last_name="Rojas", email="carlos@correo.cl")
        self.cliente.datos_personales_leidos_en = "2026-11-01T10:00:00Z"
        self.cliente.save()
        armazon = Armazon.objects.create(modelo="Steelpro Spy", tipo_uso="seguridad", precio=25000)
        ArmazonVariante.objects.create(armazon=armazon, color="Negro", talla="M", stock=3)

        # Pasos 1 y 2 (25.000 + 29.990 = 54.990)
        self.client.force_login(self.cliente)
        self.client.get(reverse("pedidos:solicitar") + f"?armazon={armazon.pk}")
        receta = SimpleUploadedFile("receta.pdf", b"%PDF-1.4 prueba", content_type="application/pdf")
        self.client.post(reverse("pedidos:solicitar"), {
            "beneficiario": "titular", "receta": "subir", "archivo_receta": receta,
            "fecha_emision": date.today().isoformat()})
        self.client.post(reverse("pedidos:solicitar_lente"), {"color": "Negro", "talla": "M", "cristal": "monofocal"})
        self.resumen = reverse("pedidos:solicitar_resumen")

    def elegir(self, area):
        return self.client.post(self.resumen, {"area": area, "accion": "area"})

    def test_sin_elegir_pide_el_area_y_no_deja_firmar(self):
        respuesta = self.client.get(self.resumen)
        self.assertTrue(respuesta.context["pedido"]["falta_area"])
        self.assertContains(respuesta, "Elige tu área")
        self.assertContains(respuesta, "Mantención · 60 %")
        self.assertRedirects(self.client.get(reverse("pedidos:firmar")), self.resumen)

    def test_elegir_area_usa_su_descuento_y_cuotas(self):
        self.assertRedirects(self.elegir("Mantención"), self.resumen)
        pedido = self.client.get(self.resumen).context["pedido"]
        self.assertEqual((pedido["cubre"], pedido["paga"]), (32994, 21996))   # 60 % de 54.990
        self.assertEqual(pedido["cuotas_opciones"], [1, 2, 3, 4])
        self.assertEqual(pedido["descuento_texto"], "Mantención · 60 %")

    def test_area_con_monto_fijo(self):
        self.elegir("Operaciones")
        pedido = self.client.get(self.resumen).context["pedido"]
        self.assertEqual((pedido["cubre"], pedido["cuotas_maximo"]), (20000, 2))

    def test_area_inexistente_no_se_guarda(self):
        self.elegir("Inventada")
        self.assertTrue(self.client.get(self.resumen).context["pedido"]["falta_area"])

    def test_cambiar_el_area_al_aceptar_vuelve_al_resumen(self):
        self.elegir("Mantención")
        respuesta = self.client.post(self.resumen, {"area": "Operaciones", "cuotas": "2", "mes_inicio": "Enero 2027"})
        self.assertRedirects(respuesta, self.resumen)
        self.assertEqual(self.client.get(self.resumen).context["pedido"]["area"], "Operaciones")

    def test_el_pedido_guarda_el_area(self):
        self.elegir("Mantención")
        self.assertRedirects(self.client.post(self.resumen, {"area": "Mantención", "cuotas": "2", "mes_inicio": "Enero 2027"}),
                             reverse("pedidos:firmar"))
        self.client.post(reverse("pedidos:firmar"), {"metodo": "dibujo", "firma": firma_dibujada(), "acepto": "on"})
        pedido = temporal.pedidos_del_cliente(self.cliente.username)[0]
        self.assertEqual(pedido["area"], "Mantención")
        self.assertEqual(pedido["descuento_texto"], "Mantención · 60 %")

    def test_convenio_sin_areas_no_cambia(self):
        areas_convenio.guardar_areas(self.convenio, [])
        pedido = self.client.get(self.resumen).context["pedido"]
        self.assertFalse(pedido["falta_area"])
        self.assertEqual(pedido["descuento_texto"], "50 %")
