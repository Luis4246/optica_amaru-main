"""Pruebas del modelo Pedido: montos, número, historial y reglas de la base de datos."""

from django.contrib.auth import get_user_model
from django.db import IntegrityError
from django.test import TestCase

from .models import Pedido


class PedidoModeloTests(TestCase):
    def setUp(self):
        self.cliente = get_user_model().objects.create_user(
            username="15.234.678-9", password="x", email="c@correo.cl", first_name="Ana", last_name="Soto")

    def nuevo(self, **datos):
        datos = {"cliente": self.cliente, "tipo_cliente": "particular", "total": 70000, "plazo": "1 día hábil", "metodo_firma": "dibujo", **datos}
        return Pedido.objects.create(**datos)

    def test_numero_y_montos(self):
        pedido = self.nuevo(cubre=35000, cuotas=4)
        self.assertEqual(pedido.numero, f"OA-{pedido.pk:04d}")
        self.assertEqual(pedido.paga, 35000)
        self.assertEqual(pedido.valor_cuota, 8750)
        self.assertEqual(self.nuevo(cubre=0, cuotas=3, total=10000).valor_cuota, 3334)   # hacia arriba
        self.assertEqual(self.nuevo().valor_cuota, 0)

    def test_cambiar_estado_queda_en_el_historial(self):
        pedido = self.nuevo()
        pedido.cambiar_estado("en_laboratorio", "Enviado al taller", "Marisol Quispe")
        pedido.refresh_from_db()
        self.assertEqual(pedido.estado, "en_laboratorio")
        linea = pedido.historial.get()
        self.assertEqual((linea.estado, linea.responsable), ("en_laboratorio", "Marisol Quispe"))

    def test_sin_cliente_ni_invitado_no_se_guarda(self):
        with self.assertRaises(IntegrityError):
            self.nuevo(cliente=None)

    def test_la_empresa_no_cubre_mas_que_el_total(self):
        with self.assertRaises(IntegrityError):
            self.nuevo(cubre=80000)
