"""Pruebas de las recetas: Mi receta (HU05), revisión de la óptica (HU06), modelo y formulario."""

from datetime import date, timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone

from apps.pedidos.tests import ConCarpeta, ConDatosDelScript, cuenta, foto_jpg

from .forms import RecetaForm
from .models import Beneficiario, ClienteInvitado, Receta
from apps.nucleo.archivos_prueba import PDF_PRUEBA


class MiRecetaPruebas(ConCarpeta):
    def setUp(self):
        super().setUp()
        self.cliente = get_user_model().objects.create_user(
            username="15.234.678-9", password="Cliente2026!", rol="cliente",
            tipo_cliente="particular", email="carlos@correo.cl")
        self.client.force_login(self.cliente)
        self.url = reverse("recetas:mi_receta")

    def subir(self, fecha, nombre="receta.pdf"):
        archivo = SimpleUploadedFile(nombre, PDF_PRUEBA, content_type="application/pdf")
        return self.client.post(self.url, {"archivo_receta": archivo, "fecha_emision": fecha})

    def test_sin_receta_muestra_para_subir(self):
        self.assertContains(self.client.get(self.url), "Aún no subes tu receta")

    def test_receta_reciente_queda_por_revisar(self):
        self.subir(date.today().isoformat())
        self.assertContains(self.client.get(self.url), "Por revisar")

    def test_receta_de_hace_mas_de_un_anio_queda_vencida(self):
        self.subir("2020-01-15")
        self.assertContains(self.client.get(self.url), "Vencida")

    def test_rechaza_formato_no_permitido(self):
        r = self.subir(date.today().isoformat(), nombre="receta.docx")
        self.assertFalse(self.cliente.recetas.exists())
        self.assertContains(self.client.get(self.url), "Elige una foto (JPG o PNG) o un PDF de tu receta.")

    def test_guarda_el_archivo_y_muestra_su_nombre_original(self):
        self.subir(date.today().isoformat(), nombre="receta_dr_vargas.pdf")
        receta = self.cliente.recetas.get()
        self.assertIsNone(receta.beneficiario)                 # es del titular
        self.assertTrue(receta.archivo.storage.exists(receta.archivo.name))
        self.assertContains(self.client.get(self.url), "receta_dr_vargas.pdf")


