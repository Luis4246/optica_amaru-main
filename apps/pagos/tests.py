"""Pruebas de las cuentas para transferencias (seña del 50 %)."""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import DatosTransferencia


class CuentasTransferenciaPruebas(TestCase):
    def setUp(self):
        self.gerente = get_user_model().objects.create_user(
            username="11.111.111-1", password="x", rol="gerente", email="g@optica.cl")
        self.client.force_login(self.gerente)

    def datos(self, **cambios):
        datos = {"titular": "Óptica Amaru SpA", "rut": "760864285", "banco": "BancoEstado",
                 "tipo_cuenta": "Cuenta vista", "numero_cuenta": "12345678", "correo": "pagos@optica.cl"}
        datos.update(cambios)
        return datos

    def cuenta(self):
        self.client.post(reverse("pagos:nueva"), self.datos())
        return DatosTransferencia.activas().get()

    def test_sin_cuentas_no_se_inventa_ninguna(self):
        """Nunca se muestra al cliente una cuenta de ejemplo."""
        self.assertEqual(self.client.get(reverse("pagos:cuentas")).status_code, 200)
        self.assertFalse(DatosTransferencia.activas().exists())

    def test_agregar_cuentas(self):
        self.assertRedirects(self.client.post(reverse("pagos:nueva"), self.datos()), reverse("pagos:cuentas"))
        self.client.post(reverse("pagos:nueva"), self.datos(banco="Banco Chile"))
        self.assertEqual(DatosTransferencia.activas().count(), 2)
        self.assertEqual(DatosTransferencia.objects.get(banco="BancoEstado").rut, "76.086.428-5")

    def test_editar_una_cuenta(self):
        cuenta = self.cuenta()
        self.client.post(reverse("pagos:editar", args=[cuenta.pk]), self.datos(banco="Banco Chile"))
        cuenta.refresh_from_db()
        self.assertEqual(cuenta.banco, "Banco Chile")

    def test_desactivar_la_oculta_al_cliente(self):
        cuenta = self.cuenta()
        self.client.post(reverse("pagos:estado", args=[cuenta.pk]))
        self.assertEqual(DatosTransferencia.activas().count(), 0)

    def test_rut_invalido_no_se_guarda(self):
        self.client.post(reverse("pagos:nueva"), self.datos(rut="76.086.428-1"))
        self.assertFalse(DatosTransferencia.objects.filter(banco="BancoEstado").exists())

    def test_solo_la_gerente_entra(self):
        trabajador = get_user_model().objects.create_user(
            username="22.222.222-2", password="x", rol="trabajador", email="t@optica.cl")
        self.client.force_login(trabajador)
        self.assertNotEqual(self.client.get(reverse("pagos:cuentas")).status_code, 200)
