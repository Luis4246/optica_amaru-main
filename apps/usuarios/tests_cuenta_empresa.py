"""Empresa sin convenio: la cuenta es de la empresa y entra con su RUT."""

from django.conf import settings
from django.core import mail
from django.test import Client, RequestFactory, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.pedidos.views_empresa import leer_factura

from .models import CodigoVerificacion, DatosEmpresa, Usuario


class CuentaDeEmpresa(TestCase):
    def setUp(self):
        self.cuenta = Usuario.objects.create_user(
            username="76.086.428-5", password="Empresa2026!", rol="cliente", tipo_cliente="empresa",
            first_name="Paula", last_name="Rojas", email="compras@andes.cl", telefono="912345678",
            correo_verificado_en=timezone.now(), datos_personales_leidos_en=timezone.now(),
            datos_personales_version=settings.VERSION_AVISO_DATOS)
        self.empresa = DatosEmpresa.objects.create(
            usuario=self.cuenta, rut="76.086.428-5", razon_social="Constructora Andes SpA", giro="Construcción",
            direccion="Av. Balmaceda 3240", cargo="Prevencionista", encargado_rut="15.234.678-6")

    def test_ingresa_con_el_rut_de_la_empresa(self):
        self.client.post(reverse("usuarios:ingresar"),
                         {"tipo_cliente": "empresa", "username": "76.086.428-5", "password": "Empresa2026!"})
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.cuenta.pk)

    def test_el_rut_de_la_factura_no_se_cambia_en_el_pedido(self):
        request = RequestFactory().post("/", {"empresa_rut": "11.111.111-1", "empresa_razon_social": "Otra",
                                              "empresa_giro": "x", "empresa_direccion": "y", "empresa_cargo": "z"})
        request.user = self.cuenta
        datos, errores = leer_factura(request)
        self.assertEqual((datos["rut"], errores), ("76.086.428-5", []))

    def test_cambiar_el_encargado(self):
        self.client.force_login(self.cuenta)
        r = self.client.post(reverse("usuarios:mi_cuenta"), {
            "accion": "encargado", "nombres": "Jorge", "apellidos": "Díaz", "rut": "111111111", "cargo": "Jefe de compras"})
        self.assertRedirects(r, reverse("usuarios:mi_cuenta"))
        self.cuenta.refresh_from_db()
        self.empresa.refresh_from_db()
        self.assertEqual((self.cuenta.get_full_name(), self.empresa.encargado_rut, self.empresa.cargo),
                         ("Jorge Díaz", "11.111.111-1", "Jefe de compras"))
        self.assertEqual(self.cuenta.username, "76.086.428-5")      # la cuenta sigue siendo de la empresa

    def test_rut_del_encargado_invalido(self):
        self.client.force_login(self.cuenta)
        r = self.client.post(reverse("usuarios:mi_cuenta"), {
            "accion": "encargado", "nombres": "Jorge", "apellidos": "Díaz", "rut": "11.111.111-2", "cargo": "Jefe"})
        self.assertEqual(r.status_code, 200)
        self.empresa.refresh_from_db()
        self.assertEqual(self.empresa.encargado_rut, "15.234.678-6")

    def test_cuenta_antigua_sigue_igual(self):
        # Sin encargado_rut (cuentas creadas antes): entra con el RUT del encargado y no ve el formulario
        DatosEmpresa.objects.filter(pk=self.empresa.pk).update(encargado_rut="")
        self.cuenta.refresh_from_db()
        self.assertEqual(self.cuenta.rut_persona(), "76.086.428-5")
        self.client.force_login(self.cuenta)
        self.assertNotContains(self.client.get(reverse("usuarios:mi_cuenta")), "Guardar encargado")


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class GerenteCambiaCorreo(CuentaDeEmpresa):
    """El encargado se fue y la cuenta usaba su correo: la gerente lo cambia."""

    def setUp(self):
        super().setUp()
        self.gerente = Usuario.objects.create_user(username="11.111.111-1", password="Gerente2026!", rol="gerente",
                                                   email="gerente@optica.cl")

    def cambiar(self, **cambios):
        self.client.force_login(self.gerente)
        datos = {"rut": "760864285", "correo": "dueno@andes.cl", "comprobado": "on", **cambios}
        return self.client.post(reverse("personal:correo_cliente"), datos)

    def test_cambia_el_correo_y_saca_al_encargado_anterior(self):
        ex_encargado = Client()
        ex_encargado.force_login(self.cuenta)
        pendiente = CodigoVerificacion.objects.create(usuario=self.cuenta, proposito="verificar_correo",
                                                      correo_destino="compras@andes.cl", codigo_hash="x",
                                                      expira_en=timezone.now())

        self.assertRedirects(self.cambiar(), reverse("personal:correo_cliente"))
        self.cuenta.refresh_from_db()
        self.assertEqual(self.cuenta.email, "dueno@andes.cl")
        self.assertIsNotNone(self.cuenta.correo_verificado_en)
        self.assertFalse(self.cuenta.check_password("Empresa2026!"))          # la contraseña anterior no sirve
        self.assertEqual(ex_encargado.get(reverse("usuarios:mi_cuenta")).status_code, 302)   # su sesión se cerró
        pendiente.refresh_from_db()
        self.assertIsNotNone(pendiente.invalidado_en)

        # La empresa recupera la cuenta: el código llega al correo nuevo
        Client().post(reverse("usuarios:recuperar_contrasena"), {"rut": "76.086.428-5"})
        self.assertEqual(mail.outbox[-1].to, ["dueno@andes.cl"])

    def test_sin_comprobar_no_cambia(self):
        self.assertEqual(self.cambiar(comprobado="").status_code, 200)
        self.cuenta.refresh_from_db()
        self.assertEqual(self.cuenta.email, "compras@andes.cl")

    def test_rut_que_no_es_de_cliente_o_correo_repetido(self):
        self.assertContains(self.cambiar(rut="11.111.111-1"), "No hay una cuenta de cliente con ese RUT.")
        self.assertContains(self.cambiar(correo="GERENTE@optica.cl"), "Ya existe otra cuenta con este correo.")

    def test_solo_la_gerente(self):
        self.client.force_login(self.cuenta)
        self.assertEqual(self.client.get(reverse("personal:correo_cliente")).status_code, 302)
