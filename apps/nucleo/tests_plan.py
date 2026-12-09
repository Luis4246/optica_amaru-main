"""Casos del plan de pruebas (Unidad 2, Actividad 6, Paso 3) que la suite no cubría.

Cada prueba nombra su caso (CP-xx o CP-Sx). El resto de los casos se cubre
con las pruebas de cada app; la relación está en el informe de ejecución.

Los defectos que encontró la ejecución del 25-11-2026 (D-01 límite de
intentos, D-02 contenido de los archivos y D-03 hash de recetas y firmas)
ya están corregidos; sus pruebas están al final de PlanConScript y PlanSinScript.
"""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db.models import ProtectedError
from django.test import Client, SimpleTestCase
from django.urls import reverse
from django.utils import timezone

from apps.convenios.models import Convenio
from apps.pedidos.archivos_firma import carpeta_firmas
from apps.pedidos.models import Garantia, Pedido
from apps.pedidos.tests import ClienteConConvenio, ConDatosDelScript, cuenta, firma_dibujada
from apps.recetas.models import Receta

Usuario = get_user_model()


def datos_registro(**cambios):
    datos = {
        "first_name": "Carla", "last_name": "Vega", "username": "15.234.678-6", "email": "carla@correo.cl",
        "telefono": "+56912345678", "domicilio": "Calle de prueba 123", "tipo_cliente": "particular",
        "codigo_convenio": "", "password1": "RegistroSeguro2026!", "password2": "RegistroSeguro2026!",
        "toma_conocimiento": "on",
    }
    return {**datos, **cambios}


class CoberturaPruebas(SimpleTestCase):
    def test_cp09_cobertura_de_89970_con_100_50_y_0(self):
        """CP-09 (HU14): pedido de $89.970 con convenios de 100 %, 50 % y 0 %."""
        for porcentaje, cubre in [(100, 89970), (50, 44985), (0, 0)]:
            with self.subTest(porcentaje=porcentaje):
                convenio = Convenio(tipo_descuento="porcentaje", valor_descuento=porcentaje)
                self.assertEqual(convenio.cobertura(89970), cubre)
                self.assertEqual(convenio.cobertura(89970) + (89970 - cubre), 89970)


