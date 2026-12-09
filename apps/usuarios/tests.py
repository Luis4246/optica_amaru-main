"""Pruebas del módulo usuarios."""

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from urllib.parse import urlencode
from django.contrib.auth import SESSION_KEY

from django.conf import settings
from django.test import override_settings
from django.utils import timezone

from datetime import timedelta
from smtplib import SMTPException
from unittest.mock import patch

from django.contrib.auth.hashers import check_password, make_password
from django.core import mail

from .models import CodigoVerificacion, DatosEmpresa, Usuario
from .servicios import (
    ESPERA_REENVIO_SEGUNDOS,
    MAX_ENVIOS_POR_HORA,
    MAX_INTENTOS,
    PROPOSITO_VERIFICAR,
    comprobar_codigo_verificacion,
    enviar_codigo_verificacion,
)
from .validadores import calcular_digito_verificador, formatear_rut, validar_rut


class RutPruebas(TestCase):
    """Pruebas del RUT chileno."""

    def test_digito_verificador(self):
        self.assertEqual(calcular_digito_verificador("11111111"), "1")
        self.assertEqual(calcular_digito_verificador("12345678"), "5")

    def test_formatear_rut(self):
        self.assertEqual(formatear_rut("123456785"), "12.345.678-5")
        self.assertEqual(formatear_rut("12.345.678-5"), "12.345.678-5")

    def test_rut_valido(self):
        validar_rut("12.345.678-5")  # No debe dar error

    def test_rut_invalido(self):
        with self.assertRaises(ValidationError):
            validar_rut("12.345.678-9")


class UsuarioPruebas(TestCase):
    """Pruebas del modelo Usuario."""

    def test_rut_se_guarda_con_formato(self):
        usuario = Usuario.objects.create_user(username="123456785", email="cliente@correo.cl",
                                              password="ClaveSegura123")
        self.assertEqual(usuario.username, "12.345.678-5")
        self.assertEqual(usuario.rol, "cliente")

    def test_superusuario_es_gerente(self):
        gerente = Usuario.objects.create_superuser(username="11111111-1", email="gerente@correo.cl",
                                                   password="ClaveSegura123")
        self.assertEqual(gerente.rol, "gerente")


