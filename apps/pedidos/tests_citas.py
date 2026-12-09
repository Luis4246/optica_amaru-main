"""Pruebas de citas (HU07), historial del cliente (HU18) y notificaciones (HU19)."""

import shutil
import tempfile

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from . import presentar
from .models import Pedido
from .tests import ConDatosDelScript, cuenta
from datetime import date, time, timedelta

from apps.convenios.models import Convenio
from apps.recetas.models import Cita, HoraBloqueada, Operativo

from .views_citas import dias_disponibles, dias_habiles


class ClienteBase(TestCase):

    def setUp(self):
        carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, carpeta, ignore_errors=True)
        ajuste = override_settings(MEDIA_ROOT=carpeta)
        ajuste.enable()
        self.addCleanup(ajuste.disable)
        self.cliente = get_user_model().objects.create_user(
            username="19.654.872-6", password="x", rol="cliente", tipo_cliente="particular",
            email="ana@correo.cl", first_name="Ana", last_name="Soto", correo_verificado_en=timezone.now(),
            datos_personales_leidos_en=timezone.now(), datos_personales_version=settings.VERSION_AVISO_DATOS)
        self.client.force_login(self.cliente)

    def agendar(self, **cambios):
        dia = dias_disponibles()[0]
        datos = {"para": "titular", "dia": dia["valor"], "hora": dia["horas"][0], **cambios}
        return self.client.post(reverse("pedidos:nueva_cita"), datos), dia