class RecetasPorRevisarPruebas(ConCarpeta):
    """La óptica revisa la fecha: revisada o vencida (HU06)."""

    def setUp(self):
        super().setUp()
        Usuario = get_user_model()
        self.trabajador = Usuario.objects.create_user(
            username="12.345.678-5", password="clave12345", rol="trabajador",
            first_name="Luis", last_name="Flores", email="t@correo.cl")
        cliente = Usuario.objects.create_user(
            username="15.234.678-9", password="x", rol="cliente", first_name="Ana", last_name="Gutiérrez", email="a@correo.cl")
        hija = Beneficiario.objects.create(titular=cliente, nombre="Sofía Gutiérrez", rut="22.345.678-2", parentesco="hijo")
        archivo = lambda: SimpleUploadedFile("receta.pdf", PDF_PRUEBA)
        self.reciente = Receta.objects.create(titular=cliente, beneficiario=hija, archivo=archivo(), fecha_emision=date.today())
        # Subida a tiempo, pero ya pasó un año: sigue "por revisar" hasta que la óptica la marque
        self.antigua = Receta.objects.create(titular=cliente, archivo=archivo(), fecha_emision=date.today())
        Receta.objects.filter(pk=self.antigua.pk).update(fecha_emision=date.today() - timedelta(days=400))
        self.client.force_login(self.trabajador)

    def test_lista_las_pendientes(self):
        respuesta = self.client.get(reverse("recetas:por_revisar"))
        self.assertContains(respuesta, "Sofía Gutiérrez (carga de Ana Gutiérrez)")
        self.assertContains(respuesta, "Marcar vencida")       # la antigua tiene más de un año

    def test_marcar_revisada(self):
        self.client.post(reverse("recetas:marcar", args=[self.reciente.pk]), {"estado": "revisada"})
        self.reciente.refresh_from_db()
        self.assertEqual(self.reciente.estado, "revisada")
        self.assertEqual(self.reciente.revisada_por, self.trabajador)
        self.assertIsNotNone(self.reciente.revisada_en)

    def test_marcar_vencida_avisa_al_titular_por_correo(self):
        """HU19: un solo correo, aunque la marquen dos veces."""
        url = reverse("recetas:marcar", args=[self.antigua.pk])
        self.client.post(url, {"estado": "vencida"})
        self.client.post(url, {"estado": "vencida"})
        self.antigua.refresh_from_db()
        self.assertEqual(self.antigua.estado, "vencida")
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["a@correo.cl"])
        self.assertIn("tu receta", mail.outbox[0].body)
        self.assertIn("wa.me", mail.outbox[0].body)
        self.assertIn("/citas/nueva/", mail.outbox[0].body)

    def test_al_invitado_solo_le_da_el_whatsapp(self):
        """El invitado no tiene cuenta: el correo no trae el enlace para agendar en la app."""
        ahora = timezone.now()
        invitado = ClienteInvitado.objects.create(
            nombres="Pía", apellidos="Rojas", rut="11.111.111-1", correo="pia@correo.cl", telefono="912345678",
            correo_verificado_en=ahora, datos_personales_version="1", datos_personales_leidos_en=ahora)
        self.antigua.titular, self.antigua.invitado = None, invitado
        self.antigua.save()
        self.client.post(reverse("recetas:marcar", args=[self.antigua.pk]), {"estado": "vencida"})
        self.assertEqual(mail.outbox[0].to, ["pia@correo.cl"])
        self.assertIn("wa.me", mail.outbox[0].body)
        self.assertNotIn("/citas/nueva/", mail.outbox[0].body)

    def test_receta_vencida_de_una_carga_la_nombra(self):
        Receta.objects.filter(pk=self.reciente.pk).update(fecha_emision=date.today() - timedelta(days=400))
        self.client.post(reverse("recetas:marcar", args=[self.reciente.pk]), {"estado": "vencida"})
        self.assertIn("la receta de Sofía Gutiérrez", mail.outbox[0].body)

    def test_marcar_revisada_no_envia_correo(self):
        self.client.post(reverse("recetas:marcar", args=[self.reciente.pk]), {"estado": "revisada"})
        self.assertEqual(len(mail.outbox), 0)

    def test_no_se_puede_dar_por_revisada_una_vencida(self):
        self.client.post(reverse("recetas:marcar", args=[self.antigua.pk]), {"estado": "revisada"})
        self.antigua.refresh_from_db()
        self.assertEqual(self.antigua.estado, "por_revisar")

    def test_el_cliente_no_puede_marcar(self):
        self.client.force_login(self.reciente.titular)
        self.client.post(reverse("recetas:marcar", args=[self.reciente.pk]), {"estado": "revisada"})
        self.reciente.refresh_from_db()
        self.assertEqual(self.reciente.estado, "por_revisar")


class GraduacionPruebas(RecetasPorRevisarPruebas):
    """El personal copia la graduación de la receta y sale en la orden de trabajo (HU12)."""

    DATOS = {"od_esfera": "-1.75", "od_cilindro": "-0.50", "od_eje": "90", "oi_esfera": "1.25", "distancia_pupilar": "62"}

    def guardar(self, **cambios):
        return self.client.post(reverse("recetas:graduacion", args=[self.reciente.pk]), {**self.DATOS, **cambios})

    def test_sin_graduacion_es_none(self):
        self.assertIsNone(self.reciente.como_dict()["graduacion"])

    def test_guarda_y_la_entrega_como_texto(self):
        self.assertRedirects(self.guardar(), reverse("recetas:por_revisar"))
        self.reciente.refresh_from_db()
        graduacion = self.reciente.como_dict()["graduacion"]
        self.assertEqual(graduacion["od"], {"esfera": "-1.75", "cilindro": "-0.50", "eje": "90°", "adicion": ""})
        self.assertEqual(graduacion["oi"]["esfera"], "+1.25")
        self.assertEqual(graduacion["dp"], "62")

    def test_rechaza_valores_que_no_existen(self):
        for cambios in ({"od_esfera": "-1.80"}, {"od_eje": "200"}, {"od_eje": ""}, {"distancia_pupilar": "20"}):
            self.guardar(**cambios)
            self.reciente.refresh_from_db()
            self.assertIsNone(self.reciente.graduacion(), cambios)

    def test_el_cliente_no_puede_guardarla(self):
        self.client.force_login(self.reciente.titular)
        self.assertEqual(self.guardar().status_code, 403)

    def test_no_redirige_a_otro_sitio(self):
        self.assertRedirects(self.guardar(volver="https://malo.example/"), reverse("recetas:por_revisar"))

    def test_el_formulario_sale_en_recetas_por_revisar_con_lo_guardado(self):
        respuesta = self.client.get(reverse("recetas:por_revisar"))
        self.assertContains(respuesta, "Copiar la graduación")
        self.guardar()
        respuesta = self.client.get(reverse("recetas:por_revisar"))
        self.assertContains(respuesta, "Editar la graduación")
        self.assertContains(respuesta, 'name="od_esfera" value="-1.75"')