class PlanConScript(ConDatosDelScript):
    def test_cp01_rut_ya_registrado_se_rechaza(self):
        """CP-01 (HU01): repetir el registro con un RUT que ya tiene cuenta."""
        antes = Usuario.objects.count()
        respuesta = self.client.post(reverse("usuarios:registro"), datos_registro(username="33.333.333-3"))
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn("username", respuesta.context["formulario"].errors)
        self.assertEqual(Usuario.objects.count(), antes)

    def test_cp03_editar_datos_mantiene_un_solo_registro(self):
        """CP-03 (HU03): el cliente edita sus datos y sigue siendo un único registro con su historial."""
        cliente = cuenta("33.333.333-3")
        pedidos = cliente.pedidos.count()
        self.client.force_login(cliente)
        self.client.post(reverse("usuarios:mi_cuenta"), {"telefono": "+56998887766", "domicilio": "Av. Grecia 1500"})
        cliente.refresh_from_db()
        self.assertEqual((cliente.telefono, cliente.domicilio), ("+56998887766", "Av. Grecia 1500"))
        self.assertEqual(Usuario.objects.filter(username="33.333.333-3").count(), 1)
        self.assertEqual(cliente.pedidos.count(), pedidos)

    def test_cp04_codigo_vigente_inexistente_y_vencido(self):
        """CP-04 (HU04): registro con código vigente, inexistente y vencido."""
        for codigo in ("NO-EXISTE", "PRUEBA-VENCIDO"):
            with self.subTest(codigo=codigo):
                respuesta = self.client.post(reverse("usuarios:registro"),
                                             datos_registro(tipo_cliente="convenio", codigo_convenio=codigo))
                self.assertIn("codigo_convenio", respuesta.context["formulario"].errors)
        self.client.post(reverse("usuarios:registro"),
                         datos_registro(tipo_cliente="convenio", codigo_convenio="prueba-vigente"))
        self.assertEqual(Usuario.objects.get(username="15.234.678-6").convenio.codigo, "PRUEBA-VIGENTE")

    def test_cp06_trabajador_modifica_datos_del_pedido(self):
        """CP-06 (HU10): el trabajador cambia un dato del pedido y queda en el historial."""
        self.client.force_login(cuenta("22.222.222-2"))
        self.client.post(reverse("pedidos:personal_accion", args=["OA-0013"]),
                         {"accion": "datos", "boleta": "B-102030", "notas": "Cliente pide aviso por WhatsApp"})
        pedido = Pedido.objects.get(pk=13)
        self.assertEqual(pedido.boleta, "B-102030")
        # El último que se registró (por id): el pedido de muestra OA-0013 es de "hoy a
        # las 10:15", así que antes de esa hora quedaría después si se ordena por fecha.
        self.assertEqual(pedido.historial.order_by("-id").first().texto, "Datos del pedido actualizados")

    def test_cp21_historial_con_los_cuatro_tipos_y_filtro(self):
        """CP-21 (HU18): historial con pedido, cita, retiro y reclamo, y su filtro."""
        self.client.force_login(cuenta("33.333.333-3"))
        tipos = {item["tipo"] for item in self.client.get(reverse("pedidos:historial_cliente")).context["items"]}
        self.assertTrue({"pedido", "cita", "retiro", "garantia"} <= tipos)
        items = self.client.get(reverse("pedidos:historial_cliente") + "?tipo=garantia").context["items"]
        self.assertTrue(items and all(item["tipo"] == "garantia" for item in items))
        fechas = [item["momento"] for item in self.client.get(reverse("pedidos:historial_cliente")).context["items"]]
        self.assertEqual(fechas, sorted(fechas, reverse=True))

    def test_cp36_sugerencias_segun_el_tipo_de_cliente(self):
        """CP-36 (HU36): el cliente con convenio ve sugeridos de seguridad; el particular, ópticos; el catálogo sigue completo."""
        for rut, tipo in (("55.555.555-5", "seguridad"), ("33.333.333-3", "optico")):
            with self.subTest(rut=rut):
                self.client.force_login(cuenta(rut))
                sugerencias = self.client.get(reverse("usuarios:inicio_cliente")).context["sugerencias"]
                self.assertTrue(sugerencias)
                self.assertTrue(all(armazon.tipo_uso == tipo for armazon in sugerencias))
        catalogo = self.client.get(reverse("catalogo:listado")).context["armazones"]
        self.assertEqual({armazon.tipo_uso for armazon in catalogo}, {"seguridad", "optico"})

    def test_cps4_contrasenas_debiles_y_solo_el_hash(self):
        """CP-S4 (PS-05): contraseña corta, común y solo numérica; en la base solo está el hash."""
        for debil in ("Ab1!", "password", "12345678"):
            with self.subTest(clave=debil):
                respuesta = self.client.post(reverse("usuarios:registro"),
                                             datos_registro(password1=debil, password2=debil))
                self.assertTrue(respuesta.context["formulario"].errors)
        self.assertTrue(Usuario.objects.exclude(password__startswith="pbkdf2_sha256$").filter(
            username__in=["11.111.111-1", "22.222.222-2", "33.333.333-3"]).count() == 0)

    def test_cps4_intentos_fallidos_se_limitan(self):
        """CP-S4 (PS-05): tras muchos intentos fallidos, la cuenta no puede seguir probando claves."""
        trabajador = cuenta("22.222.222-2")
        trabajador.set_password("ClaveCorrecta2026!")
        trabajador.save()
        for _ in range(10):
            self.client.post(reverse("usuarios:ingresar_personal"), {"username": "22.222.222-2", "password": "Mala"})
        self.client.post(reverse("usuarios:ingresar_personal"),
                         {"username": "22.222.222-2", "password": "ClaveCorrecta2026!"})
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_cps8_csrf_sql_y_script(self):
        """CP-S8 (PS-12): formulario sin token CSRF; texto con SQL o script en un campo."""
        trabajador = cuenta("22.222.222-2")
        sin_token = Client(enforce_csrf_checks=True)
        sin_token.force_login(trabajador)
        respuesta = sin_token.post(reverse("pedidos:personal_accion", args=["OA-0013"]), {"accion": "datos", "boleta": "X"})
        self.assertEqual(respuesta.status_code, 403)

        self.client.force_login(trabajador)
        respuesta = self.client.get(reverse("pedidos:personal_lista") + "?q=' OR '1'='1")
        self.assertEqual(respuesta.status_code, 200)
        self.assertNotContains(respuesta, "OA-0001")
        self.client.post(reverse("pedidos:personal_accion", args=["OA-0013"]),
                         {"accion": "datos", "boleta": "", "notas": "<script>alert(1)</script>"})
        respuesta = self.client.get(reverse("pedidos:personal_detalle", args=["OA-0013"]))
        self.assertNotContains(respuesta, "<script>alert(1)</script>")
        self.assertContains(respuesta, "&lt;script&gt;alert(1)&lt;/script&gt;")

    def test_cps13_no_se_borran_pedidos_ni_reclamos(self):
        """CP-S13 (PS-11): intentar eliminar un pedido con firma y retiro, y un reclamo."""
        with self.assertRaises(ProtectedError):
            Pedido.objects.get(pk=1).delete()
        with self.assertRaises(ProtectedError):
            Garantia.objects.get(pk=1).delete()


