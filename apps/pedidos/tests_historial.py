"""Pruebas del historial de pedidos y del informe anual (HU29), que leen el modelo Pedido."""

import shutil
import tempfile
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.convenios.models import Convenio
from apps.recetas.models import ClienteInvitado

from .models import Pedido


class HistorialPruebas(TestCase):

    def setUp(self):
        carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, carpeta, ignore_errors=True)
        ajuste = override_settings(MEDIA_ROOT=carpeta)
        ajuste.enable()
        self.addCleanup(ajuste.disable)
        Usuario = get_user_model()
        self.gerente = Usuario.objects.create_user(username="11.111.111-1", password="x", rol="gerente", email="g@o.cl")
        self.trabajador = Usuario.objects.create_user(username="22.222.222-2", password="x", rol="trabajador", email="t@o.cl")
        cliente = Usuario.objects.create_user(username="15.234.678-9", password="x", email="c@o.cl",
                                              first_name="Carlos", last_name="Rojas")
        convenio = Convenio.objects.create(empresa="Minera Norte", codigo="MINERA", vigente_hasta="2030-12-31")
        invitado = ClienteInvitado.objects.create(
            nombres="Rosa", apellidos="Mamani", rut="16.234.561-3", correo="r@o.cl", telefono="+56911112222",
            correo_verificado_en=timezone.now(), datos_personales_version="v1", datos_personales_leidos_en=timezone.now())
        base = {"plazo": "1 día hábil", "metodo_firma": "dibujo"}
        self.particular = Pedido.objects.create(cliente=cliente, tipo_cliente="particular", total=50000, estado="listo", **base)
        self.convenio = Pedido.objects.create(cliente=cliente, tipo_cliente="convenio", convenio=convenio,
                                              total=70000, cubre=35000, estado="por_autorizar", **base)
        self.invitado = Pedido.objects.create(invitado=invitado, tipo_cliente="invitado", total=30000, **base)
        # Uno de hace dos años: fuera del informe anual
        self.antiguo = Pedido.objects.create(cliente=cliente, tipo_cliente="particular", total=10000, **base)
        Pedido.objects.filter(pk=self.antiguo.pk).update(aceptado_en=timezone.now() - timedelta(days=730))
        self.client.force_login(self.gerente)

    def numeros(self, respuesta):
        return {p["numero"] for p in respuesta.context["pedidos"]}

    def test_solo_la_gerente(self):
        self.client.force_login(self.trabajador)
        self.assertEqual(self.client.get(reverse("pedidos:historial")).status_code, 403)
        self.client.force_login(self.gerente)
        self.assertEqual(self.client.get(reverse("pedidos:historial")).status_code, 200)

    def test_muestra_todos_los_pedidos_con_sus_totales(self):
        respuesta = self.client.get(reverse("pedidos:historial"))
        self.assertEqual(respuesta.context["totales"]["cantidad"], 4)
        self.assertEqual(respuesta.context["totales"]["monto_clp"], "$160.000")
        self.assertContains(respuesta, "Carlos Rojas")
        self.assertContains(respuesta, "Rosa Mamani")

    def test_filtra_por_estado_y_tipo(self):
        respuesta = self.client.get(reverse("pedidos:historial"), {"estado": "listo"})
        self.assertEqual(self.numeros(respuesta), {self.particular.numero})
        respuesta = self.client.get(reverse("pedidos:historial"), {"tipo": "convenio"})
        self.assertEqual(self.numeros(respuesta), {self.convenio.numero})

    def test_filtra_por_fechas(self):
        hoy = timezone.localdate().isoformat()
        respuesta = self.client.get(reverse("pedidos:historial"), {"desde": hoy, "hasta": hoy})
        self.assertNotIn(self.antiguo.numero, self.numeros(respuesta))
        respuesta = self.client.get(reverse("pedidos:historial"), {"desde": "2099-01-01"})
        self.assertEqual(respuesta.context["pedidos"], [])
        self.assertContains(respuesta, "No hay pedidos con esos filtros")

    def test_busca_por_numero_rut_nombre_y_empresa(self):
        for texto, esperado in [(self.convenio.numero, {self.convenio.numero}),
                                ("16234561", {self.invitado.numero}),          # RUT sin puntos
                                ("rosa mamani", {self.invitado.numero}),
                                ("minera", {self.convenio.numero})]:
            respuesta = self.client.get(reverse("pedidos:historial"), {"q": texto})
            self.assertEqual(self.numeros(respuesta), esperado, texto)

    def test_informe_anual(self):
        respuesta = self.client.get(reverse("pedidos:informe_anual"))
        self.assertContains(respuesta, "Informe anual de pedidos")
        self.assertEqual(len(respuesta.context["meses"]), 12)
        self.assertEqual(respuesta.context["totales"]["cantidad"], 3)        # sin el de hace dos años
        self.assertContains(respuesta, self.particular.numero)