class PaginasPruebas(TestCase):
    """Pruebas de páginas, autenticación y acceso según el rol."""

    CLAVE = "ClaveSegura123"

    @classmethod
    def setUpTestData(cls):
        """Prepara las cuentas que utilizarán las pruebas."""
        cls.cliente = Usuario.objects.create_user(
            username="12.345.678-5",
            email="cliente@ejemplo.cl",
            password=cls.CLAVE,
            first_name="Ana",
            last_name="Rojas",
            rol="cliente",
            tipo_cliente="particular",
            is_active=True,
            correo_verificado_en=timezone.now(),
            datos_personales_leidos_en=timezone.now(),
            datos_personales_version=settings.VERSION_AVISO_DATOS,
        )

        cls.trabajador = Usuario.objects.create_user(
            username="22.222.222-2",
            email="trabajador@ejemplo.cl",
            password=cls.CLAVE,
            first_name="Pedro",
            last_name="Soto",
            rol="trabajador",
            is_active=True,
        )

        cls.gerente = Usuario.objects.create_user(
            username="11.111.111-1",
            email="gerente@ejemplo.cl",
            password=cls.CLAVE,
            first_name="Laura",
            last_name="Díaz",
            rol="gerente",
            is_active=True,
        )

    def test_paginas_publicas_responden(self):
        nombres = [
            "ingresar",
            "ingresar_personal",
            "registro",
            "recuperar_contrasena",
        ]

        for nombre in nombres:
            with self.subTest(pagina=nombre):
                respuesta = self.client.get(
                    reverse("usuarios:" + nombre)
                )
                self.assertEqual(respuesta.status_code, 200)

    def test_nueva_contrasena_sin_solicitud_redirige(self):
        """No permite acceder al segundo paso sin iniciar la recuperación."""
        respuesta = self.client.get(reverse("usuarios:nueva_contrasena"))
        self.assertRedirects(
            respuesta,
            reverse("usuarios:recuperar_contrasena"),
        )

    def test_nueva_contrasena_con_solicitud_muestra_formulario(self):
        """Muestra el segundo paso sin revelar si existe una cuenta apta."""
        sesion = self.client.session
        sesion["recuperacion_iniciada"] = True
        sesion["usuario_por_recuperar_id"] = None
        sesion.save()

        respuesta = self.client.get(reverse("usuarios:nueva_contrasena"))

        self.assertEqual(respuesta.status_code, 200)
        self.assertTemplateUsed(respuesta, "usuarios/nueva_contrasena.html")
        self.assertContains(respuesta, 'name="codigo"')
        self.assertContains(respuesta, 'name="contrasena"')

    def test_bienvenida_cada_vez(self):
        primera = self.client.get(reverse("usuarios:ingresar"))
        segunda = self.client.get(reverse("usuarios:ingresar"))

        self.assertContains(primera, 'class="bienvenida"')
        self.assertContains(segunda, 'class="bienvenida"')

    def test_paneles_sin_sesion_redirigen_al_ingreso(self):
        destinos = {
            "inicio_cliente": "ingresar",
            "inicio_trabajador": "ingresar_personal",
            "inicio_gerencia": "ingresar_personal",
            "datos_personales": "ingresar",
        }

        for panel, ingreso in destinos.items():
            with self.subTest(panel=panel):
                ruta_panel = reverse("usuarios:" + panel)
                ruta_ingreso = reverse("usuarios:" + ingreso)

                parametros = urlencode(
                    {"next": ruta_panel},
                    safe="/",
                )

                respuesta = self.client.get(ruta_panel)

                self.assertRedirects(
                    respuesta,
                    f"{ruta_ingreso}?{parametros}",
                )

    def test_ingreso_cliente_con_rut_en_distintos_formatos(self):
        formatos = [
            "12.345.678-5",
            "12345678-5",
            "123456785",
        ]

        for rut in formatos:
            with self.subTest(rut=rut):
                self.client.logout()

                respuesta = self.client.post(
                    reverse("usuarios:ingresar"),
                    {
                        "tipo_cliente": "particular",
                        "username": rut,
                        "password": self.CLAVE,
                    },
                )

                self.assertRedirects(
                    respuesta,
                    reverse("usuarios:inicio_cliente"),
                )
                self.assertEqual(
                    self.client.session[SESSION_KEY],
                    str(self.cliente.pk),
                )

    def test_ingreso_cliente_rechaza_datos_incorrectos(self):
        casos = [
            {
                "tipo_cliente": "particular",
                "username": self.cliente.username,
                "password": "Incorrecta",
            },
            {
                # RUT válido, pero sin una cuenta registrada.
                "tipo_cliente": "particular",
                "username": "44.444.444-4",
                "password": self.CLAVE,
            },
            {
                # La cuenta existe, pero su tipo es particular.
                "tipo_cliente": "convenio",
                "username": self.cliente.username,
                "password": self.CLAVE,
            },
        ]

        for numero, datos in enumerate(casos):
            with self.subTest(caso=numero):
                self.client.logout()

                respuesta = self.client.post(
                    reverse("usuarios:ingresar"),
                    datos,
                )

                self.assertContains(
                    respuesta,
                    "No pudimos iniciar sesión",
                    status_code=200,
                )
                self.assertNotIn(SESSION_KEY, self.client.session)

    def test_ingreso_sin_credenciales_no_abre_sesion(self):
        respuesta = self.client.post(
            reverse("usuarios:ingresar"),
            {"tipo_cliente": "convenio"},
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertTrue(respuesta.context["formulario"].errors)
        self.assertNotIn(SESSION_KEY, self.client.session)

    def test_ingreso_personal_redirige_segun_rol(self):
        casos = [
            (self.trabajador, "inicio_trabajador"),
            (self.gerente, "inicio_gerencia"),
        ]

        for usuario, panel in casos:
            with self.subTest(rol=usuario.rol):
                self.client.logout()

                respuesta = self.client.post(
                    reverse("usuarios:ingresar_personal"),
                    {
                        "username": usuario.username,
                        "password": self.CLAVE,
                    },
                )

                self.assertRedirects(
                    respuesta,
                    reverse("usuarios:" + panel),
                )
                self.assertEqual(
                    self.client.session[SESSION_KEY],
                    str(usuario.pk),
                )

    def test_ingreso_personal_rechaza_clave_incorrecta(self):
        respuesta = self.client.post(
            reverse("usuarios:ingresar_personal"),
            {
                "username": self.trabajador.username,
                "password": "Incorrecta",
            },
        )

        self.assertContains(
            respuesta,
            "No pudimos iniciar sesión",
            status_code=200,
        )
        self.assertNotIn(SESSION_KEY, self.client.session)

    def test_cuentas_inactivas_no_ingresan(self):
        casos = [
            (self.cliente, "ingresar"),
            (self.trabajador, "ingresar_personal"),
            (self.gerente, "ingresar_personal"),
        ]

        for usuario, ingreso in casos:
            with self.subTest(rol=usuario.rol):
                self.client.logout()

                usuario.is_active = False
                usuario.save(update_fields=["is_active"])

                datos = {
                    "username": usuario.username,
                    "password": self.CLAVE,
                }

                if usuario.rol == "cliente":
                    datos["tipo_cliente"] = usuario.tipo_cliente

                respuesta = self.client.post(
                    reverse("usuarios:" + ingreso),
                    datos,
                )

                self.assertContains(
                    respuesta,
                    "No pudimos iniciar sesión",
                    status_code=200,
                )
                self.assertNotIn(SESSION_KEY, self.client.session)

    def test_formularios_rechazan_roles_ajenos(self):
        casos = [
            (self.cliente, "ingresar_personal"),
            (self.trabajador, "ingresar"),
            (self.gerente, "ingresar"),
        ]

        for usuario, ingreso in casos:
            with self.subTest(rol=usuario.rol, ingreso=ingreso):
                self.client.logout()

                respuesta = self.client.post(
                    reverse("usuarios:" + ingreso),
                    {
                        "username": usuario.username,
                        "password": self.CLAVE,
                        "tipo_cliente": "particular",
                    },
                )

                self.assertContains(
                    respuesta,
                    "No pudimos iniciar sesión",
                    status_code=200,
                )
                self.assertNotIn(SESSION_KEY, self.client.session)

    def test_paneles_permiten_solo_el_rol_correspondiente(self):
        casos = [
            (self.cliente, "inicio_cliente"),
            (self.trabajador, "inicio_trabajador"),
            (self.gerente, "inicio_gerencia"),
        ]

        paneles = [
            "inicio_cliente",
            "inicio_trabajador",
            "inicio_gerencia",
        ]

        for usuario, panel_permitido in casos:
            self.client.force_login(usuario)

            for panel in paneles:
                with self.subTest(rol=usuario.rol, panel=panel):
                    respuesta = self.client.get(
                        reverse("usuarios:" + panel)
                    )

                    esperado = 200 if panel == panel_permitido else 403
                    self.assertEqual(respuesta.status_code, esperado)

    def test_salir_requiere_post_y_cierra_la_sesion(self):
        self.client.force_login(self.cliente)

        respuesta_get = self.client.get(reverse("usuarios:salir"))

        self.assertEqual(respuesta_get.status_code, 405)
        self.assertIn(SESSION_KEY, self.client.session)

        respuesta_post = self.client.post(reverse("usuarios:salir"))

        self.assertRedirects(
            respuesta_post,
            reverse("usuarios:ingresar"),
        )
        self.assertNotIn(SESSION_KEY, self.client.session)

class AvisoDatosPruebas(TestCase):
    """Pruebas del aviso obligatorio para clientes."""

    @classmethod
    def setUpTestData(cls):
        cls.usuario = Usuario.objects.create_user(
            username="12.345.678-5",
            email="aviso@ejemplo.cl",
            password="ClaveSegura123",
            first_name="Ana",
            last_name="Rojas",
            rol="cliente",
            tipo_cliente="particular",
            is_active=True,
            correo_verificado_en=timezone.now(),
        )

    def test_primer_ingreso_lleva_al_aviso(self):
        respuesta = self.client.post(
            reverse("usuarios:ingresar"),
            {
                "username": self.usuario.username,
                "password": "ClaveSegura123",
                "tipo_cliente": "particular",
            },
        )

        self.assertRedirects(
            respuesta,
            reverse("usuarios:datos_personales"),
        )

    def test_no_puede_saltar_el_aviso(self):
        self.client.force_login(self.usuario)

        respuesta = self.client.get(
            reverse("usuarios:inicio_cliente")
        )

        self.assertRedirects(
            respuesta,
            reverse("usuarios:datos_personales"),
        )

    def test_sin_casilla_no_guarda_confirmacion(self):
        self.client.force_login(self.usuario)

        respuesta = self.client.post(
            reverse("usuarios:datos_personales"),
            {"version_aviso": settings.VERSION_AVISO_DATOS},
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertIn(
            "toma_conocimiento",
            respuesta.context["formulario"].errors,
        )

        self.usuario.refresh_from_db()
        self.assertIsNone(self.usuario.datos_personales_leidos_en)
        self.assertEqual(self.usuario.datos_personales_version, "")

    def test_confirmar_guarda_fecha_version_y_permite_menu(self):
        self.client.force_login(self.usuario)

        respuesta = self.client.post(
            reverse("usuarios:datos_personales"),
            {
                "toma_conocimiento": "on",
                "version_aviso": settings.VERSION_AVISO_DATOS,
            },
        )

        self.assertRedirects(
            respuesta,
            reverse("usuarios:inicio_cliente"),
        )

        self.usuario.refresh_from_db()
        self.assertIsNotNone(self.usuario.datos_personales_leidos_en)
        self.assertEqual(
            self.usuario.datos_personales_version,
            settings.VERSION_AVISO_DATOS,
        )

        # Volver al aviso no vuelve a exigirlo ni cambia la fecha.
        fecha = self.usuario.datos_personales_leidos_en

        respuesta = self.client.get(
            reverse("usuarios:datos_personales")
        )

        self.assertRedirects(
            respuesta,
            reverse("usuarios:inicio_cliente"),
        )

        self.usuario.refresh_from_db()
        self.assertEqual(self.usuario.datos_personales_leidos_en, fecha)

    def test_version_nueva_vuelve_a_exigir_el_aviso(self):
        self.usuario.datos_personales_leidos_en = timezone.now()
        self.usuario.datos_personales_version = settings.VERSION_AVISO_DATOS
        self.usuario.save()

        self.client.force_login(self.usuario)

        nueva_version = settings.VERSION_AVISO_DATOS + "-nueva"

        with override_settings(VERSION_AVISO_DATOS=nueva_version):
            respuesta = self.client.get(
                reverse("usuarios:inicio_cliente")
            )

            self.assertRedirects(
                respuesta,
                reverse("usuarios:datos_personales"),
            )

            # Una pestaña con el formulario antiguo no puede confirmar.
            respuesta = self.client.post(
                reverse("usuarios:datos_personales"),
                {
                    "toma_conocimiento": "on",
                    "version_aviso": self.usuario.datos_personales_version,
                },
            )

            self.assertEqual(respuesta.status_code, 200)
            self.assertIn(
                "version_aviso",
                respuesta.context["formulario"].errors,
            )

            self.usuario.refresh_from_db()
            self.assertNotEqual(
                self.usuario.datos_personales_version,
                nueva_version,
            )

    def test_personal_no_puede_confirmar_aviso_de_cliente(self):
        self.usuario.rol = "trabajador"
        self.usuario.save(update_fields=["rol"])
        self.client.force_login(self.usuario)

        ruta = reverse("usuarios:datos_personales")

        self.assertEqual(self.client.get(ruta).status_code, 403)
        self.assertEqual(
            self.client.post(
                ruta,
                {
                    "toma_conocimiento": "on",
                    "version_aviso": settings.VERSION_AVISO_DATOS,
                },
            ).status_code,
            403,
        )

@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
)
class VerificacionCorreoPruebas(TestCase):
    """Pruebas de integración sin conectarse a Gmail ni enviar correos reales.

    TestCase aísla los datos de cada prueba. Su transacción especial permite
    utilizar el atomic(durable=True) del servicio. Estas pruebas secuenciales
    no sustituyen una prueba de concurrencia con MariaDB.
    """

    CLAVE = "ClaveSegura123"
    CODIGO = "042817"

    @classmethod
    def setUpTestData(cls):
        cls.usuario = Usuario.objects.create_user(
            username="12.345.678-5",
            email="verificacion@example.com",
            password=cls.CLAVE,
            first_name="Ana",
            last_name="Rojas",
            rol="cliente",
            tipo_cliente="particular",
            is_active=True,
        )

    def crear_codigo(self, **cambios):
        """Prepara un código sin depender del envío ni del azar."""
        datos = {
            "usuario": self.usuario,
            "proposito": PROPOSITO_VERIFICAR,
            "correo_destino": self.usuario.email,
            "codigo_hash": make_password(self.CODIGO),
            "expira_en": timezone.now() + timedelta(minutes=5),
        }
        datos.update(cambios)
        return CodigoVerificacion.objects.create(**datos)

    def preparar_sesion_pendiente(self):
        sesion = self.client.session
        sesion["usuario_por_verificar_id"] = self.usuario.pk
        sesion.save()

    def test_verificacion_sin_cuenta_pendiente_redirige(self):
        respuesta = self.client.get(reverse("usuarios:verificar_correo"))
        self.assertRedirects(respuesta, reverse("usuarios:ingresar"))
        self.assertNotIn(SESSION_KEY, self.client.session)

    def test_login_pendiente_no_abre_sesion_normal(self):
        respuesta = self.client.post(
            reverse("usuarios:ingresar"),
            {
                "username": self.usuario.username,
                "password": self.CLAVE,
                "tipo_cliente": "particular",
            },
        )
        self.assertRedirects(respuesta, reverse("usuarios:verificar_correo"))
        self.assertNotIn(SESSION_KEY, self.client.session)
        self.assertEqual(
            self.client.session["usuario_por_verificar_id"], self.usuario.pk
        )
        self.assertEqual(len(mail.outbox), 0)

    def test_sesion_antigua_no_salta_verificacion(self):
        # force_login simula una sesión abierta antes de agregar este requisito.
        self.client.force_login(self.usuario)
        for nombre in ("inicio_cliente", "datos_personales"):
            with self.subTest(pagina=nombre):
                respuesta = self.client.get(reverse("usuarios:" + nombre))
                self.assertRedirects(
                    respuesta, reverse("usuarios:verificar_correo")
                )

    def test_registro_envia_codigo_y_deja_cuenta_pendiente(self):
        with patch("apps.usuarios.servicios.secrets.randbelow", return_value=42817):
            respuesta = self.client.post(
                reverse("usuarios:registro"),
                {
                    "first_name": "Carlos",
                    "last_name": "Soto",
                    "username": "33.333.333-3",
                    "email": "registro@example.com",
                    "telefono": "+56912345678",
                    "domicilio": "Calle de prueba 123",
                    "tipo_cliente": "particular",
                    "codigo_convenio": "",
                    "password1": "RegistroSeguro2026!",
                    "password2": "RegistroSeguro2026!",
                    "toma_conocimiento": "on",
                },
            )
        self.assertRedirects(respuesta, reverse("usuarios:verificar_correo"))
        usuario = Usuario.objects.get(email="registro@example.com")
        self.assertIsNone(usuario.correo_verificado_en)
        self.assertTrue(usuario.check_password("RegistroSeguro2026!"))
        self.assertNotIn(SESSION_KEY, self.client.session)
        self.assertEqual(
            self.client.session["usuario_por_verificar_id"], usuario.pk
        )
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [usuario.email])
        self.assertIn(self.CODIGO, mail.outbox[0].body)
        registro = CodigoVerificacion.objects.get(usuario=usuario)
        self.assertNotEqual(registro.codigo_hash, self.CODIGO)
        self.assertTrue(check_password(self.CODIGO, registro.codigo_hash))

    def test_registro_guarda_la_toma_de_conocimiento_de_la_ley(self):
        """Ley N° 21.719: se acepta en el registro y no se vuelve a pedir al primer ingreso."""
        datos = {"first_name": "Carlos", "last_name": "Soto", "username": "33.333.333-3",
                 "email": "ley@example.com", "telefono": "+56912345678", "domicilio": "Calle 1",
                 "tipo_cliente": "particular", "codigo_convenio": "",
                 "password1": "RegistroSeguro2026!", "password2": "RegistroSeguro2026!"}
        # Sin marcar la casilla no se crea la cuenta
        respuesta = self.client.post(reverse("usuarios:registro"), datos)
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn("toma_conocimiento", respuesta.context["formulario"].errors)
        self.assertFalse(Usuario.objects.filter(email="ley@example.com").exists())
        # Marcándola queda guardada la fecha y la versión vigente
        self.client.post(reverse("usuarios:registro"), {**datos, "toma_conocimiento": "on"})
        usuario = Usuario.objects.get(email="ley@example.com")
        self.assertIsNotNone(usuario.datos_personales_leidos_en)
        self.assertEqual(usuario.datos_personales_version, settings.VERSION_AVISO_DATOS)
        self.assertFalse(usuario.necesita_aviso_datos())

    def test_codigo_correcto_verifica_sin_iniciar_sesion(self):
        registro = self.crear_codigo()
        self.preparar_sesion_pendiente()
        respuesta = self.client.post(
            reverse("usuarios:verificar_correo"),
            {"accion": "verificar", "codigo": self.CODIGO},
        )
        self.assertRedirects(respuesta, reverse("usuarios:ingresar"))
        self.usuario.refresh_from_db()
        registro.refresh_from_db()
        self.assertIsNotNone(self.usuario.correo_verificado_en)
        self.assertIsNotNone(registro.usado_en)
        self.assertEqual(registro.intentos_fallidos, 0)
        self.assertNotIn(SESSION_KEY, self.client.session)
        self.assertNotIn("usuario_por_verificar_id", self.client.session)

        # El siguiente ingreso ya puede continuar al aviso de datos.
        respuesta = self.client.post(
            reverse("usuarios:ingresar"),
            {
                "username": self.usuario.username,
                "password": self.CLAVE,
                "tipo_cliente": "particular",
            },
        )
        self.assertRedirects(respuesta, reverse("usuarios:datos_personales"))
        self.assertEqual(self.client.session[SESSION_KEY], str(self.usuario.pk))

    def test_al_verificar_pasan_a_la_cuenta_los_pedidos_de_invitado(self):
        """HU32: mismo RUT y mismo correo pasan; con otro correo no (el RUT del invitado no se comprueba)."""
        import tempfile
        from datetime import date
        from django.test import override_settings
        from django.core.files.uploadedfile import SimpleUploadedFile
        from apps.pedidos.models import Pedido
        from apps.recetas.models import ClienteInvitado, Receta

        ahora = timezone.now()
        datos = {"nombres": "Ana", "apellidos": "Rojas", "rut": "12345678-5", "telefono": "912345678",
                 "correo_verificado_en": ahora, "datos_personales_version": "1", "datos_personales_leidos_en": ahora}
        mio = ClienteInvitado.objects.create(correo="VERIFICACION@example.com", **datos)
        ajeno = ClienteInvitado.objects.create(correo="otra@example.com", **datos)
        pedido = {"tipo_cliente": "invitado", "cristal": "monofocal", "plazo": "1 día hábil", "total": 1000,
                  "metodo_firma": "dibujo"}
        Pedido.objects.create(invitado=mio, **pedido)
        Pedido.objects.create(invitado=ajeno, **pedido)
        carpeta = tempfile.TemporaryDirectory()          # el archivo de la receta no queda en multimedia/
        self.addCleanup(carpeta.cleanup)
        with override_settings(MEDIA_ROOT=carpeta.name):
            Receta.objects.create(invitado=mio, archivo=SimpleUploadedFile("r.pdf", b"x"), fecha_emision=date.today())

        self.crear_codigo()
        self.preparar_sesion_pendiente()
        self.client.post(reverse("usuarios:verificar_correo"), {"accion": "verificar", "codigo": self.CODIGO})

        self.assertEqual(Pedido.objects.get(cliente=self.usuario).invitado, None)
        self.assertEqual(Pedido.objects.filter(invitado=ajeno).count(), 1)
        self.assertTrue(Receta.objects.filter(titular=self.usuario, invitado=None).exists())

    def test_codigo_usado_no_puede_reutilizarse(self):
        registro = self.crear_codigo(usado_en=timezone.now())
        # El usuario permanece pendiente para probar la condición del código,
        # sin que el rechazo dependa de que ya tenga el correo verificado.
        correcto, _ = comprobar_codigo_verificacion(self.usuario.pk, self.CODIGO)
        self.assertFalse(correcto)
        self.usuario.refresh_from_db()
        self.assertIsNone(self.usuario.correo_verificado_en)
        registro.refresh_from_db()
        self.assertEqual(registro.intentos_fallidos, 0)

    def test_codigo_vencido_no_verifica(self):
        registro = self.crear_codigo(
            expira_en=timezone.now() - timedelta(seconds=1)
        )
        correcto, _ = comprobar_codigo_verificacion(self.usuario.pk, self.CODIGO)
        self.assertFalse(correcto)
        self.usuario.refresh_from_db()
        registro.refresh_from_db()
        self.assertIsNone(self.usuario.correo_verificado_en)
        self.assertIsNone(registro.usado_en)

    def test_tres_fallos_invalidan_incluso_el_codigo_correcto(self):
        registro = self.crear_codigo()
        for intento in range(1, MAX_INTENTOS + 1):
            correcto, _ = comprobar_codigo_verificacion(self.usuario.pk, "999999")
            self.assertFalse(correcto)
            registro.refresh_from_db()
            self.assertEqual(registro.intentos_fallidos, intento)
        self.assertIsNotNone(registro.invalidado_en)
        correcto, _ = comprobar_codigo_verificacion(self.usuario.pk, self.CODIGO)
        self.assertFalse(correcto)
        self.usuario.refresh_from_db()
        self.assertIsNone(self.usuario.correo_verificado_en)

    def test_formato_invalido_muestra_error(self):
        self.crear_codigo()
        self.preparar_sesion_pendiente()
        for codigo in ("", "123", "1234567", "12AB56", "１２３４５６"):
            with self.subTest(codigo=codigo):
                respuesta = self.client.post(
                    reverse("usuarios:verificar_correo"),
                    {"accion": "verificar", "codigo": codigo},
                )
                self.assertEqual(respuesta.status_code, 200)
                self.assertIn("codigo", respuesta.context["formulario"].errors)
        self.usuario.refresh_from_db()
        self.assertIsNone(self.usuario.correo_verificado_en)

    def test_post_directo_no_salta_espera_reenvio(self):
        registro = self.crear_codigo()
        self.preparar_sesion_pendiente()
        respuesta = self.client.post(
            reverse("usuarios:verificar_correo"), {"accion": "reenviar"}
        )
        self.assertEqual(respuesta.status_code, 200)
        self.assertTrue(respuesta.context["aviso"])
        self.assertEqual(CodigoVerificacion.objects.count(), 1)
        self.assertEqual(len(mail.outbox), 0)
        registro.refresh_from_db()
        self.assertIsNone(registro.invalidado_en)

    def test_reenvio_invalida_anterior_y_acepta_solo_nuevo(self):
        anterior = self.crear_codigo()
        CodigoVerificacion.objects.filter(pk=anterior.pk).update(
            creado_en=timezone.now() - timedelta(
                seconds=ESPERA_REENVIO_SEGUNDOS + 1
            )
        )
        self.preparar_sesion_pendiente()
        with patch("apps.usuarios.servicios.secrets.randbelow", return_value=654321):
            respuesta = self.client.post(
                reverse("usuarios:verificar_correo"), {"accion": "reenviar"}
            )
        self.assertRedirects(respuesta, reverse("usuarios:verificar_correo"))
        anterior.refresh_from_db()
        self.assertIsNotNone(anterior.invalidado_en)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("654321", mail.outbox[0].body)
        correcto, _ = comprobar_codigo_verificacion(self.usuario.pk, self.CODIGO)
        self.assertFalse(correcto)
        correcto, _ = comprobar_codigo_verificacion(self.usuario.pk, "654321")
        self.assertTrue(correcto)

    def test_limite_horario_bloquea_solicitud_adicional(self):
        ahora = timezone.now()
        for numero in range(MAX_ENVIOS_POR_HORA):
            registro = self.crear_codigo(invalidado_en=ahora)
            CodigoVerificacion.objects.filter(pk=registro.pk).update(
                creado_en=ahora - timedelta(minutes=numero + 2)
            )
        enviado, _ = enviar_codigo_verificacion(self.usuario.pk)
        self.assertFalse(enviado)
        self.assertEqual(len(mail.outbox), 0)
        self.assertEqual(CodigoVerificacion.objects.count(), MAX_ENVIOS_POR_HORA)

    def test_fallo_smtp_invalida_codigo_y_conserva_cuenta(self):
        with patch(
            "apps.usuarios.servicios.send_mail",
            side_effect=SMTPException("Fallo simulado"),
        ):
            enviado, _ = enviar_codigo_verificacion(self.usuario.pk)
        self.assertFalse(enviado)
        registro = CodigoVerificacion.objects.get(usuario=self.usuario)
        self.assertIsNotNone(registro.invalidado_en)
        self.usuario.refresh_from_db()
        self.assertIsNone(self.usuario.correo_verificado_en)
        self.assertTrue(self.usuario.is_active)
        # Un fallo de envío también cuenta para limitar los reintentos.
        enviado, _ = enviar_codigo_verificacion(self.usuario.pk)
        self.assertFalse(enviado)
        self.assertEqual(CodigoVerificacion.objects.count(), 1)
        self.assertEqual(len(mail.outbox), 0)

    def test_cuenta_inactiva_no_se_verifica_ni_reactiva(self):
        registro = self.crear_codigo()
        self.usuario.is_active = False
        self.usuario.save(update_fields=["is_active"])
        correcto, _ = comprobar_codigo_verificacion(self.usuario.pk, self.CODIGO)
        enviado, _ = enviar_codigo_verificacion(self.usuario.pk)
        self.assertFalse(correcto)
        self.assertFalse(enviado)
        self.usuario.refresh_from_db()
        registro.refresh_from_db()
        self.assertFalse(self.usuario.is_active)
        self.assertIsNone(self.usuario.correo_verificado_en)
        self.assertIsNone(registro.usado_en)
        self.assertEqual(len(mail.outbox), 0)

    def test_codigo_para_correo_anterior_no_verifica_el_nuevo(self):
        registro = self.crear_codigo()
        self.usuario.email = "nuevo@example.com"
        self.usuario.save(update_fields=["email"])
        correcto, _ = comprobar_codigo_verificacion(self.usuario.pk, self.CODIGO)
        self.assertFalse(correcto)
        registro.refresh_from_db()
        self.usuario.refresh_from_db()
        self.assertIsNotNone(registro.invalidado_en)
        self.assertIsNone(self.usuario.correo_verificado_en)

    def test_codigo_de_recuperacion_no_verifica_correo(self):
        registro = self.crear_codigo(proposito="recuperar_contrasena")
        correcto, _ = comprobar_codigo_verificacion(self.usuario.pk, self.CODIGO)
        self.assertFalse(correcto)
        self.usuario.refresh_from_db()
        registro.refresh_from_db()
        self.assertIsNone(self.usuario.correo_verificado_en)
        self.assertIsNone(registro.usado_en)

    def test_id_en_post_no_cambia_la_cuenta_de_la_sesion(self):
        otro = Usuario.objects.create_user(
            username="44.444.444-4",
            email="otra-cuenta@example.com",
            password=self.CLAVE,
            rol="cliente",
            tipo_cliente="particular",
        )
        self.crear_codigo(usuario=otro, correo_destino=otro.email)
        self.preparar_sesion_pendiente()
        respuesta = self.client.post(
            reverse("usuarios:verificar_correo"),
            {
                "accion": "verificar",
                "codigo": self.CODIGO,
                "usuario_id": otro.pk,
            },
        )
        self.assertEqual(respuesta.status_code, 200)
        self.assertTrue(respuesta.context["formulario"].errors)
        self.usuario.refresh_from_db()
        otro.refresh_from_db()
        self.assertIsNone(self.usuario.correo_verificado_en)
        self.assertIsNone(otro.correo_verificado_en)
        self.assertNotIn(SESSION_KEY, self.client.session)

    def test_recargar_no_reinicia_tiempos(self):
        ahora = timezone.now()
        registro = self.crear_codigo(expira_en=ahora + timedelta(seconds=120))
        CodigoVerificacion.objects.filter(pk=registro.pk).update(
            creado_en=ahora - timedelta(seconds=30)
        )
        self.preparar_sesion_pendiente()
        for _ in range(2):
            respuesta = self.client.get(reverse("usuarios:verificar_correo"))
            self.assertEqual(respuesta.status_code, 200)
            self.assertGreater(respuesta.context["segundos_restantes"], 0)
            self.assertLessEqual(respuesta.context["segundos_restantes"], 120)
            self.assertGreaterEqual(respuesta.context["segundos_reenvio"], 0)
            self.assertLessEqual(respuesta.context["segundos_reenvio"], 30)
        self.assertEqual(len(mail.outbox), 0)
        self.assertEqual(CodigoVerificacion.objects.count(), 1)