class CitasPruebas(ClienteBase):

    def test_agendar_y_recibir_correo(self):
        respuesta, dia = self.agendar()
        self.assertRedirects(respuesta, reverse("pedidos:mis_citas"))
        cita = Cita.objects.get()
        self.assertEqual((cita.dia.isoformat(), cita.estado), (dia["valor"], "agendada"))
        self.assertEqual(mail.outbox[-1].to, ["ana@correo.cl"])
        self.assertContains(self.client.get(reverse("pedidos:mis_citas")), dia["horas"][0])

    def test_hora_tomada_ya_no_aparece(self):
        _, dia = self.agendar()
        libres = next(d for d in dias_disponibles() if d["valor"] == dia["valor"])["horas"]
        self.assertNotIn(dia["horas"][0], libres)
        # Otro cliente que tenía la página abierta envía la misma hora
        otro = get_user_model().objects.create_user(username="15.234.678-6", password="x", rol="cliente",
                                                    tipo_cliente="particular", correo_verificado_en=timezone.now(),
                                                    datos_personales_leidos_en=timezone.now(),
                                                    datos_personales_version=settings.VERSION_AVISO_DATOS)
        self.client.force_login(otro)
        respuesta = self.client.post(reverse("pedidos:nueva_cita"),
                                     {"para": "titular", "dia": dia["valor"], "hora": dia["horas"][0]})
        self.assertContains(respuesta, "ya no está disponible")

    def test_doble_clic_en_agendar_no_muestra_error(self):
        # El segundo envío llega con la hora que guardó el primero: no es un error
        _, dia = self.agendar()
        respuesta, _ = self.agendar(dia=dia["valor"], hora=dia["horas"][0])
        self.assertRedirects(respuesta, reverse("pedidos:mis_citas"))
        self.assertEqual(Cita.objects.count(), 1)
        self.assertEqual(len(mail.outbox), 1)                   # un solo correo

    def test_una_sola_cita_proxima_por_persona(self):
        _, dia = self.agendar()
        otro_dia = dias_disponibles()[1]
        respuesta, _ = self.agendar(dia=otro_dia["valor"], hora=otro_dia["horas"][0])
        self.assertContains(respuesta, "ya tiene una cita")
        self.assertEqual(Cita.objects.count(), 1)
        # Para otra persona sí puede, y al cancelar la suya puede tomar otra
        respuesta, _ = self.agendar(dia=otro_dia["valor"], hora=otro_dia["horas"][0], para="otra",
                                    nombre_beneficiario="Luis Soto Díaz", rut_beneficiario="15.234.678-6", parentesco="padre")
        self.assertRedirects(respuesta, reverse("pedidos:mis_citas"))
        Cita.objects.filter(para_rut=self.cliente.username).update(estado="cancelada")
        respuesta, _ = self.agendar(dia=otro_dia["valor"], hora=otro_dia["horas"][1])
        self.assertRedirects(respuesta, reverse("pedidos:mis_citas"))

    def test_cita_para_otra_persona_la_guarda_como_carga(self):
        # Con datos incompletos no se agenda y se vuelve a mostrar el formulario
        respuesta, _ = self.agendar(para="otra", nombre_beneficiario="", rut_beneficiario="", parentesco="")
        self.assertContains(respuesta, "Revisa los datos de la otra persona")
        self.assertFalse(Cita.objects.exists())
        # Con sus datos: se agenda para ella y queda como carga del cliente
        respuesta, _ = self.agendar(para="otra", nombre_beneficiario="Luis Soto Díaz",
                                    rut_beneficiario="15.234.678-6", parentesco="padre")
        self.assertRedirects(respuesta, reverse("pedidos:mis_citas"))
        self.assertEqual(Cita.objects.get().para, "Luis Soto Díaz")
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
        cita = Cita.objects.get()
        self.assertEqual((cita.para, cita.para_rut), ("Pedro Mamani", "15.234.678-6"))
        self.assertFalse(self.cliente.beneficiarios.exists())

    def test_sin_fines_de_semana(self):
        from datetime import date
        self.assertTrue(all(date.fromisoformat(d["valor"]).weekday() < 5 for d in dias_disponibles()))

    def test_cancelar(self):
        self.agendar()
        numero = Cita.objects.get().numero
        self.client.post(reverse("pedidos:mis_citas"), {"cita": numero})
        self.assertEqual(Cita.objects.get().estado, "cancelada")

    def test_el_personal_marca_atendida(self):
        self.agendar()
        numero = Cita.objects.get().numero
        trabajador = get_user_model().objects.create_user(username="22.222.222-2", password="x", rol="trabajador", email="t@o.cl")
        self.client.force_login(trabajador)
        self.assertContains(self.client.get(reverse("pedidos:agenda")), "Ana Soto")
        # Antes del día no se puede marcar: solo cancelar
        self.client.post(reverse("pedidos:agenda"), {"cita": numero, "estado": "atendida"})
        self.assertEqual(Cita.objects.get().estado, "agendada")
        # El día de la cita, sí
        Cita.objects.update(dia=timezone.localdate())
        self.client.post(reverse("pedidos:agenda"), {"cita": numero, "estado": "atendida"})
        cita = Cita.objects.get()
        self.assertEqual((cita.estado, cita.registrada_por), ("atendida", trabajador))

    def test_citas_pasadas_sin_marcar_siguen_en_la_agenda(self):
        self.agendar()
        Cita.objects.update(dia=timezone.localdate() - timedelta(days=2))
        trabajador = get_user_model().objects.create_user(username="22.222.222-2", password="x", rol="trabajador", email="t@o.cl")
        self.client.force_login(trabajador)
        agenda = self.client.get(reverse("pedidos:agenda"))
        self.assertContains(agenda, "Sin marcar")
        self.assertEqual(len(agenda.context["sin_marcar"]), 1)

    def test_el_personal_cancela_y_avisa_al_cliente(self):
        self.agendar()
        numero = Cita.objects.get().numero
        trabajador = get_user_model().objects.create_user(username="22.222.222-2", password="x", rol="trabajador", email="t@o.cl")
        self.client.force_login(trabajador)
        self.assertContains(self.client.get(reverse("pedidos:agenda")), "Sí, cancelar la cita")
        self.client.post(reverse("pedidos:agenda"), {"cita": numero, "estado": "cancelada"})
        self.assertEqual(Cita.objects.get().estado, "cancelada")
        self.assertEqual(mail.outbox[-1].to, ["ana@correo.cl"])
        self.assertIn("cancelar esta cita", mail.outbox[-1].body)
        self.assertNotContains(self.client.get(reverse("pedidos:agenda")), "Ana Soto")   # la hora queda libre