class PlanSinScript(ClienteConConvenio):
    def test_cps3_montos_enviados_por_el_cliente_se_ignoran(self):
        """CP-S3 (PS-03, PS-07): el formulario manipulado con otro monto, cobertura o estado no cambia el pedido."""
        self.client.force_login(self.cliente)
        self.client.get(reverse("pedidos:solicitar") + f"?armazon={self.armazon.pk}")
        self.paso1()
        self.client.post(reverse("pedidos:solicitar_lente"), {"color": "Negro", "talla": "M", "cristal": "monofocal",
                                                               "tratamientos": ["antirreflejo"], "total": "1"})
        self.client.post(reverse("pedidos:solicitar_resumen"), {"cuotas": "3", "mes_inicio": "Diciembre 2026",
                                                                 "cubre": "69980", "total": "1"})
        self.client.post(reverse("pedidos:firmar"), {"metodo": "dibujo", "firma": firma_dibujada(), "acepto": "on",
                                                     "total": "1", "cubre": "69980", "estado": "listo"})
        pedido = Pedido.objects.get()
        self.assertEqual((pedido.total, pedido.cubre, pedido.estado), (69980, 34990, "por_autorizar"))

    def test_cps6_ejecutable_renombrado_como_pdf(self):
        """CP-S6 (PS-09): un ejecutable con extensión .pdf no se acepta como receta."""
        self.client.force_login(self.cliente)
        falso = SimpleUploadedFile("receta.pdf", b"MZ\x90\x00\x03\x00\x00\x00 programa", content_type="application/pdf")
        self.client.post(reverse("pedidos:solicitar"), {
            "beneficiario": "titular", "receta": "subir", "archivo_receta": falso, "fecha_emision": "2026-11-01"})
        self.assertFalse(self.cliente.recetas.exists())

    def test_cps7_firma_alterada_se_detecta(self):
        """CP-S7 (PS-10): la firma se guarda con su hash y una imagen alterada no se entrega."""
        self.client.force_login(self.cliente)
        self.client.get(reverse("pedidos:solicitar") + f"?armazon={self.armazon.pk}")
        self.paso1()
        self.client.post(reverse("pedidos:solicitar_lente"), {"color": "Negro", "talla": "M", "cristal": "monofocal"})
        self.client.post(reverse("pedidos:solicitar_resumen"), {"cuotas": "3", "mes_inicio": "Diciembre 2026"})
        self.client.post(reverse("pedidos:firmar"), {"metodo": "dibujo", "firma": firma_dibujada(), "acepto": "on"})
        pedido = Pedido.objects.get()
        self.assertRegex(pedido.firma_archivo, r"^sha256-[0-9a-f]{28}\.png$")

        gerente = Usuario.objects.create_user(username="11.111.111-1", email="g@optica.cl", rol="gerente")
        self.client.force_login(gerente)
        url = reverse("pedidos:personal_firma", args=[pedido.numero])
        respuesta = self.client.get(url)
        self.assertEqual(respuesta.status_code, 200)
        b"".join(respuesta.streaming_content)   # leerla entera cierra el archivo (si no, Windows no deja borrarlo)
        with (carpeta_firmas() / pedido.firma_archivo).open("ab") as archivo:
            archivo.write(b"alterada")
        self.assertEqual(self.client.get(url).status_code, 409)

    def test_cp14_receta_con_hash_y_alterada(self):
        """CP-14 (HU05) y CP-S7: la receta guarda su SHA-256 y, si el archivo cambia, no se entrega."""
        self.client.force_login(self.cliente)
        self.paso1()
        receta = Receta.objects.get(titular=self.cliente)
        self.assertEqual(len(receta.sha256), 64)
        url = reverse("recetas:ver", args=[receta.pk])
        respuesta = self.client.get(url)
        self.assertEqual(respuesta.status_code, 200)
        b"".join(respuesta.streaming_content)
        with receta.archivo.open("ab") as archivo:
            archivo.write(b"alterada")
        self.assertEqual(self.client.get(url).status_code, 409)

    def test_cps6_foto_de_garantia_y_comprobante_falsos(self):
        """CP-S6 (PS-09): un texto renombrado como .jpg no se acepta como comprobante."""
        from apps.pedidos.models import Pago
        self.client.force_login(self.cliente)
        pedido = Pedido.objects.create(cliente=self.cliente, tipo_cliente="particular", cristal="monofocal",
                                       plazo="1 día hábil", total=50000, metodo_firma="dibujo")
        falso = SimpleUploadedFile("comprobante.jpg", b"no soy una imagen", content_type="image/jpeg")
        self.client.post(reverse("pedidos:pago", args=[pedido.numero]), {"accion": "comprobante", "comprobante": falso})
        self.assertFalse(Pago.objects.filter(pedido=pedido).exclude(comprobante="").exists())