# =============================================================================
# REGISTRO DE EMPRESA SIN CONVENIO (DatosEmpresa)
# Datos de la empresa para la factura + datos del encargado.
# =============================================================================
@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class RegistroEmpresaPruebas(TestCase):
    def datos(self, **cambios):
        """Un registro de empresa válido; cambios reemplaza algunos campos."""
        datos = {
            "tipo_cliente": "empresa",
            "empresa_rut": "76.086.428-5",
            "empresa_razon_social": "Constructora Andes SpA",
            "empresa_giro": "Construcción",
            "empresa_direccion": "Av. Balmaceda 3240, Calama",
            "empresa_cargo": "Prevencionista de riesgos",
            "first_name": "Paula",
            "last_name": "Rojas",
            "username": "15.234.678-6",
            "email": "paula@andes.cl",
            "telefono": "+56912345678",
            "domicilio": "Calle de prueba 123",
            "codigo_convenio": "",
            "password1": "RegistroSeguro2026!",
            "password2": "RegistroSeguro2026!",
            "toma_conocimiento": "on",
        }
        datos.update(cambios)
        return datos

    def registrar(self, **cambios):
        return self.client.post(reverse("usuarios:registro"), self.datos(**cambios))

    def test_crea_cuenta_de_la_empresa_con_su_rut(self):
        # La cuenta entra con el RUT de la empresa; el del encargado queda en DatosEmpresa
        self.assertRedirects(self.registrar(), reverse("usuarios:verificar_correo"))
        cuenta = Usuario.objects.get(username="76.086.428-5")
        self.assertEqual(cuenta.tipo_cliente, "empresa")
        self.assertEqual(cuenta.datos_empresa.razon_social, "Constructora Andes SpA")
        self.assertEqual(cuenta.datos_empresa.cargo, "Prevencionista de riesgos")
        self.assertEqual(cuenta.datos_empresa.encargado_rut, "15.234.678-6")
        self.assertEqual(cuenta.rut_persona(), "15.234.678-6")

    def test_el_encargado_tambien_tiene_su_cuenta_particular(self):
        self.registrar()
        self.client.logout()
        r = self.registrar(tipo_cliente="particular", email="paula@correo.cl")
        self.assertRedirects(r, reverse("usuarios:verificar_correo"), fetch_redirect_response=False)
        self.assertEqual(Usuario.objects.get(username="15.234.678-6").tipo_cliente, "particular")

    def test_empresa_repetida_avisa_bajo_el_rut_de_la_empresa(self):
        self.registrar()
        self.client.logout()
        r = self.registrar(username="11.111.111-1", email="otro@andes.cl")
        self.assertEqual(r.status_code, 200)
        self.assertIn("Esta empresa ya tiene cuenta", str(r.context["formulario"].errors["empresa_rut"]))
        self.assertNotIn("username", r.context["formulario"].errors)
        self.assertEqual(Usuario.objects.count(), 1)

    def test_rut_de_empresa_queda_formateado(self):
        self.registrar(empresa_rut="760864285")
        self.assertEqual(DatosEmpresa.objects.get().rut, "76.086.428-5")

    def test_faltan_datos_de_empresa(self):
        respuesta = self.registrar(empresa_razon_social="", empresa_giro="")
        self.assertContains(respuesta, "Ingresa la razón social.")
        self.assertContains(respuesta, "Ingresa el giro de la empresa.")
        self.assertFalse(Usuario.objects.exists())

    def test_rut_de_empresa_invalido(self):
        self.assertEqual(self.registrar(empresa_rut="76.086.428-1").status_code, 200)
        self.assertFalse(Usuario.objects.exists())
        self.assertFalse(DatosEmpresa.objects.exists())

    def test_particular_ignora_datos_de_empresa(self):
        # Aunque lleguen datos de empresa, un particular no los guarda
        self.assertRedirects(self.registrar(tipo_cliente="particular"), reverse("usuarios:verificar_correo"))
        self.assertTrue(Usuario.objects.filter(username="15.234.678-6").exists())
        self.assertFalse(DatosEmpresa.objects.exists())