class GraduacionEnLaOrdenPruebas(ConDatosDelScript):
    """La graduación que copia el personal sale en la orden de trabajo (HU12). Datos del script."""

    def setUp(self):
        super().setUp()
        self.client.force_login(cuenta("22.222.222-2"))

    def test_sale_en_la_orden_de_trabajo(self):
        # OA-0003 (OT-0003) usa la receta 3, que aún no tiene graduación: la tabla sale en blanco
        orden = reverse("pedidos:personal_orden", args=["OA-0003"])
        self.assertContains(self.client.get(orden), "________ mm")
        self.client.post(reverse("recetas:graduacion", args=[3]), GraduacionPruebas.DATOS)
        respuesta = self.client.get(orden)
        self.assertContains(respuesta, "<td>-1.75</td>")
        self.assertContains(respuesta, "Distancia pupilar: 62 mm")


class RecetaModeloPruebas(ConCarpeta):
    """HU05: modelo Receta (archivo, beneficiario y vencimiento)."""

    def setUp(self):
        super().setUp()
        Usuario = get_user_model()
        self.titular = Usuario.objects.create_user(username="15.234.678-9", password="x", rol="cliente", email="a@correo.cl")
        self.otro = Usuario.objects.create_user(username="12.345.678-5", password="x", rol="cliente", email="b@correo.cl")
        self.hija = Beneficiario.objects.create(titular=self.titular, nombre="Sofía", rut="22.345.678-2", parentesco="hijo")

    def nueva(self, emitida, **datos):
        archivo = SimpleUploadedFile("Mi Receta.PDF", PDF_PRUEBA, content_type="application/pdf")
        return Receta(titular=self.titular, archivo=archivo, fecha_emision=emitida, **datos)

    def test_receta_reciente_queda_por_revisar_con_nombre_al_azar(self):
        receta = self.nueva(date.today(), beneficiario=self.hija)
        receta.full_clean(); receta.save()
        self.assertEqual(receta.estado, "por_revisar")
        self.assertRegex(receta.archivo.name, r"^recetas/[0-9a-f]{32}\.pdf$")

    def test_receta_de_mas_de_un_anio_queda_vencida(self):
        receta = self.nueva(date.today() - timedelta(days=400))
        receta.save()
        self.assertEqual(receta.estado, "vencida")

    def test_no_acepta_beneficiario_de_otro_titular(self):
        receta = self.nueva(date.today(), beneficiario=self.hija)
        receta.titular = self.otro
        with self.assertRaises(ValidationError):
            receta.full_clean()

    def test_no_acepta_fecha_futura(self):
        with self.assertRaises(ValidationError):
            self.nueva(date.today() + timedelta(days=1)).full_clean()


class RecetaFormPruebas(ConCarpeta):
    """HU05: validaciones del formulario de la receta."""

    def setUp(self):
        super().setUp()
        self.titular = get_user_model().objects.create_user(username="15.234.678-9", password="x", rol="cliente", email="a@correo.cl")

    def formulario(self, nombre="receta.pdf", tamano=100, fecha=None):
        # Contenido real según la extensión: el formulario revisa que sea PDF o imagen (PS-09)
        contenido = foto_jpg() if nombre.lower().endswith(".jpg") else PDF_PRUEBA + b"0" * max(tamano - len(PDF_PRUEBA), 0)
        archivo = SimpleUploadedFile(nombre, contenido)
        fecha = (fecha or date.today()).isoformat()
        return RecetaForm({"fecha_emision": fecha}, {"archivo_receta": archivo})

    def test_receta_valida_se_guarda_con_su_beneficiario(self):
        hija = Beneficiario.objects.create(titular=self.titular, nombre="Sofía", rut="22.345.678-2", parentesco="hijo")
        formulario = self.formulario(nombre="foto.JPG")
        self.assertTrue(formulario.is_valid(), formulario.errors)
        receta = formulario.guardar(self.titular, hija)
        self.assertEqual(hija.recetas.get(), receta)

    def test_rechaza_formato_no_permitido(self):
        self.assertFalse(self.formulario(nombre="receta.docx").is_valid())

    def test_rechaza_archivo_de_mas_de_5_mb(self):
        self.assertFalse(self.formulario(tamano=5 * 1024 * 1024 + 1).is_valid())

    def test_rechaza_fecha_futura(self):
        self.assertFalse(self.formulario(fecha=date.today() + timedelta(days=1)).is_valid())