class LimiteIntentosPruebas(ConDatosDelScript):
    """CP-S4 (PS-05, defecto D-01): bloqueo tras 5 intentos fallidos, por 15 minutos."""

    def setUp(self):
        super().setUp()
        self.trabajador = cuenta("22.222.222-2")
        self.trabajador.set_password("ClaveCorrecta2026!")
        self.trabajador.save()

    def ingresar(self, clave):
        return self.client.post(reverse("usuarios:ingresar_personal"), {"username": "22.222.222-2", "password": clave})

    def test_un_error_no_bloquea_y_el_ingreso_correcto_reinicia(self):
        """CP-S4: con 4 errores no se bloquea y un ingreso correcto vuelve el contador a cero."""
        for _ in range(4):
            self.ingresar("Mala")
        self.ingresar("ClaveCorrecta2026!")
        self.assertIn("_auth_user_id", self.client.session)
        self.trabajador.refresh_from_db()
        self.assertEqual(self.trabajador.intentos_fallidos, 0)

    def test_bloqueo_y_desbloqueo(self):
        """CP-S4: tras 5 errores ni la contraseña correcta entra; pasados 15 minutos, sí."""
        for _ in range(5):
            self.ingresar("Mala")
        self.assertContains(self.ingresar("ClaveCorrecta2026!"), "demasiados intentos")
        self.assertNotIn("_auth_user_id", self.client.session)
        # Pasados los 15 minutos vuelve a entrar
        Usuario.objects.filter(pk=self.trabajador.pk).update(bloqueado_hasta=timezone.now() - timedelta(minutes=1))
        self.ingresar("ClaveCorrecta2026!")
        self.assertIn("_auth_user_id", self.client.session)

    def test_tambien_en_el_ingreso_de_clientes(self):
        """CP-S4: el bloqueo también rige en el ingreso de clientes."""
        cliente = cuenta("33.333.333-3")
        cliente.set_password("ClaveCliente2026!")
        cliente.save()
        datos = {"username": "33.333.333-3", "tipo_cliente": "particular", "password": "Mala"}
        for _ in range(5):
            self.client.post(reverse("usuarios:ingresar"), datos)
        respuesta = self.client.post(reverse("usuarios:ingresar"), {**datos, "password": "ClaveCliente2026!"})
        self.assertContains(respuesta, "demasiados intentos")
