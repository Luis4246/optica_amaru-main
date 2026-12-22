"""Correcciones del módulo de pedidos tras la Evaluación 4 (informe de testing).

Informe anual con 12 meses exactos, lista del personal filtrada y paginada en
la base, estados según el diagrama, acciones simultáneas sin errores 500 y
el paso 2 que solo marca un color y una talla que existen.
"""

import threading
from datetime import date

from django.contrib.auth import get_user_model
from django.db import connection
from django.test import Client, TestCase
from django.urls import reverse

from apps.catalogo.models import Armazon, ArmazonVariante
from apps.convenios.models import Convenio
from apps.nucleo.pruebas import ConcurrenciaTestCase

from . import opciones
from .models import HistorialPedido, OrdenTrabajo, Pedido, TransicionNoPermitida
from .views import datos_armazon
from .views_historial import primer_mes_del_informe


def cliente_nuevo(rut="15.234.678-9", **datos):
    return get_user_model().objects.create_user(username=rut, password="x", email=f"{rut}@correo.cl", rol="cliente",
                                                first_name="Ana", last_name="Soto", **datos)


def pedido_nuevo(cliente, **datos):
    datos = {"cliente": cliente, "tipo_cliente": "particular", "total": 70000, "plazo": "1 día hábil",
             "metodo_firma": "dibujo", **datos}
    return Pedido.objects.create(**datos)


class InformeAnualDeDoceMeses(TestCase):
    def test_doce_meses_en_cada_mes_del_anio(self):
        for mes in range(1, 13):
            inicio = primer_mes_del_informe(date(2026, mes, 15))
            meses = (2026 - inicio.year) * 12 + mes - inicio.month + 1
            self.assertEqual(meses, 12, f"mes {mes}: empieza en {inicio}")


class ListaDelPersonalPaginada(TestCase):
    def setUp(self):
        cliente = cliente_nuevo()
        for _ in range(30):
            pedido_nuevo(cliente)
        self.buscado = pedido_nuevo(cliente_nuevo("12.345.678-5"), estado="listo")
        trabajador = get_user_model().objects.create_user(username="22.222.222-2", password="x", rol="trabajador")
        self.client.force_login(trabajador)

    def test_de_a_25_con_los_conteos(self):
        pagina = self.client.get(reverse("pedidos:personal_lista") + "?estado=todos")
        self.assertEqual(len(pagina.context["pedidos"]), 25)
        self.assertEqual(dict((v, n) for v, _, n in pagina.context["filtros"])["todos"], 31)
        self.assertContains(pagina, "Página 1 de 2")

    def test_busca_por_rut_sin_puntos_y_por_numero(self):
        por_rut = self.client.get(reverse("pedidos:personal_lista") + "?estado=todos&q=12345678")
        self.assertEqual([p["numero"] for p in por_rut.context["pedidos"]], [self.buscado.numero])
        por_numero = self.client.get(reverse("pedidos:personal_lista") + f"?estado=todos&q={self.buscado.numero}")
        self.assertEqual([p["numero"] for p in por_numero.context["pedidos"]], [self.buscado.numero])

    def test_filtro_listos(self):
        listos = self.client.get(reverse("pedidos:personal_lista") + "?estado=listo")
        self.assertEqual([p["numero"] for p in listos.context["pedidos"]], [self.buscado.numero])


class EstadosSegunElDiagrama(TestCase):
    def test_un_cambio_que_el_diagrama_no_permite(self):
        pedido = pedido_nuevo(cliente_nuevo())
        with self.assertRaises(TransicionNoPermitida):
            pedido.cambiar_estado("retirado", "Retirado", "Marisol")      # recibido no pasa a retirado
        pedido.cambiar_estado("en_laboratorio", "Enviado", "Marisol")
        pedido.cambiar_estado("listo", "Listo", "Marisol")
        self.assertEqual(Pedido.objects.get().estado, "listo")