class HorarioDeCitasPruebas(ClienteBase):
    """La gerente desactiva y vuelve a activar días u horas (HU07)."""

    def setUp(self):
        super().setUp()
        self.gerente = get_user_model().objects.create_user(username="11.111.111-1", password="x", rol="gerente", email="g@o.cl")
        self.dia = dias_disponibles()[0]

    def horario(self, accion, hora=""):
        self.client.force_login(self.gerente)
        respuesta = self.client.post(reverse("pedidos:horario_citas"), {"accion": accion, "dia": self.dia["valor"], "hora": hora})
        self.client.force_login(self.cliente)
        return respuesta

    def libres(self):
        return next((d["horas"] for d in dias_disponibles() if d["valor"] == self.dia["valor"]), [])

    def test_dia_desactivado_no_se_ofrece_y_vuelve_al_activarlo(self):
        self.horario("desactivar")
        self.assertEqual(self.libres(), [])
        respuesta, _ = self.agendar(dia=self.dia["valor"], hora="10:00")
        self.assertContains(respuesta, "Elige un día")
        self.horario("activar")
        self.assertEqual(self.libres(), self.dia["horas"])

    def test_hora_desactivada_no_se_puede_agendar(self):
        self.horario("desactivar", "10:00")
        self.assertNotIn("10:00", self.libres())
        respuesta, _ = self.agendar(dia=self.dia["valor"], hora="10:00")         # enviada a mano
        self.assertContains(respuesta, "ya no está disponible")
        self.assertFalse(Cita.objects.exists())
        self.horario("activar", "10:00")
        self.assertIn("10:00", self.libres())

    def test_no_desactiva_con_citas_agendadas(self):
        self.agendar(dia=self.dia["valor"], hora="10:00")
        for hora in ("10:00", ""):                  # esa hora y el día completo
            self.horario("desactivar", hora)
            self.assertFalse(HoraBloqueada.objects.exists())
        self.client.force_login(self.gerente)
        aviso = self.client.post(reverse("pedidos:horario_citas"), {"accion": "desactivar", "dia": self.dia["valor"]}, follow=True)
        self.assertContains(aviso, "tiene 1 cita(s) agendada(s)")
        # Cancelada desde la agenda, ya se puede
        Cita.objects.update(estado="cancelada")
        self.horario("desactivar")
        self.assertTrue(HoraBloqueada.objects.filter(hora=None).exists())

    def test_la_pantalla_muestra_lo_desactivado(self):
        self.horario("desactivar", "10:30")
        self.client.force_login(self.gerente)
        dia = self.client.get(reverse("pedidos:horario_citas")).context["dias"][0]
        self.assertTrue(dia["activo"])
        self.assertEqual([h["hora"] for h in dia["horas"] if not h["activa"]], ["10:30"])

    def ajustar(self, desde, hasta):
        self.client.force_login(self.gerente)
        respuesta = self.client.post(reverse("pedidos:horario_citas"),
                                     {"accion": "ajustar", "dia": self.dia["valor"], "desde": desde, "hasta": hasta},
                                     follow=True)
        self.client.force_login(self.cliente)
        return respuesta

    def test_abrir_mas_tarde_y_cerrar_mas_temprano(self):
        self.horario("desactivar", "14:00")                       # ya apagada: se mantiene
        self.ajustar("12:00", "16:30")
        libres = self.libres()
        self.assertEqual((libres[0], libres[-1]), ("12:00", "16:30"))
        self.assertNotIn("14:00", libres)

    def test_no_ajusta_con_citas_fuera_del_horario(self):
        self.agendar(dia=self.dia["valor"], hora="10:00")
        self.assertContains(self.ajustar("11:00", "18:30"), "tiene 1 cita(s) fuera de ese horario")
        self.assertFalse(HoraBloqueada.objects.exists())

    def test_ajuste_al_reves_no_se_guarda(self):
        self.assertContains(self.ajustar("16:00", "12:00"), "no sea posterior")
        self.assertFalse(HoraBloqueada.objects.exists())

    def test_feriados_no_son_dias_habiles(self):
        self.assertFalse(presentar.es_dia_habil(date(2026, 12, 8)))                     # Inmaculada Concepción
        self.assertEqual(presentar.sumar_dias_habiles(date(2026, 12, 7), 1), date(2026, 12, 9))
        self.assertTrue(all(presentar.es_dia_habil(d) for d in dias_habiles()))

    def cambiar_horario(self, abre, cierra):
        self.client.force_login(self.gerente)
        respuesta = self.client.post(reverse("pedidos:horario_citas"),
                                     {"accion": "horario", "abre_semana": abre, "cierra_semana": cierra}, follow=True)
        self.client.force_login(self.cliente)
        return respuesta

    def test_horario_de_atencion_cambia_las_horas_y_contactanos(self):
        self.assertContains(self.cambiar_horario("09:00", "14:00"), "citas de 09:00 a 13:30")
        libres = self.libres()
        self.assertEqual((libres[0], libres[-1]), ("09:00", "13:30"))
        self.assertContains(self.client.get(reverse("contacto:contacto")), "09:00 a 14:00")

    def test_horario_de_atencion_no_deja_citas_fuera(self):
        self.agendar(dia=self.dia["valor"], hora="17:00")
        self.assertContains(self.cambiar_horario("10:00", "15:00"), "fuera de ese horario")
        self.assertEqual(self.libres()[-1], "18:30")                    # no cambió

    def test_calendario_y_dia_elegido(self):
        self.horario("desactivar")
        self.client.force_login(self.gerente)
        respuesta = self.client.get(reverse("pedidos:horario_citas") + f"?dia={self.dia['valor']}")
        self.assertEqual(respuesta.context["elegido"]["valor"], self.dia["valor"])
        self.assertContains(respuesta, "dia-gerente--cerrado dia-gerente--elegido")
        self.assertContains(respuesta, "Volver a abrir el día")

    def test_solo_la_gerente(self):
        trabajador = get_user_model().objects.create_user(username="22.222.222-2", password="x", rol="trabajador", email="t@o.cl")
        self.client.force_login(trabajador)
        self.client.post(reverse("pedidos:horario_citas"), {"accion": "desactivar", "dia": self.dia["valor"]})
        self.assertFalse(HoraBloqueada.objects.exists())
        self.assertEqual(self.client.get(reverse("pedidos:horario_citas")).status_code, 302)   # al login del personal