class VerRecetaPruebas(ConCarpeta):
    """El archivo (dato de salud) solo lo ven el titular y el personal."""

    def setUp(self):
        super().setUp()
        Usuario = get_user_model()
        self.titular = Usuario.objects.create_user(username="15.234.678-9", password="x", rol="cliente", email="a@correo.cl")
        self.receta = Receta.objects.create(titular=self.titular, fecha_emision=date.today(),
                                            archivo=SimpleUploadedFile("receta_ana.pdf", b"%PDF-1.4 contenido"))
        self.url = reverse("recetas:ver", args=[self.receta.pk])

    def test_el_titular_la_ve_en_el_navegador(self):
        self.client.force_login(self.titular)
        r = self.client.get(self.url)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(b"".join(r.streaming_content), b"%PDF-1.4 contenido")
        self.assertIn("inline", r["Content-Disposition"])
        self.assertIn("receta_ana.pdf", r["Content-Disposition"])

    def test_el_personal_la_ve(self):
        trabajador = get_user_model().objects.create_user(username="12.345.678-5", password="x", rol="trabajador", email="t@correo.cl")
        self.client.force_login(trabajador)
        self.assertEqual(self.client.get(self.url).status_code, 200)

    def test_otro_cliente_no_la_ve(self):
        otro = get_user_model().objects.create_user(username="11.111.111-1", password="x", rol="cliente", email="o@correo.cl")
        self.client.force_login(otro)
        self.assertEqual(self.client.get(self.url).status_code, 404)

    def test_sin_sesion_va_al_ingreso(self):
        self.assertEqual(self.client.get(self.url).status_code, 302)

    def test_mi_receta_muestra_la_vencida_de_una_carga(self):
        """La receta vencida de una carga queda con su etiqueta en Mi receta."""
        martin = Beneficiario.objects.create(titular=self.titular, nombre="Martín Soto", rut="9.333.333-0", parentesco="hijo")
        Receta.objects.create(titular=self.titular, beneficiario=martin, archivo=SimpleUploadedFile("r.pdf", b"x"),
                              fecha_emision=date.today() - timedelta(days=400))
        self.client.force_login(self.titular)
        respuesta = self.client.get(reverse("recetas:mi_receta"))
        self.assertContains(respuesta, "Recetas de tu familia")
        self.assertContains(respuesta, "receta-carga--vencida")

    def test_mi_receta_enlaza_al_archivo(self):
        self.client.force_login(self.titular)
        self.assertContains(self.client.get(reverse("recetas:mi_receta")), f'href="{self.url}"')


class AvisoRecetaVencidaPruebas(ConCarpeta):
    """HU06: el inicio del cliente avisa si venció su receta o la de una carga."""

    def setUp(self):
        super().setUp()
        self.cliente = get_user_model().objects.create_user(
            username="15.234.678-9", password="x", rol="cliente", tipo_cliente="particular", email="a@correo.cl",
            correo_verificado_en=timezone.now(), datos_personales_leidos_en=timezone.now(),
            datos_personales_version=settings.VERSION_AVISO_DATOS)
        self.client.force_login(self.cliente)
        self.url = reverse("usuarios:inicio_cliente")

    def subir(self, dias, beneficiario=None):
        return Receta.objects.create(titular=self.cliente, beneficiario=beneficiario, archivo=SimpleUploadedFile("r.pdf", b"x"),
                                     fecha_emision=date.today() - timedelta(days=dias))

    def test_sin_recetas_no_hay_aviso(self):
        self.assertNotContains(self.client.get(self.url), "venció")

    def test_receta_propia_vencida(self):
        self.subir(400)
        self.assertContains(self.client.get(self.url), "Tu receta venció")

    def test_receta_vencida_de_una_carga(self):
        rosa = Beneficiario.objects.create(titular=self.cliente, nombre="Rosa Pinto", rut="9.333.333-0", parentesco="padre")
        self.subir(30)                                         # la propia está vigente
        self.subir(400, beneficiario=rosa)
        respuesta = self.client.get(self.url)
        self.assertContains(respuesta, "La receta de Rosa Pinto venció")
        self.assertNotContains(respuesta, "Tu receta venció")

    def test_si_subio_una_nueva_ya_no_avisa(self):
        self.subir(400)
        self.subir(10)
        self.assertNotContains(self.client.get(self.url), "venció")
