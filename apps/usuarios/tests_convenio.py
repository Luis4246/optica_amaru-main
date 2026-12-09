"""Convenio vencido, renovado, dejado o ingresado desde "Mi cuenta"."""

from datetime import timedelta

from django.conf import settings
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.convenios.models import Convenio
from apps.pedidos.tests import ClienteConConvenio

from .models import Usuario


def ayer():
    return timezone.localdate() - timedelta(days=1)


class PedidoConConvenioVencido(ClienteConConvenio):
    """El resumen del pedido cobra como particular mientras el convenio está vencido."""

    def resumen(self):
        self.client.force_login(self.cliente)
        self.client.get(reverse("pedidos:solicitar") + f"?armazon={self.armazon.pk}")
        self.paso1()
        self.client.post(reverse("pedidos:solicitar_lente"), {"color": "Negro", "talla": "M", "cristal": "monofocal"})
        return self.client.get(reverse("pedidos:solicitar_resumen"))

    def test_vencido_no_da_descuento_y_al_renovarse_vuelve(self):
        Convenio.objects.filter(pk=self.convenio.pk).update(vigente_hasta=ayer())
        self.assertNotContains(self.resumen(), "Cubre Minera Norte")

        # La gerente amplía la vigencia: el mismo cliente recupera el descuento sin hacer nada
        Convenio.objects.filter(pk=self.convenio.pk).update(vigente_hasta=timezone.localdate())
        self.assertContains(self.resumen(), "Cubre Minera Norte")


class MiCuentaConvenio(TestCase):
    def setUp(self):
        self.convenio = Convenio.objects.create(empresa="Minera Norte", codigo="MINERA-2026", vigente_hasta=ayer())
        self.otro = Convenio.objects.create(empresa="Puerto Sur", codigo="PUERTO-2027",
                                            vigente_hasta=timezone.localdate() + timedelta(days=365))
        self.cliente = Usuario.objects.create_user(
            username="15.234.678-9", password="Cliente2026!", rol="cliente", tipo_cliente="convenio",
            convenio=self.convenio, first_name="Carlos", last_name="Rojas", email="carlos@correo.cl",
            correo_verificado_en=timezone.now())
        self.cliente.datos_personales_leidos_en = timezone.now()
        self.cliente.datos_personales_version = settings.VERSION_AVISO_DATOS
        self.cliente.save()
        self.client.force_login(self.cliente)

    def recargar(self):
        self.cliente.refresh_from_db()
        return self.cliente

    def test_aviso_en_el_inicio_solo_si_vencio(self):
        self.assertContains(self.client.get(reverse("usuarios:inicio_cliente")), "Tu convenio con Minera Norte venció")
        Convenio.objects.filter(pk=self.convenio.pk).update(vigente_hasta=timezone.localdate())
        self.assertNotContains(self.client.get(reverse("usuarios:inicio_cliente")), "venció")

    def test_dejar_el_convenio_y_volver_con_otro_codigo(self):
        r = self.client.post(reverse("usuarios:mi_cuenta"), {"accion": "dejar_convenio"})
        self.assertRedirects(r, reverse("usuarios:mi_cuenta"))
        self.assertEqual((self.recargar().tipo_cliente, self.cliente.convenio), ("particular", None))

        # Código vencido o inexistente: no cambia nada
        for codigo in ("minera-2026", "NO-EXISTE", ""):
            r = self.client.post(reverse("usuarios:mi_cuenta"), {"accion": "codigo_convenio", "codigo": codigo})
            self.assertEqual(r.status_code, 200)
            self.assertEqual(self.recargar().tipo_cliente, "particular")

        r = self.client.post(reverse("usuarios:mi_cuenta"), {"accion": "codigo_convenio", "codigo": " puerto-2027 "})
        self.assertRedirects(r, reverse("usuarios:mi_cuenta"))
        self.assertEqual((self.recargar().tipo_cliente, self.cliente.convenio), ("convenio", self.otro))

    def test_empresa_sin_convenio_no_se_liga(self):
        Usuario.objects.filter(pk=self.cliente.pk).update(tipo_cliente="empresa", convenio=None, telefono="912345678")
        self.client.post(reverse("usuarios:mi_cuenta"), {"accion": "codigo_convenio", "codigo": "PUERTO-2027"})
        self.assertEqual((self.recargar().tipo_cliente, self.cliente.convenio), ("empresa", None))

    def test_los_datos_de_contacto_siguen_funcionando(self):
        r = self.client.post(reverse("usuarios:mi_cuenta"), {"telefono": "912345678", "domicilio": "Calle 1"})
        self.assertRedirects(r, reverse("usuarios:mi_cuenta"))
        self.assertEqual(self.recargar().telefono, "912345678")
        self.assertEqual(self.cliente.convenio, self.convenio)