class OperativoPruebas(ClienteBase):
    """Operativo en terreno: lo programa la gerente y el cliente NO agenda ahí (HU07)."""

    def setUp(self):
        super().setUp()
        self.convenio = Convenio.objects.create(empresa="Minera Norte", codigo="MN1",
                                                vigente_hasta=timezone.localdate() + timedelta(days=365))
        self.cliente.tipo_cliente, self.cliente.convenio = "convenio", self.convenio
        self.cliente.save()
        self.gerente = get_user_model().objects.create_user(username="11.111.111-1", password="x", rol="gerente", email="g@o.cl")
        self.dia = dias_habiles()[0]
        self.operativo = Operativo.objects.create(convenio=self.convenio, dia=self.dia, desde=time(8, 0),
                                                  hasta=time(9, 0), lugar="Faena Norte", cupo=2)

    def test_horas_del_operativo(self):
        self.assertEqual(self.operativo.horas(), ["08:00", "08:30"])

    def test_el_cliente_del_convenio_agenda_solo_en_la_optica(self):
        respuesta = self.client.get(reverse("pedidos:nueva_cita"), {"operativo": self.operativo.pk})
        self.assertNotContains(respuesta, "Faena Norte")
        self.assertNotIn("operativos", respuesta.context)
        # Aunque escriba ?operativo= en la dirección, la cita queda en la óptica
        url = reverse("pedidos:nueva_cita") + f"?operativo={self.operativo.pk}"
        hora = dias_disponibles()[0]["horas"][0]
        datos = {"para": "titular", "dia": dias_disponibles()[0]["valor"], "hora": hora}
        self.assertRedirects(self.client.post(url, datos), reverse("pedidos:mis_citas"))
        cita = Cita.objects.get()
        self.assertIsNone(cita.operativo)
        self.assertEqual(cita.lugar, "Óptica Amaru")

    def test_la_gerente_programa_y_elimina(self):
        self.client.force_login(self.gerente)
        url = reverse("pedidos:operativos_citas")
        datos = {"nombre": "Jardín infantil Los Copihues", "dia": self.dia.isoformat(), "desde": "10:00",
                 "hasta": "09:00", "lugar": "Planta", "cupo": 3}
        self.assertContains(self.client.post(url, datos), "Debe terminar después")
        sabado = self.dia + timedelta(days=5 - self.dia.weekday())
        self.assertContains(self.client.post(url, {**datos, "hasta": "12:00", "dia": sabado.isoformat()}), "de lunes a viernes")
        self.assertRedirects(self.client.post(url, {**datos, "hasta": "12:00"}), url)
        self.assertTrue(Operativo.objects.filter(lugar="Planta", creado_por=self.gerente,
                                                 nombre="Jardín infantil Los Copihues", convenio=None).exists())
        # "A dónde va" es obligatorio
        sin_nombre = self.client.post(url, {**datos, "nombre": "", "hasta": "12:00"})
        self.assertEqual(sin_nombre.status_code, 200)
        self.assertContains(self.client.get(url), "Jardín infantil Los Copihues")
        # Con una cita agendada no se elimina; cancelada, sí (y se borra con él)
        Cita.objects.create(titular=self.cliente, para="Cliente", para_rut=self.cliente.username,
                            operativo=self.operativo, dia=self.dia, hora=time(8, 0))
        eliminar = {"accion": "eliminar", "operativo": self.operativo.pk}
        self.assertContains(self.client.post(url, eliminar, follow=True), "tiene 1 cita(s)")
        Cita.objects.update(estado="cancelada")
        self.client.post(url, eliminar)
        self.assertFalse(Operativo.objects.filter(pk=self.operativo.pk).exists())
        self.assertFalse(Cita.objects.exists())

    def test_editar_historial_pdf_y_aviso_al_equipo(self):
        from django.core import mail
        trabajador = get_user_model().objects.create_user(username="22.222.222-2", password="x", rol="trabajador",
                                                          email="t@o.cl", first_name="Luis")
        self.client.force_login(self.gerente)
        url = reverse("pedidos:operativos_citas")
        # Al programar uno, al equipo le llega un correo
        mail.outbox.clear()
        datos = {"nombre": "Feria de salud", "dia": self.dia.isoformat(), "desde": "10:00", "hasta": "12:00",
                 "lugar": "Plaza 23 de Marzo", "cupo": 1}
        self.client.post(url, datos)
        self.assertEqual([m.to for m in mail.outbox], [["t@o.cl"]])
        self.assertIn("Feria de salud", mail.outbox[0].subject)
        # Editar corrige el operativo
        feria = Operativo.objects.get(nombre="Feria de salud")
        prefijo = f"e{feria.pk}-"
        self.client.post(url, {"accion": "editar", "operativo": feria.pk, prefijo + "nombre": "Feria de la salud",
                               prefijo + "dia": self.dia.isoformat(), prefijo + "desde": "10:00",
                               prefijo + "hasta": "13:00", prefijo + "lugar": "Plaza", prefijo + "cupo": 2})
        feria.refresh_from_db()
        self.assertEqual((feria.nombre, feria.cupo), ("Feria de la salud", 2))
        # Uno que ya pasó va al historial como realizado y no se elimina
        pasado = Operativo.objects.create(nombre="Jardín Los Copihues", dia=timezone.localdate() - timedelta(days=3),
                                          desde=time(9, 0), hasta=time(11, 0), lugar="Jardín", cupo=1)
        pagina = self.client.get(url)
        self.assertContains(pagina, "Operativo realizado")
        self.assertContains(pagina, "Jardín Los Copihues")
        self.client.post(url, {"accion": "eliminar", "operativo": pasado.pk})
        self.assertTrue(Operativo.objects.filter(pk=pasado.pk).exists())
        # El informe para imprimir trae los próximos y los realizados
        informe = self.client.get(reverse("pedidos:informe_operativos"))
        self.assertContains(informe, "Feria de la salud")
        self.assertContains(informe, "Jardín Los Copihues")
        # El trabajador ve el aviso en su panel
        self.client.force_login(trabajador)
        self.assertContains(self.client.get(reverse("usuarios:inicio_trabajador")), "Operativo en terreno")

    def test_el_de_hoy_pasa_al_historial_al_terminar(self):
        """Hoy de 09:00 a 11:00: a las 10:30 sigue en próximos; a las 11:30 ya está realizado."""
        from datetime import datetime
        from unittest import mock
        hoy = timezone.localdate()
        operativo = Operativo.objects.create(nombre="Feria", dia=hoy, desde=time(9, 0), hasta=time(11, 0),
                                             lugar="Plaza", cupo=1)
        a_las = lambda hora, minuto: timezone.make_aware(datetime.combine(hoy, time(hora, minuto)))
        with mock.patch("apps.recetas.models.timezone.localtime", return_value=a_las(10, 30)):
            self.assertFalse(operativo.realizado)
            self.assertIn(operativo, Operativo.proximos())
        with mock.patch("apps.recetas.models.timezone.localtime", return_value=a_las(11, 30)):
            self.assertTrue(operativo.realizado)
            self.assertIn(operativo, Operativo.realizados())
            self.assertNotIn(operativo, Operativo.proximos())

    def test_solo_la_gerente_programa(self):
        self.assertEqual(self.client.get(reverse("pedidos:operativos_citas")).status_code, 302)


