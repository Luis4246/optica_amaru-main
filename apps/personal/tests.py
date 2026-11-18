"""Pruebas del módulo personal."""

from django.contrib.admin.models import ADDITION, CHANGE, LogEntry
from django.contrib.auth import authenticate
from django.test import TestCase
from django.urls import reverse

from apps.usuarios.models import Usuario

CLAVE = "ClaveSegura123"


def crear_cuenta(rut, rol="trabajador", **datos):
    """Cuenta de prueba; el correo se arma con el RUT para que no se repita."""
    return Usuario.objects.create_user(username=rut, email=f"{rut}@ejemplo.cl", password=CLAVE, rol=rol, **datos)


class PermisosPruebas(TestCase):
    """Solo la gerente administra las cuentas."""

    def setUp(self):
        self.cuenta = crear_cuenta("22.222.222-2")
        self.rutas = [
            reverse("personal:listado"),
            reverse("personal:nueva"),
            reverse("personal:editar", args=[self.cuenta.pk]),
        ]

    def test_sin_sesion_no_entra(self):
        for url in self.rutas:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 302)

    def test_solo_la_gerente_entra(self):
        for rol, rut, esperado in [("cliente", "33.333.333-3", 302), ("gerente", "11.111.111-1", 200)]:
            self.client.force_login(crear_cuenta(rut, rol))
            for url in self.rutas:
                with self.subTest(rol=rol, url=url):
                    self.assertEqual(self.client.get(url).status_code, esperado)

    def test_trabajador_no_entra_ni_cambia_el_estado(self):
        self.client.force_login(self.cuenta)
        otra = crear_cuenta("44.444.444-4")
        self.assertEqual(self.client.get(self.rutas[0]).status_code, 302)
        self.client.post(reverse("personal:estado", args=[otra.pk]))
        otra.refresh_from_db()
        self.assertTrue(otra.is_active)


class CuentasPruebas(TestCase):
    """Base con la gerente que inició sesión."""

    def setUp(self):
        self.gerente = crear_cuenta("11.111.111-1", "gerente", first_name="Ana")
        self.client.force_login(self.gerente)
        self.trabajador = crear_cuenta("22.222.222-2", first_name="Carlos", last_name="Rojas")

    def registro_de(self, cuenta):
        """Último cambio registrado para la cuenta."""
        return LogEntry.objects.filter(object_id=cuenta.pk).latest("action_time")


class ListadoPruebas(CuentasPruebas):
    """Listado y filtros (HU23)."""

    def setUp(self):
        super().setUp()
        crear_cuenta("33.333.333-3", "cliente")
        crear_cuenta("44.444.444-4", is_active=False)

    def ruts(self, **filtros):
        """RUT de las cuentas que muestra el listado con los filtros indicados."""
        respuesta = self.client.get(reverse("personal:listado"), filtros)
        return sorted(cuenta.username for cuenta in respuesta.context["cuentas"])

    def test_no_muestra_clientes(self):
        self.assertEqual(self.ruts(), ["11.111.111-1", "22.222.222-2", "44.444.444-4"])

    def test_filtra_por_rol(self):
        self.assertEqual(self.ruts(rol="gerente"), ["11.111.111-1"])
        self.assertEqual(self.ruts(rol="cliente"), [])

    def test_filtra_por_estado(self):
        self.assertEqual(self.ruts(estado="inactiva"), ["44.444.444-4"])
        self.assertEqual(self.ruts(estado="activa"), ["11.111.111-1", "22.222.222-2"])

    def test_filtros_combinados(self):
        self.assertEqual(self.ruts(rol="trabajador", estado="activa"), ["22.222.222-2"])


class CrearPruebas(CuentasPruebas):
    """Crear cuentas (HU20)."""

    def datos(self, **cambios):
        """Datos válidos del formulario."""
        datos = {
            "username": "12345678-5",
            "first_name": "Marta",
            "last_name": "Soto",
            "email": "marta@ejemplo.cl",
            "telefono": "+56912345678",
            "rol": "trabajador",
            "password1": CLAVE,
            "password2": CLAVE,
        }
        datos.update(cambios)
        return datos

    def crear(self, **cambios):
        return self.client.post(reverse("personal:nueva"), self.datos(**cambios))

    def assertRechaza(self, campo, **cambios):
        """El formulario marca el error en el campo y no guarda la cuenta."""
        total = Usuario.objects.count()
        respuesta = self.crear(**cambios)
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn(campo, respuesta.context["form"].errors)
        self.assertEqual(Usuario.objects.count(), total)

    def test_crear_y_entrar_de_inmediato(self):
        self.assertRedirects(self.crear(), reverse("personal:listado"))
        cuenta = Usuario.objects.get(email="marta@ejemplo.cl")
        self.assertEqual((cuenta.username, cuenta.rol, cuenta.is_active), ("12.345.678-5", "trabajador", True))
        self.assertEqual(authenticate(username="12.345.678-5", password=CLAVE), cuenta)

    def test_registra_quien_la_creo(self):
        self.crear()
        registro = self.registro_de(Usuario.objects.get(email="marta@ejemplo.cl"))
        self.assertEqual((registro.user, registro.action_flag), (self.gerente, ADDITION))
        self.assertNotIn(CLAVE, registro.change_message)

    def test_correo_repetido(self):
        self.assertRechaza("email", email=self.trabajador.email)

    def test_rut_repetido_aunque_venga_sin_formato(self):
        self.assertRechaza("username", username="222222222")

    def test_rut_invalido(self):
        self.assertRechaza("username", username="12.345.678-9")

    def test_no_crea_clientes(self):
        self.assertRechaza("rol", rol="cliente")

    def test_contrasenas_distintas(self):
        self.assertRechaza("password2", password2="OtraClave456")

    def test_contrasena_debil(self):
        self.assertRechaza("password2", password1="12345678", password2="12345678")


