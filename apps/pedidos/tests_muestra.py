"""Pruebas de los datos de muestra (reiniciar_datos_temporales): calzan con las
cuentas del script de datos ficticios y todas las pantallas abren con ellos."""

import shutil
import tempfile

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.convenios.models import Convenio

from . import temporal

CUENTAS = {"33.333.333-3", "44.444.444-4", "55.555.555-5", "77.777.777-7", "18.765.432-7"}


class DatosDeMuestraPruebas(TestCase):

    def setUp(self):
        carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, carpeta, ignore_errors=True)
        ajuste = override_settings(MEDIA_ROOT=carpeta)
        ajuste.enable()
        self.addCleanup(ajuste.disable)
        call_command("reiniciar_datos_temporales", verbosity=0, stdout=open(carpeta + "/salida.txt", "w"))
        self.datos = temporal.leer()
        self.pedidos = {p["numero"]: p for p in temporal.todos_los_pedidos(self.datos)}

    def entrar(self, rut, nombre, apellido, rol="cliente", **extra):
        usuario = get_user_model().objects.create_user(
            username=rut, password="x", rol=rol, first_name=nombre, last_name=apellido, email=f"{rut[:2]}@o.cl",
            correo_verificado_en=timezone.now(), datos_personales_leidos_en=timezone.now(),
            datos_personales_version=settings.VERSION_AVISO_DATOS, **extra)
        self.client.force_login(usuario)
        return usuario

    def abre(self, nombre, *args, espacio="pedidos"):
        respuesta = self.client.get(reverse(f"{espacio}:{nombre}", args=args))
        self.assertEqual(respuesta.status_code, 200, f"{nombre} {args}")
        return respuesta

    def test_pedidos_de_las_cuentas_de_prueba(self):
        estados = {}
        for pedido in self.pedidos.values():
            self.assertIn(pedido["cliente"]["rut"], CUENTAS)
            self.assertRegex(pedido["cliente"]["correo"], r"^prueba\.amaru\+\w+@gmail\.com$")     # nada sale a terceros
            self.assertTrue(pedido["receta_id"] or pedido.get("grupal"), pedido["numero"])
            estados.setdefault(pedido["cliente"]["rut"], set()).add(pedido["estado"])
        self.assertLessEqual({"retirado", "listo", "en_laboratorio", "recibido"}, estados["33.333.333-3"])
        self.assertLessEqual({"por_autorizar", "rechazado"}, estados["55.555.555-5"])
        self.assertIn("por_autorizar", estados["77.777.777-7"])
        self.assertTrue(self.pedidos["OA-0010"]["grupal"])
        self.assertEqual(self.pedidos["OA-0007"]["receta_id"], 7)
        self.assertEqual(self.pedidos["OA-0013"]["pago"]["estado"], "falta_adelanto")
        # Varios meses distintos para el informe anual
        self.assertGreaterEqual(len({p["fecha"][3:] for p in self.pedidos.values()}), 5)

    def test_cliente_particular(self):
        self.entrar("33.333.333-3", "Cliente", "Particular", tipo_cliente="particular")
        self.assertContains(self.client.get(reverse("usuarios:inicio_cliente")), "campana__numero")
        self.abre("mis_pedidos")
        for numero in ("OA-0001", "OA-0004", "OA-0005", "OA-0008", "OA-0009", "OA-0013"):
            self.abre("detalle", numero)
        tipos = {item["tipo"] for item in self.abre("historial_cliente").context["items"]}
        self.assertEqual(tipos, {"pedido", "retiro", "cita", "garantia"})
        avisos = self.abre("notificaciones")
        self.assertContains(avisos, "Recuerda tu cita mañana")
        self.assertContains(avisos, "OA-0008 están listos para retirar")
        self.assertContains(self.abre("mis_garantias"), "G-0001")
        self.assertContains(self.abre("nueva_garantia"), "OA-0005")
        self.abre("mis_citas")

    def test_convenio_empresa_e_invitada(self):
        convenio = Convenio.objects.create(empresa="Empresa Vigente", codigo="PRUEBA-VIGENTE", vigente_hasta="2030-12-31")
        self.entrar("55.555.555-5", "Cliente", "Convenio", tipo_cliente="convenio", convenio=convenio)
        self.assertContains(self.abre("detalle", "OA-0006"), "Pagar el 100 %")
        self.abre("detalle", "OA-0011")
        self.entrar("44.444.444-4", "Cliente", "Empresa", tipo_cliente="empresa")
        self.assertContains(self.abre("detalle", "OA-0010"), "Constructora Ejemplo SpA")
        self.client.logout()
        respuesta = self.client.post(reverse("pedidos:invitado_estado"), {"numero": "OA-0007", "rut": "18.765.432-7"})
        self.assertRedirects(respuesta, reverse("pedidos:invitado_estado_pedido", args=["OA-0007"]))

    def test_personal_y_gerencia(self):
        self.entrar("22.222.222-2", "Trabajador", "Prueba", rol="trabajador")
        self.abre("personal_lista")
        for numero, pedido in self.pedidos.items():
            self.abre("personal_detalle", numero)
            if pedido["orden"]:
                self.abre("personal_orden", numero)
        self.abre("personal_retiro", "OA-0008")
        self.abre("personal_garantia", "G-0001")
        self.assertContains(self.abre("agenda"), "Cliente Particular")
        lotes = self.abre("lista", espacio="lotes")
        self.assertContains(lotes, "Armar lote de Empresa Vigente")
        self.assertContains(lotes, "Armar lote de Minera Ejemplo")
        for numero in ("L-0001", "L-0002", "L-0003"):
            self.abre("detalle", numero, espacio="lotes")
        self.entrar("11.111.111-1", "Gerente", "Prueba", rol="gerente")
        self.assertEqual(self.abre("historial").context["totales"]["cantidad"], len(self.pedidos))
        informe = self.abre("informe_anual")
        self.assertGreaterEqual(sum(1 for mes in informe.context["meses"] if mes["cantidad"]), 5)
