"""El traslado no reemplaza cuentas ni duplica pedidos y revierte errores."""
import json
import tempfile
from io import StringIO
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.management import call_command, CommandError
from django.test import TestCase

from .models import ContadorPedido, ImportacionTemporal, Pedido


class ImportacionPruebas(TestCase):
    def setUp(self):
        self.carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(self.carpeta.cleanup)
        self.archivo = Path(self.carpeta.name) / "datos.json"
        self.usuario = get_user_model().objects.create_user(username="15.234.678-9", email="prueba@example.com", password="original")
        self.pedido = dict(numero="OA-0009", fecha="18/11/2026",
            cliente=dict(rut=self.usuario.username, correo=self.usuario.email, nombre="Nombre Ejemplo"),
            beneficiario="Familiar (hijo)", lineas=[["Cristales monofocal", "$30.000"]],
            total_clp="$30.000", plazo="3 días", estado="recibido", metodo_firma="Firma dibujada",
            historial=[dict(estado="recibido", texto="Recibido", fecha="18/11 · 14:00", responsable="Sistema")])

    def ejecutar(self, **kwargs):
        self.archivo.write_text(json.dumps(dict(pedidos=[self.pedido], lotes=[])), encoding="utf-8")
        call_command("migrar_datos_temporales", archivo=self.archivo, stdout=StringIO(), **kwargs)

    def test_simular_no_guarda_y_aplicar_es_idempotente(self):
        self.ejecutar()
        self.assertFalse(Pedido.objects.exists())
        self.ejecutar(aplicar=True)
        self.ejecutar(aplicar=True)
        pedido = Pedido.objects.get(pk=9)
        self.assertEqual(pedido.cliente, self.usuario)
        self.assertEqual(pedido.datos_anteriores, self.pedido)
        self.assertEqual(pedido.historial.count(), 1)
        self.assertEqual(pedido.lineas.get().monto, 30000)
        self.assertEqual(ContadorPedido.objects.get(pk=1).ultimo_numero, 9)
        self.assertEqual(ImportacionTemporal.objects.count(), 1)
        self.usuario.refresh_from_db()
        self.assertTrue(self.usuario.check_password("original"))
        self.assertTrue(self.usuario.is_active)

    def test_colision_revierte_todo(self):
        Pedido.objects.create(pk=9, cliente=self.usuario, tipo_cliente="particular", total=1,
                              plazo="1 día", metodo_firma="dibujo")
        with self.assertRaises(CommandError):
            self.ejecutar(aplicar=True)
        self.assertEqual(Pedido.objects.get(pk=9).total, 1)
        self.assertFalse(ImportacionTemporal.objects.exists())

    def test_total_inconsistente_revierte(self):
        self.pedido["total_clp"] = "$40.000"
        with self.assertRaises(CommandError):
            self.ejecutar(aplicar=True)
        self.assertFalse(Pedido.objects.exists())

    def test_titular_no_existente_no_puede_ingresar(self):
        self.pedido["cliente"].update(rut="11.111.111-1", correo="otro@example.com")
        with self.assertRaises(CommandError):
            self.ejecutar(aplicar=True)
        self.ejecutar(aplicar=True, crear_titulares_inactivos=True)
        titular = Pedido.objects.get(pk=9).cliente
        self.assertFalse(titular.is_active)
        self.assertFalse(titular.has_usable_password())

    def test_no_se_asigna_receta_de_otro_titular(self):
        self.pedido["receta_id"] = 999
        with self.assertRaises(CommandError):
            self.ejecutar(aplicar=True)
        self.assertFalse(Pedido.objects.exists())