class EditarPruebas(CuentasPruebas):
    """Modificar cuentas (HU21)."""

    def editar(self, cuenta, **cambios):
        datos = {
            "first_name": cuenta.first_name or "Nombre",
            "last_name": cuenta.last_name or "Apellido",
            "email": cuenta.email,
            "telefono": cuenta.telefono,
            "rol": cuenta.rol,
        }
        datos.update(cambios)
        return self.client.post(reverse("personal:editar", args=[cuenta.pk]), datos)

    def test_cambia_datos_y_rol(self):
        self.assertRedirects(self.editar(self.trabajador, telefono="+56987654321", rol="gerente"), reverse("personal:listado"))
        self.trabajador.refresh_from_db()
        self.assertEqual((self.trabajador.telefono, self.trabajador.rol), ("+56987654321", "gerente"))

    def test_registra_quien_y_que_cambio(self):
        self.editar(self.trabajador, rol="gerente")
        registro = self.registro_de(self.trabajador)
        self.assertEqual((registro.user, registro.action_flag), (self.gerente, CHANGE))
        self.assertIn("rol", registro.change_message)
        self.assertIsNotNone(registro.action_time)

    def test_sin_cambios_no_registra(self):
        self.editar(self.trabajador)
        self.assertFalse(LogEntry.objects.filter(object_id=self.trabajador.pk).exists())

    def test_cambio_de_rol_aplica_de_inmediato(self):
        otra_gerente = crear_cuenta("44.444.444-4", "gerente")
        sesion = self.client_class()
        sesion.force_login(otra_gerente)
        self.assertEqual(sesion.get(reverse("personal:listado")).status_code, 200)

        self.editar(otra_gerente, rol="trabajador")
        self.assertEqual(sesion.get(reverse("personal:listado")).status_code, 302)

    def test_no_cambia_rut_ni_contrasena(self):
        self.editar(self.trabajador, username="12.345.678-5", password1="OtraClave456", password2="OtraClave456")
        self.trabajador.refresh_from_db()
        self.assertEqual(self.trabajador.username, "22.222.222-2")
        self.assertTrue(self.trabajador.check_password(CLAVE))

    def test_correo_de_otra_cuenta(self):
        respuesta = self.editar(self.trabajador, email=self.gerente.email)
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn("email", respuesta.context["form"].errors)

    def test_no_edita_clientes(self):
        cliente = crear_cuenta("33.333.333-3", "cliente")
        self.assertEqual(self.client.get(reverse("personal:editar", args=[cliente.pk])).status_code, 404)
        self.assertEqual(self.editar(cliente, rol="gerente").status_code, 404)
        cliente.refresh_from_db()
        self.assertEqual(cliente.rol, "cliente")

    def test_no_convierte_en_cliente(self):
        self.assertIn("rol", self.editar(self.trabajador, rol="cliente").context["form"].errors)

    def test_la_gerente_no_cambia_su_propio_rol(self):
        self.editar(self.gerente, rol="trabajador", telefono="+56911111111")
        self.gerente.refresh_from_db()
        self.assertEqual((self.gerente.rol, self.gerente.telefono), ("gerente", "+56911111111"))

    def test_rol_del_superusuario_no_se_cambia(self):
        superusuario = Usuario.objects.create_superuser(username="44.444.444-4", email="s@ejemplo.cl", password=CLAVE)
        self.assertTrue(self.client.get(reverse("personal:editar", args=[superusuario.pk])).context["form"].fields["rol"].disabled)
        self.editar(superusuario, rol="trabajador")
        superusuario.refresh_from_db()
        self.assertEqual(superusuario.rol, "gerente")

    def test_cuenta_inexistente(self):
        self.assertEqual(self.client.get(reverse("personal:editar", args=[99999])).status_code, 404)