class NotificacionesVistasPruebas(ClienteBase):
    """HU19: lo leído queda en la base, no en la sesión (corre también en SQLite)."""

    def test_lo_leido_sigue_leido_al_volver_a_entrar(self):
        pedido = Pedido.objects.create(cliente=self.cliente, tipo_cliente="particular", cristal="monofocal",
                                       plazo="5 días hábiles", total=50000, metodo_firma="dibujo")
        pedido.registrar("Lentes listos", "Luis", "listo")
        url = reverse("pedidos:notificaciones")
        self.assertTrue(self.client.get(url).context["avisos"][0]["nuevo"])
        self.client.logout()
        self.client.force_login(self.cliente)
        self.assertFalse(self.client.get(url).context["avisos"][0]["nuevo"])
        # Un aviso posterior vuelve a ser nuevo
        pedido.registrar("Pedido cancelado", "Luis", "cancelado")
        self.assertEqual([a["nuevo"] for a in self.client.get(url).context["avisos"]], [True, False])


class HistorialYAvisosPruebas(ClienteBase, ConDatosDelScript):
    """Con 33.333.333-3 del script: pedidos, retiros, una garantía y la cita de mañana."""

    def setUp(self):
        super().setUp()
        self.cliente = cuenta("33.333.333-3")
        self.client.force_login(self.cliente)


    def test_historial_junta_pedidos_y_citas(self):
        self.agendar()
        respuesta = self.client.get(reverse("pedidos:historial_cliente"))
        tipos = {item["tipo"] for item in respuesta.context["items"]}
        self.assertEqual(tipos, {"pedido", "retiro", "cita", "garantia"})
        solo_citas = self.client.get(reverse("pedidos:historial_cliente"), {"tipo": "cita"})
        self.assertTrue(all(i["tipo"] == "cita" for i in solo_citas.context["items"]))

    def test_historial_agrupado_por_mes(self):
        respuesta = self.client.get(reverse("pedidos:historial_cliente"))
        meses = respuesta.context["meses"]
        self.assertEqual(sum(len(m["items"]) for m in meses), len(respuesta.context["items"]))
        self.assertEqual(len({m["texto"] for m in meses}), len(meses))       # un grupo por mes
        self.assertContains(respuesta, 'class="actividad__dia" open', count=1)  # solo el más nuevo abierto

    def test_limpiar_notificaciones(self):
        Pedido.objects.get(pk=13).registrar("Pedido cancelado", "Luis", "cancelado")
        self.assertTrue(self.client.get(reverse("pedidos:notificaciones")).context["avisos"])
        r = self.client.post(reverse("pedidos:notificaciones"), {"accion": "limpiar"})
        self.assertRedirects(r, reverse("pedidos:notificaciones"))
        self.assertEqual(self.client.get(reverse("pedidos:notificaciones")).context["avisos"], [])
        self.assertNotContains(self.client.get(reverse("usuarios:inicio_cliente")), "campana__numero")
        # Lo que llega después sí se ve
        Pedido.objects.get(pk=13).registrar("Listo", "Luis", "listo")
        Pedido.objects.get(pk=13).historial.filter(estado="listo").update(fecha=timezone.now() + timedelta(minutes=1))
        avisos = self.client.get(reverse("pedidos:notificaciones")).context["avisos"]
        self.assertEqual([a["texto"] for a in avisos], ["¡Tus lentes del pedido OA-0013 están listos para retirar!"])

    def test_inicio_lleva_a_mi_receta_y_garantia(self):
        inicio = self.client.get(reverse("usuarios:inicio_cliente"))
        accesos = inicio.content.decode().split('class="menu-tarjetas"')[1]
        self.assertIn(reverse("recetas:mi_receta"), accesos)
        self.assertIn(reverse("pedidos:mis_garantias"), accesos)
        self.assertNotIn(reverse("pedidos:historial_cliente"), accesos)   # solo en el menú lateral

    def test_aviso_cuando_la_optica_cambia_el_estado(self):
        Pedido.objects.get(pk=13).registrar("Pedido cancelado", "Luis", "cancelado")
        inicio = self.client.get(reverse("usuarios:inicio_cliente"))
        self.assertContains(inicio, "campana__numero")
        avisos = self.client.get(reverse("pedidos:notificaciones"))
        self.assertEqual(avisos.context["avisos"][0]["texto"], "El pedido OA-0013 quedó cancelado")
        # Al abrirlas quedan vistas, también después de cerrar la sesión
        self.client.logout()
        self.client.force_login(self.cliente)
        self.assertEqual(self.client.get(reverse("pedidos:notificaciones")).context["avisos"][0]["nuevo"], False)
        self.assertNotContains(self.client.get(reverse("usuarios:inicio_cliente")), "campana__numero")
