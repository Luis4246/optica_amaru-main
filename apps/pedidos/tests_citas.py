"""Pruebas de citas (HU07), historial del cliente (HU18) y notificaciones (HU19)."""

import shutil
import tempfile

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from . import temporal
from .views_citas import dias_disponibles


class ClienteBase(TestCase):

    def setUp(self):
        carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, carpeta, ignore_errors=True)
        ajuste = override_settings(MEDIA_ROOT=carpeta)
        ajuste.enable()
        self.addCleanup(ajuste.disable)
        datos = temporal.leer()
        self.pedido = datos["pedidos"][0]
        Usuario = get_user_model()
        self.cliente = Usuario.objects.create_user(
            username=self.pedido["cliente"]["rut"], password="x", rol="cliente", tipo_cliente="particular",
            email="ana@correo.cl", first_name="Ana", last_name="Soto", correo_verificado_en=timezone.now(),
            datos_personales_leidos_en=timezone.now(), datos_personales_version=settings.VERSION_AVISO_DATOS)
        self.client.force_login(self.cliente)

    def agendar(self, **cambios):
        dia = dias_disponibles(temporal.leer())[0]
        datos = {"para": "titular", "dia": dia["valor"], "hora": dia["horas"][0], **cambios}
        return self.client.post(reverse("pedidos:nueva_cita"), datos), dia


class CitasPruebas(ClienteBase):

    def test_agendar_y_recibir_correo(self):
        respuesta, dia = self.agendar()
        self.assertRedirects(respuesta, reverse("pedidos:mis_citas"))
        cita = temporal.leer()["citas"][0]
        self.assertEqual((cita["dia"], cita["estado"]), (dia["valor"], "agendada"))
        self.assertEqual(mail.outbox[-1].to, ["ana@correo.cl"])
        self.assertContains(self.client.get(reverse("pedidos:mis_citas")), dia["horas"][0])

    def test_hora_tomada_ya_no_aparece(self):
        _, dia = self.agendar()
        libres = next(d for d in dias_disponibles(temporal.leer()) if d["valor"] == dia["valor"])["horas"]
        self.assertNotIn(dia["horas"][0], libres)
        respuesta, _ = self.agendar(dia=dia["valor"], hora=dia["horas"][0])
        self.assertContains(respuesta, "ya no está disponible")

    def test_cita_para_otra_persona_la_guarda_como_carga(self):
        # Con datos incompletos no se agenda y se vuelve a mostrar el formulario
        respuesta, _ = self.agendar(para="otra", nombre_beneficiario="", rut_beneficiario="", parentesco="")
        self.assertContains(respuesta, "Revisa los datos de la otra persona")
        self.assertEqual(temporal.leer().get("citas", []), [])
        # Con sus datos: se agenda para ella y queda como carga del cliente
        respuesta, _ = self.agendar(para="otra", nombre_beneficiario="Luis Soto Díaz",
                                    rut_beneficiario="15.234.678-6", parentesco="padre")
        self.assertRedirects(respuesta, reverse("pedidos:mis_citas"))
        self.assertEqual(temporal.leer()["citas"][0]["para"], "Luis Soto Díaz")
        self.assertTrue(self.cliente.beneficiarios.filter(rut="15.234.678-6").exists())

    def test_empresa_agenda_para_un_trabajador(self):
        """Empresa sin convenio: sin parentesco y sin guardarlo como carga."""
        self.cliente.tipo_cliente = "empresa"
        self.cliente.save()
        respuesta = self.client.get(reverse("pedidos:nueva_cita"))
        self.assertContains(respuesta, "Otro trabajador")
        self.assertNotContains(respuesta, "Parentesco")
        respuesta, _ = self.agendar(para="otra", nombre_beneficiario="Pedro Mamani", rut_beneficiario="15.234.678-6")
        self.assertRedirects(respuesta, reverse("pedidos:mis_citas"))
        cita = temporal.leer()["citas"][0]
        self.assertEqual((cita["para"], cita["para_rut"]), ("Pedro Mamani", "15.234.678-6"))
        self.assertFalse(self.cliente.beneficiarios.exists())

    def test_sin_fines_de_semana(self):
        from datetime import date
        self.assertTrue(all(date.fromisoformat(d["valor"]).weekday() < 5 for d in dias_disponibles(temporal.leer())))

    def test_cancelar(self):
        self.agendar()
        numero = temporal.leer()["citas"][0]["numero"]
        self.client.post(reverse("pedidos:mis_citas"), {"cita": numero})
        self.assertEqual(temporal.leer()["citas"][0]["estado"], "cancelada")

    def test_el_personal_marca_atendida(self):
        self.agendar()
        numero = temporal.leer()["citas"][0]["numero"]
        trabajador = get_user_model().objects.create_user(username="22.222.222-2", password="x", rol="trabajador", email="t@o.cl")
        self.client.force_login(trabajador)
        self.assertContains(self.client.get(reverse("pedidos:agenda")), "Ana Soto")
        self.client.post(reverse("pedidos:agenda"), {"cita": numero, "estado": "atendida"})
        self.assertEqual(temporal.leer()["citas"][0]["estado"], "atendida")


class HistorialYAvisosPruebas(ClienteBase):

    def test_historial_junta_pedidos_y_citas(self):
        self.agendar()
        respuesta = self.client.get(reverse("pedidos:historial_cliente"))
        tipos = {item["tipo"] for item in respuesta.context["items"]}
        self.assertEqual(tipos, {"pedido", "cita"})
        solo_citas = self.client.get(reverse("pedidos:historial_cliente"), {"tipo": "cita"})
        self.assertTrue(all(i["tipo"] == "cita" for i in solo_citas.context["items"]))

    def test_aviso_cuando_la_optica_cambia_el_estado(self):
        datos = temporal.leer()
        pedido = temporal.buscar_pedido(datos, self.pedido["numero"])
        temporal.registrar(pedido, "Listo para retiro", "Luis", "listo")
        temporal.guardar(datos)
        inicio = self.client.get(reverse("usuarios:inicio_cliente"))
        self.assertContains(inicio, "campana__numero")
        avisos = self.client.get(reverse("pedidos:notificaciones"))
        self.assertContains(avisos, "están listos para retirar")
        # Al abrirlas quedan vistas
        self.assertEqual(self.client.get(reverse("pedidos:notificaciones")).context["avisos"][0]["nuevo"], False)