class EstadoPruebas(CuentasPruebas):
    """Desactivar y reactivar cuentas (HU22)."""

    def cambiar(self, cuenta):
        return self.client.post(reverse("personal:estado", args=[cuenta.pk]))

    def test_desactivar_y_reactivar(self):
        self.assertRedirects(self.cambiar(self.trabajador), reverse("personal:listado"))
        self.trabajador.refresh_from_db()
        self.assertFalse(self.trabajador.is_active)
        self.assertEqual(self.registro_de(self.trabajador).user, self.gerente)
        self.assertIsNone(authenticate(username=self.trabajador.username, password=CLAVE))

        self.cambiar(self.trabajador)
        self.trabajador.refresh_from_db()
        self.assertTrue(self.trabajador.is_active)
        self.assertEqual(authenticate(username=self.trabajador.username, password=CLAVE), self.trabajador)

    def test_desactivar_corta_la_sesion_abierta(self):
        otra_gerente = crear_cuenta("44.444.444-4", "gerente")
        sesion = self.client_class()
        sesion.force_login(otra_gerente)
        self.assertEqual(sesion.get(reverse("personal:listado")).status_code, 200)

        self.cambiar(otra_gerente)
        self.assertEqual(sesion.get(reverse("personal:listado")).status_code, 302)

    def test_no_se_desactiva_a_si_misma(self):
        self.cambiar(self.gerente)
        self.gerente.refresh_from_db()
        self.assertTrue(self.gerente.is_active)

    def test_no_desactiva_clientes(self):
        cliente = crear_cuenta("33.333.333-3", "cliente")
        self.assertEqual(self.cambiar(cliente).status_code, 404)
        cliente.refresh_from_db()
        self.assertTrue(cliente.is_active)

    def test_no_cambia_por_get(self):
        respuesta = self.client.get(reverse("personal:estado", args=[self.trabajador.pk]))
        self.assertEqual(respuesta.status_code, 405)



class CambiarContrasenaPruebas(CuentasPruebas):
    """Al editar una cuenta, la gerente puede cambiar su contraseña (HU42)."""

    NUEVA = "OtraClave2026!"

    def editar(self, cuenta, clave="", repetida=None, **cambios):
        datos = {
            "first_name": cuenta.first_name or "Nombre",
            "last_name": cuenta.last_name or "Apellido",
            "email": cuenta.email,
            "telefono": cuenta.telefono,
            "rol": cuenta.rol,
            "clave-new_password1": clave,
            "clave-new_password2": clave if repetida is None else repetida,
        }
        datos.update(cambios)
        return self.client.post(reverse("personal:editar", args=[cuenta.pk]), datos)

    def test_editar_muestra_cambiar_contrasena(self):
        respuesta = self.client.get(reverse("personal:editar", args=[self.trabajador.pk]))
        self.assertContains(respuesta, "Cambiar contraseña")
        self.assertContains(respuesta, 'name="clave-new_password1"')

    def test_crear_no_muestra_cambiar_contrasena(self):
        self.assertNotContains(self.client.get(reverse("personal:nueva")), "Cambiar contraseña")

    def test_sin_escribir_no_cambia_la_contrasena(self):
        self.assertRedirects(self.editar(self.trabajador, telefono="+56987654321"), reverse("personal:listado"))
        self.assertEqual(authenticate(username=self.trabajador.username, password=CLAVE), self.trabajador)

    def test_cambia_la_contrasena(self):
        self.assertRedirects(self.editar(self.trabajador, self.NUEVA), reverse("personal:listado"))
        self.assertIsNone(authenticate(username=self.trabajador.username, password=CLAVE))
        self.assertEqual(authenticate(username=self.trabajador.username, password=self.NUEVA), self.trabajador)

    def test_registra_el_cambio_sin_la_contrasena(self):
        self.editar(self.trabajador, self.NUEVA)
        registro = self.registro_de(self.trabajador)
        self.assertEqual((registro.action_flag, registro.user), (CHANGE, self.gerente))
        self.assertIn("contraseña", registro.change_message)
        self.assertNotIn(self.NUEVA, registro.change_message)

    def test_contrasenas_distintas(self):
        respuesta = self.editar(self.trabajador, self.NUEVA, "NoCoincide2026!")
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn("new_password2", respuesta.context["form_clave"].errors)
        self.assertContains(respuesta, 'class="cambiar-clave" open')
        self.assertEqual(authenticate(username=self.trabajador.username, password=CLAVE), self.trabajador)

    def test_contrasena_debil(self):
        for debil in ["123", "12345678", "password"]:
            with self.subTest(clave=debil):
                respuesta = self.editar(self.trabajador, debil)
                self.assertEqual(respuesta.status_code, 200)
                self.assertIn("new_password2", respuesta.context["form_clave"].errors)

    def test_con_error_en_la_contrasena_no_guarda_los_datos(self):
        self.editar(self.trabajador, "123", telefono="+56911112222")
        self.trabajador.refresh_from_db()
        self.assertNotEqual(self.trabajador.telefono, "+56911112222")

    def test_cierra_la_sesion_abierta_del_trabajador(self):
        sesion = self.client_class()
        sesion.force_login(self.trabajador)
        self.assertEqual(sesion.get(reverse("usuarios:inicio_trabajador")).status_code, 200)

        self.editar(self.trabajador, self.NUEVA)
        self.assertEqual(sesion.get(reverse("usuarios:inicio_trabajador")).status_code, 302)

    def test_la_gerente_cambia_la_suya_sin_salir(self):
        self.editar(self.gerente, self.NUEVA)
        self.assertEqual(self.client.get(reverse("personal:listado")).status_code, 200)
        self.assertEqual(authenticate(username=self.gerente.username, password=self.NUEVA), self.gerente)
