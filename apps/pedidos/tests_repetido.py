"""Pedido enviado dos veces (doble clic o internet lento): se guarda uno solo.

El cliente con convenio pulsaba varias veces "Firmar y enviar pedido" mientras
la página cargaba y se creaban pedidos repetidos. Ahora el formulario trae un
código al azar ("envio"): el mismo código no puede crear dos pedidos.
"""

import threading

from django.contrib.auth import get_user_model
from django.db import IntegrityError, connection
from django.test import TestCase

from apps.nucleo.pruebas import ConcurrenciaTestCase

from .models import Pedido
from .views import PedidoRepetido, codigo_de_envio, guardar_pedido


def datos_pedido(cliente, envio, total=70000):
    return {
        "lineas": [{"descripcion": "Steelpro Spy · Negro · talla M", "monto": total}],
        "historial": [("recibido", "Pedido recibido desde la app", "Ana Soto")],
        "cliente": cliente, "tipo_cliente": "convenio", "total": total,
        "plazo": "1 día hábil", "metodo_firma": "dibujo", "envio": envio,
    }


def cliente_nuevo():
    return get_user_model().objects.create_user(
        username="15.234.678-9", password="x", email="c@correo.cl", first_name="Ana", last_name="Soto")


class PedidoRepetidoPruebas(TestCase):
    def setUp(self):
        self.cliente = cliente_nuevo()

    def test_el_mismo_envio_devuelve_el_primer_pedido(self):
        envio = codigo_de_envio()
        primero = guardar_pedido(**datos_pedido(self.cliente, envio))
        with self.assertRaises(PedidoRepetido) as repetido:
            guardar_pedido(**datos_pedido(self.cliente, envio))
        self.assertEqual(repetido.exception.pedido, primero)
        self.assertEqual(Pedido.objects.count(), 1)

    def test_otro_envio_del_mismo_pedido_si_se_guarda(self):
        """Pedir dos veces lo mismo a propósito (otra vez el formulario) es válido."""
        guardar_pedido(**datos_pedido(self.cliente, codigo_de_envio()))
        guardar_pedido(**datos_pedido(self.cliente, codigo_de_envio()))
        self.assertEqual(Pedido.objects.count(), 2)

    def test_la_base_no_acepta_dos_pedidos_con_el_mismo_envio(self):
        envio = codigo_de_envio()
        guardar_pedido(**datos_pedido(self.cliente, envio))
        with self.assertRaises(IntegrityError):
            Pedido.objects.create(cliente=self.cliente, tipo_cliente="convenio", total=1, plazo="1 día hábil",
                                  metodo_firma="dibujo", envio=envio)


class PedidoRepetidoSimultaneoPruebas(ConcurrenciaTestCase):
    """Diez envíos del mismo formulario al mismo tiempo, cada uno con su conexión a MariaDB."""

    def test_diez_envios_a_la_vez_guardan_uno(self):
        cliente = cliente_nuevo()
        envio = codigo_de_envio()
        partida = threading.Barrier(10)
        resultados = []

        def enviar():
            try:
                partida.wait()
                guardar_pedido(**datos_pedido(cliente, envio))
                resultados.append("creado")
            except PedidoRepetido:
                resultados.append("repetido")
            finally:
                connection.close()

        hilos = [threading.Thread(target=enviar) for _ in range(10)]
        for hilo in hilos:
            hilo.start()
        for hilo in hilos:
            hilo.join()

        self.assertEqual(Pedido.objects.count(), 1)
        self.assertEqual(sorted(resultados), ["creado"] + ["repetido"] * 9)
