"""Pruebas de los cristales, tratamientos y laboratorios que edita la gerente."""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from . import opciones
from .models import Laboratorio, OpcionLente, PoliticaGarantia


class OpcionesPruebas(TestCase):
    def setUp(self):
        self.gerente = get_user_model().objects.create_user(username="11.111.111-1", password="x", rol="gerente",
                                                            email="g@o.cl")
        self.client.force_login(self.gerente)

    def test_vienen_las_de_antes(self):
        """La migración carga los valores que estaban fijos en opciones.py."""
        self.assertEqual([c["valor"] for c in opciones.cristales()], ["monofocal", "bifocal", "multifocal"])
        self.assertEqual(len(opciones.tratamientos()), 4)
        self.assertEqual(opciones.cristales()[0]["precio_clp"], "$29.990")
        self.assertEqual(len(opciones.laboratorios()), 3)

    def test_agregar_editar_y_desactivar_un_cristal(self):
        datos = {"tipo": "cristal", "nombre": "Ocupacional", "detalle": "Para oficina", "precio": 59990,
                 "plazo": "5 días hábiles", "dias_plazo": 5}
        self.assertRedirects(self.client.post(reverse("pedidos:opciones_nueva"), datos), reverse("pedidos:opciones_lentes"))
        nuevo = OpcionLente.objects.get(valor="ocupacional")
        self.client.post(reverse("pedidos:opciones_editar", args=[nuevo.pk]), {**datos, "precio": 61990})
        self.assertEqual(opciones.buscar(opciones.cristales(), "ocupacional")["precio"], 61990)
        self.client.post(reverse("pedidos:opciones_estado", args=["opcion", nuevo.pk]))
        self.assertIsNone(opciones.buscar(opciones.cristales(), "ocupacional"))

    def test_cristal_sin_plazo_o_nombre_repetido_no_se_guarda(self):
        datos = {"tipo": "cristal", "nombre": "Bifocal", "precio": 1000, "plazo": "1 día hábil", "dias_plazo": 1}
        self.assertContains(self.client.post(reverse("pedidos:opciones_nueva"), datos), "Ya hay una opción")
        datos["nombre"], datos["plazo"] = "Lejos", ""
        self.assertContains(self.client.post(reverse("pedidos:opciones_nueva"), datos), "plazo de entrega")
        self.assertEqual(OpcionLente.objects.filter(tipo="cristal").count(), 3)

    def test_laboratorio_desactivado_no_se_ofrece(self):
        self.client.post(reverse("pedidos:opciones_laboratorios"), {"nombre": "Lab Norte"})
        self.assertIn("Lab Norte", opciones.laboratorios())
        laboratorio = Laboratorio.objects.get(nombre="Lab Norte")
        self.client.post(reverse("pedidos:opciones_estado", args=["laboratorio", laboratorio.pk]))
        self.assertNotIn("Lab Norte", opciones.laboratorios())

    def test_agregar_editar_y_desactivar_una_garantia(self):
        self.assertEqual(PoliticaGarantia.objects.get().meses, 6)               # la que carga la migración
        datos = {"nombre": "Armazón", "cobertura": "Soldaduras y bisagras.", "meses": 12}
        self.assertRedirects(self.client.post(reverse("pedidos:garantias_nueva"), datos), reverse("pedidos:opciones_garantias"))
        nueva = PoliticaGarantia.objects.get(nombre="Armazón")
        self.client.post(reverse("pedidos:garantias_editar", args=[nueva.pk]), {**datos, "meses": 18})
        nueva.refresh_from_db()
        self.assertEqual(nueva.meses, 18)
        self.client.post(reverse("pedidos:opciones_estado", args=["garantia", nueva.pk]))
        nueva.refresh_from_db()
        self.assertFalse(nueva.activa)
        self.assertContains(self.client.post(reverse("pedidos:garantias_nueva"), {**datos, "meses": 0}), "entre 1 y 60")

    def test_solo_la_gerente(self):
        trabajador = get_user_model().objects.create_user(username="22.222.222-2", password="x", rol="trabajador",
                                                          email="t@o.cl")
        self.client.force_login(trabajador)
        self.client.post(reverse("pedidos:opciones_laboratorios"), {"nombre": "Lab Norte"})
        self.assertFalse(Laboratorio.objects.filter(nombre="Lab Norte").exists())
        self.assertEqual(self.client.get(reverse("pedidos:opciones")).status_code, 302)

    def test_la_pantalla_carga(self):
        self.assertContains(self.client.get(reverse("pedidos:opciones")), "Laboratorios")
        self.assertContains(self.client.get(reverse("pedidos:opciones_lentes")), "Multifocal")
        self.assertEqual(self.client.get(reverse("pedidos:opciones_nueva") + "?tipo=tratamiento").status_code, 200)
        self.assertContains(self.client.get(reverse("pedidos:opciones_laboratorios")), "Agregar laboratorio")
        self.assertContains(self.client.get(reverse("pedidos:opciones_garantias")), "Agregar garantía")