class ColorYTallaQueExisten(TestCase):
    def setUp(self):
        self.armazon = Armazon.objects.create(modelo="Steelpro Spy", tipo_uso="seguridad", precio=25000)
        ArmazonVariante.objects.create(armazon=self.armazon, color="Gris", talla="M", stock=2)
        ArmazonVariante.objects.create(armazon=self.armazon, color="Negro", talla="L", stock=2)

    def test_marca_una_combinacion_que_existe(self):
        datos = datos_armazon(self.armazon)
        self.assertEqual(datos["combinaciones"], {"Gris": ["M"], "Negro": ["L"]})
        self.assertEqual((datos["color_marcado"], datos["talla_marcada"]), ("Gris", "M"))
        # Antes marcaba Gris y L (el primer color y la primera talla), que no existe
        elegida = datos_armazon(self.armazon, {"color": "Gris", "talla": "L"})
        self.assertEqual((elegida["color_marcado"], elegida["talla_marcada"]), ("Gris", "M"))

    def test_la_pagina_trae_las_combinaciones(self):
        cliente = cliente_nuevo(tipo_cliente="particular")
        cliente.datos_personales_leidos_en = "2026-11-01T10:00:00Z"
        cliente.save()
        self.client.force_login(cliente)
        self.client.get(reverse("pedidos:solicitar") + f"?armazon={self.armazon.pk}")
        self.client.post(reverse("pedidos:solicitar"), {"beneficiario": "titular", "receta": "sin_receta"})
        pagina = self.client.get(reverse("pedidos:solicitar_lente"))
        self.assertContains(pagina, 'id="combinaciones-armazon"')


class EnviarALaboratorioAlMismoTiempo(ConcurrenciaTestCase):
    """Prueba de estrés de la Evaluación 4: 20 clics a la vez daban 12 errores 500."""

    def test_sin_errores_y_una_sola_orden(self):
        convenio = Convenio.objects.create(empresa="Minera Norte", codigo="MINERA", vigente_hasta="2030-12-31")
        pedido = pedido_nuevo(cliente_nuevo(), tipo_cliente="convenio", convenio=convenio)
        trabajador = get_user_model().objects.create_user(username="22.222.222-2", password="x", rol="trabajador")
        laboratorio = opciones.laboratorios()[0]
        partida = threading.Barrier(10)
        codigos = []

        def enviar():
            navegador = Client()
            navegador.force_login(trabajador)
            partida.wait()
            respuesta = navegador.post(reverse("pedidos:personal_accion", args=[pedido.numero]),
                                       {"accion": "enviar_laboratorio", "laboratorio": laboratorio})
            codigos.append(respuesta.status_code)
            connection.close()

        hilos = [threading.Thread(target=enviar) for _ in range(10)]
        for hilo in hilos:
            hilo.start()
        for hilo in hilos:
            hilo.join()

        self.assertEqual(codigos, [302] * 10)                       # ningún error 500
        self.assertEqual(OrdenTrabajo.objects.count(), 1)
        self.assertEqual(HistorialPedido.objects.filter(estado="en_laboratorio").count(), 1)
        self.assertEqual(Pedido.objects.get().estado, "en_laboratorio")


class EmpresaSoloCombinacionesQueExisten(TestCase):
    """Pedido de empresa: antes las listas traían todos los colores y todas las
    tallas por separado y se aceptaba Gris en talla L aunque no existiera."""

    def setUp(self):
        self.armazon = Armazon.objects.create(modelo="Steelpro Spy", tipo_uso="seguridad", precio=25000)
        ArmazonVariante.objects.create(armazon=self.armazon, color="Gris", talla="M", stock=2)
        ArmazonVariante.objects.create(armazon=self.armazon, color="Negro", talla="L", stock=2)
        ArmazonVariante.objects.create(armazon=self.armazon, color="Negro", talla="M", stock=0)

    def fila(self, color, talla):
        return {"indice": 0, "nombre": "Pedro Rojas", "rut": "12.345.678-5", "armazon": str(self.armazon.pk),
                "color": color, "talla": talla, "graduacion": False, "errores": []}

    def test_combinaciones_solo_con_stock(self):
        from .views_empresa import armazones_disponibles
        datos = next(a for a in armazones_disponibles() if a["pk"] == self.armazon.pk)
        self.assertEqual(datos["combinaciones"], {"Gris": ["M"], "Negro": ["L"]})

    def test_rechaza_color_en_talla_que_no_existe(self):
        from .views_empresa import armazones_disponibles, validar_filas
        fila = self.fila("Gris", "L")
        self.assertFalse(validar_filas(None, [fila], armazones_disponibles()))
        self.assertIn("El color Gris no está en talla L. Hay en talla M.", fila["errores"])
        # Negro M existe pero sin stock: tampoco se acepta
        fila = self.fila("Negro", "M")
        self.assertFalse(validar_filas(None, [fila], armazones_disponibles()))

    def test_acepta_una_combinacion_con_stock(self):
        from .views_empresa import armazones_disponibles, validar_filas
        fila = self.fila("Gris", "M")
        self.assertTrue(validar_filas(None, [fila], armazones_disponibles()))
