"""Pruebas de seguridad del módulo de recetas según el OWASP Top 10 2021 (Evaluación 4).

Una receta es un dato de salud (dato sensible, Ley N° 21.719): solo la ven
su titular y el personal de la óptica. Necesitan MariaDB.
"""

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from django.urls import reverse

from apps.pedidos.tests import ConDatosDelScript, cuenta
from apps.recetas.models import Beneficiario, Receta

EJECUTABLE = b"MZ\x90\x00\x03\x00\x00\x00\x04\x00" + b"\x00" * 200      # cabecera de un .exe de Windows


class ControlDeAcceso(ConDatosDelScript):
    """A01 Broken Access Control."""

    def test_cliente_no_entra_a_recetas_por_revisar(self):
        self.client.force_login(cuenta("33.333.333-3"))
        self.assertEqual(self.client.get(reverse("recetas:por_revisar")).status_code, 403)

    def test_cliente_no_ve_la_receta_de_otro(self):
        self.client.force_login(cuenta("55.555.555-5"))                    # la receta 1 es de 33.333.333-3
        self.assertEqual(self.client.get(reverse("recetas:ver", args=[1])).status_code, 404)

    def test_cliente_no_puede_marcar_ni_copiar_graduacion(self):
        self.client.force_login(cuenta("33.333.333-3"))
        marcar = self.client.post(reverse("recetas:marcar", args=[5]), {"estado": "revisada"})
        copiar = self.client.post(reverse("recetas:graduacion", args=[5]), {"od_esfera": "-1.00"})
        self.assertEqual((marcar.status_code, copiar.status_code), (403, 403))
        receta = Receta.objects.get(pk=5)
        self.assertEqual((receta.estado, receta.od_esfera), ("por_revisar", None))

    def test_sin_sesion_va_al_ingreso(self):
        respuesta = self.client.get(reverse("recetas:ver", args=[1]))
        self.assertRedirects(respuesta, reverse("usuarios:ingresar") + "?next=" + reverse("recetas:ver", args=[1]),
                             fetch_redirect_response=False)

    def test_volver_no_redirige_a_otro_sitio(self):
        self.client.force_login(cuenta("22.222.222-2"))
        respuesta = self.client.post(reverse("recetas:graduacion", args=[1]),
                                     {"od_esfera": "-1.75", "volver": "https://sitio-falso.com/ingresar"})
        self.assertRedirects(respuesta, reverse("recetas:por_revisar"), fetch_redirect_response=False)

    def test_marcar_sin_token_csrf(self):
        navegador = Client(enforce_csrf_checks=True)
        navegador.force_login(cuenta("22.222.222-2"))
        respuesta = navegador.post(reverse("recetas:marcar", args=[5]), {"estado": "vencida"})
        self.assertEqual(respuesta.status_code, 403)
        self.assertEqual(Receta.objects.get(pk=5).estado, "por_revisar")


class InyeccionYArchivos(ConDatosDelScript):
    """A03 Injection y A08 Software and Data Integrity Failures."""

    def subir(self, contenido):
        self.client.force_login(cuenta("33.333.333-3"))
        archivo = SimpleUploadedFile("receta.pdf", contenido, content_type="application/pdf")
        self.client.post(reverse("recetas:mi_receta"), {"archivo_receta": archivo, "fecha_emision": "2026-11-20"})
        return cuenta("33.333.333-3").recetas.filter(nombre_original="receta.pdf").exists()

    def test_script_en_el_nombre_de_la_carga(self):
        carga = Beneficiario.objects.create(titular=cuenta("33.333.333-3"), rut="12.345.678-5",
                                            nombre="<script>alert('xss')</script>", parentesco="hijo")
        Receta.objects.filter(pk=5).update(beneficiario=carga)
        self.client.force_login(cuenta("22.222.222-2"))
        pagina = self.client.get(reverse("recetas:por_revisar"))
        self.assertNotContains(pagina, "<script>alert('xss')</script>")
        self.assertContains(pagina, "&lt;script&gt;alert(&#x27;xss&#x27;)&lt;/script&gt;")

    def test_ejecutable_renombrado_como_pdf(self):
        self.assertFalse(self.subir(EJECUTABLE))

    def test_ejecutable_con_cabecera_de_pdf(self):
        """Un archivo que solo empieza con %PDF- y lo demás es un ejecutable tampoco es una receta."""
        self.assertFalse(self.subir(b"%PDF-" + EJECUTABLE))
