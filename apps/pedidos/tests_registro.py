"""Registro de actividad del personal (gerencia)."""

from django.urls import reverse

from .models import Pedido
from .tests import ConDatosDelScript, cuenta


class RegistroActividadPruebas(ConDatosDelScript):
    """La gerente ve quién hizo qué; nadie más entra."""

    def setUp(self):
        super().setUp()
        self.client.force_login(cuenta("11.111.111-1"))
        self.url = reverse("pedidos:registro_actividad")

    def test_muestra_lo_que_hizo_el_personal_y_no_los_clientes(self):
        respuesta = self.client.get(self.url)
        personas = {fila["persona"] for fila in respuesta.context["filas"]}
        self.assertIn("Trabajador Prueba", personas)
        self.assertNotIn("Cliente Particular", personas)          # lo que hace el cliente no es del personal

    def test_filtrar_por_pedido_y_tipo(self):
        filas = self.client.get(self.url, {"numero": "OA-0001"}).context["filas"]
        self.assertTrue(filas)
        self.assertTrue(all(fila["numero"] == "OA-0001" for fila in filas))
        pagos = self.client.get(self.url, {"numero": "1", "tipo": "pagos"}).context["filas"]
        self.assertEqual({fila["tipo"] for fila in pagos}, {"pagos"})

    def test_una_accion_nueva_aparece_con_quien_la_hizo(self):
        Pedido.objects.get(pk=13).cambiar_estado("en_laboratorio", "Enviado al laboratorio", "Trabajador Prueba")
        filas = self.client.get(self.url, {"persona": "Trabajador Prueba"}).context["filas"]
        self.assertEqual((filas[0]["numero"], filas[0]["texto"]), ("OA-0013", "Enviado al laboratorio"))

    def test_informe_en_pdf_con_los_mismos_filtros(self):
        informe = self.client.get(reverse("pedidos:informe_registro"), {"tipo": "retiros"})
        self.assertContains(informe, "Registro de actividad del personal")
        self.assertTrue(all(fila["tipo"] == "retiros" for fila in informe.context["filas"]))

    def test_por_dia_cerrados_y_de_a_diez(self):
        respuesta = self.client.get(self.url)
        dias = respuesta.context["dias"]
        self.assertLessEqual(len(dias), 10)
        self.assertEqual(sum(d["total"] for d in dias[:1]), len(dias[0]["filas"]))
        self.assertContains(respuesta, '<details class="actividad__dia" open>', count=1)    # solo el más nuevo abierto
        if respuesta.context["siguiente"]:
            otra = self.client.get(self.url, {"pagina": 2})
            self.assertNotEqual(otra.context["dias"][0]["valor"], dias[0]["valor"])

    def test_solo_la_gerente(self):
        self.client.force_login(cuenta("22.222.222-2"))
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.client.force_login(cuenta("33.333.333-3"))
        self.assertNotEqual(self.client.get(self.url).status_code, 200)

    def test_cada_trabajador_con_lo_suyo(self):
        # En el script, Camila Rojas (88.888.888-8) atendió el pedido OA-0009
        respuesta = self.client.get(self.url, {"persona": "Camila Rojas"})
        self.assertIn("Camila Rojas", respuesta.context["personal"])
        self.assertEqual({fila["numero"] for fila in respuesta.context["filas"]}, {"OA-0009"})
        otros = self.client.get(self.url, {"persona": "Trabajador Prueba", "numero": "OA-0009"}).context["filas"]
        self.assertEqual(otros, [])
