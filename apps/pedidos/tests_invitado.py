"""Pruebas del modo invitado: pedir y revisar el estado sin cuenta (HU32, HU39)."""

import re
import shutil
import tempfile
from datetime import date, timedelta

from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.catalogo.models import Armazon, ArmazonVariante
from apps.recetas.models import ClienteInvitado, Receta

from .models import Pedido
from .tests import ConDatosDelScript, guardado
from apps.nucleo.almacen import almacen_privado
from apps.nucleo.archivos_prueba import PDF_PRUEBA

DATOS = {"nombres": "Rosa", "apellidos": "Mamani", "rut": "18.765.432-7", "correo": "rosa@correo.cl",
         "telefono": "+56912345678", "acepto_datos": "on"}


class InvitadoBase(TestCase):
    """Carpeta multimedia propia (recetas y comprobantes) y un armazón con stock."""

    def setUp(self):
        carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, carpeta, ignore_errors=True)
        ajuste = override_settings(MEDIA_ROOT=carpeta)
        ajuste.enable()
        self.addCleanup(ajuste.disable)
        cache.clear()                      # el tope de consultas fallidas se cuenta en la caché
        self.armazon = Armazon.objects.create(modelo="Steelpro Spy", tipo_uso="seguridad", precio=25000)
        ArmazonVariante.objects.create(armazon=self.armazon, color="Negro", talla="M", stock=3)

    def receta(self, dias=0):
        return {"archivo_receta": SimpleUploadedFile("receta.pdf", PDF_PRUEBA, content_type="application/pdf"),
                "fecha_emision": (date.today() - timedelta(days=dias)).isoformat()}

    def paso1(self, **cambios):
        self.client.get(reverse("pedidos:invitado_pedido") + f"?armazon={self.armazon.pk}")
        return self.client.post(reverse("pedidos:invitado_pedido"), {**DATOS, **self.receta(), **cambios})

    def codigo_del_correo(self):
        """Los 6 dígitos del último correo enviado (en las pruebas no salen de verdad)."""
        return re.search(r"\b(\d{6})\b", mail.outbox[-1].body).group(1)

    def verificar(self):
        return self.client.post(reverse("pedidos:invitado_verificar"), {"accion": "verificar", "codigo": self.codigo_del_correo()})

    def pedir(self):
        """Recorre todos los pasos (con el código del correo) y devuelve el pedido guardado."""
        self.paso1()
        self.verificar()
        self.client.post(reverse("pedidos:invitado_lente"), {"color": "Negro", "talla": "M", "cristal": "monofocal"})
        self.client.post(reverse("pedidos:invitado_resumen"), {})
        # El archivo temporal de la receta se borra al confirmar la transacción (on_commit)
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse("pedidos:invitado_firmar"), {"acepto": "1", "metodo": "dibujo"})
        return guardado(Pedido.objects.latest("pk").numero)


class InicioInvitadoPruebas(InvitadoBase):

    def test_el_ingreso_lleva_al_modo_invitado(self):
        self.assertContains(self.client.get(reverse("usuarios:ingresar")), reverse("pedidos:invitado"))

    def test_muestra_los_dos_caminos(self):
        respuesta = self.client.get(reverse("pedidos:invitado"))
        self.assertContains(respuesta, reverse("pedidos:invitado_estado"))
        self.assertContains(respuesta, reverse("catalogo:listado"))

    def test_el_catalogo_deja_pedir_sin_cuenta(self):
        respuesta = self.client.get(reverse("catalogo:listado"))
        self.assertContains(respuesta, reverse("pedidos:invitado_pedido") + f"?armazon={self.armazon.pk}")

    def test_con_sesion_no_entra_como_invitado(self):
        cliente = get_user_model().objects.create_user(username="15.234.678-9", password="x", rol="cliente",
                                                       tipo_cliente="particular", email="c@correo.cl")
        self.client.force_login(cliente)
        self.assertRedirects(self.client.get(reverse("pedidos:invitado")), reverse("usuarios:inicio_cliente"),
                             fetch_redirect_response=False)


class PedidoInvitadoPruebas(InvitadoBase):

    def test_sin_armazon_vuelve_al_catalogo(self):
        self.assertRedirects(self.client.get(reverse("pedidos:invitado_pedido")), reverse("catalogo:listado"))

    def test_paso1_pide_datos_receta_y_ley(self):
        respuesta = self.client.get(reverse("pedidos:invitado_pedido") + f"?armazon={self.armazon.pk}")
        for texto in ["Tus datos", "Tu receta", "Ley N° 21.719", "Steelpro Spy"]:
            self.assertContains(respuesta, texto)

    def test_sin_aceptar_la_ley_no_avanza(self):
        datos = dict(DATOS)
        datos.pop("acepto_datos")
        self.client.get(reverse("pedidos:invitado_pedido") + f"?armazon={self.armazon.pk}")
        respuesta = self.client.post(reverse("pedidos:invitado_pedido"), {**datos, **self.receta()})
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "Marca la casilla para continuar.")

    def test_rut_invalido(self):
        self.assertContains(self.paso1(rut="12.345.678-0"), "Revisa tu RUT")

    def test_receta_de_mas_de_un_anio(self):
        self.client.get(reverse("pedidos:invitado_pedido") + f"?armazon={self.armazon.pk}")
        respuesta = self.client.post(reverse("pedidos:invitado_pedido"), {**DATOS, **self.receta(dias=400)}, follow=True)
        self.assertContains(respuesta, "más de un año")

    def test_sin_receta_pide_solo_el_armazon(self):
        """Como el cliente con cuenta: sin receta se piden lentes sin graduación (solo el armazón)."""
        self.client.get(reverse("pedidos:invitado_pedido") + f"?armazon={self.armazon.pk}")
        respuesta = self.client.post(reverse("pedidos:invitado_pedido"), {**DATOS, "receta": "sin_receta"})
        self.assertRedirects(respuesta, reverse("pedidos:invitado_verificar"))
        self.verificar()
        self.assertContains(self.client.get(reverse("pedidos:invitado_lente")), "sin graduación")
        # Aunque envíe un cristal, no se cobra
        self.client.post(reverse("pedidos:invitado_lente"), {"color": "Negro", "talla": "M", "cristal": "monofocal"})
        self.client.post(reverse("pedidos:invitado_resumen"), {})
        self.client.post(reverse("pedidos:invitado_firmar"), {"acepto": "1", "metodo": "dibujo"})
        pedido = Pedido.objects.get(invitado__rut=DATOS["rut"])
        self.assertEqual((pedido.total, pedido.cristal, pedido.receta), (25000, "", None))
        self.assertFalse(Receta.objects.exists())

    def test_si_falta_la_receta_temporal_vuelve_al_paso1(self):
        """Antes daba FileNotFoundError (p. ej. "Firmar" enviado dos veces): ahora pide subirla de nuevo."""
        self.paso1()
        self.verificar()
        self.client.post(reverse("pedidos:invitado_lente"), {"color": "Negro", "talla": "M", "cristal": "monofocal"})
        self.client.post(reverse("pedidos:invitado_resumen"), {})
        almacen_privado.delete(self.client.session["invitado"]["receta_ruta"])
        respuesta = self.client.post(reverse("pedidos:invitado_firmar"), {"acepto": "1", "metodo": "dibujo"}, follow=True)
        self.assertRedirects(respuesta, reverse("pedidos:invitado_pedido"))
        self.assertContains(respuesta, "Vuelve a subirla")
        self.assertFalse(Pedido.objects.exists())

    def test_paso1_envia_el_codigo_y_pide_verificarlo(self):
        self.assertRedirects(self.paso1(), reverse("pedidos:invitado_verificar"))
        self.assertEqual(mail.outbox[0].to, ["rosa@correo.cl"])
        # Sin verificar no puede seguir
        self.assertRedirects(self.client.get(reverse("pedidos:invitado_lente")), reverse("pedidos:invitado_verificar"))

    def test_codigo_incorrecto_y_sin_intentos(self):
        self.paso1()
        for _ in range(3):
            self.client.post(reverse("pedidos:invitado_verificar"), {"accion": "verificar", "codigo": "000000"})
        # Después de 3 intentos ni el código correcto sirve: debe pedir otro
        self.verificar()
        self.assertRedirects(self.client.get(reverse("pedidos:invitado_lente")), reverse("pedidos:invitado_verificar"))

    def test_volver_sin_cambiar_el_correo_no_pide_otro_codigo(self):
        self.paso1()
        self.verificar()
        enviados = len(mail.outbox)
        self.client.post(reverse("pedidos:invitado_pedido"), {**DATOS, "nombres": "Rosa Elena"})
        self.assertEqual(len(mail.outbox), enviados)

    def test_paso1_lleva_al_lente_con_sus_pasos(self):
        self.paso1()
        self.assertRedirects(self.verificar(), reverse("pedidos:invitado_lente"))
        respuesta = self.client.get(reverse("pedidos:invitado_lente"))
        self.assertContains(respuesta, "Tus datos")             # el paso 1 del invitado
        self.assertNotContains(respuesta, "Para quién")

    def test_pedido_completo(self):
        pedido = self.pedir()
        self.assertTrue(pedido["invitado"])
        self.assertEqual(pedido["estado"], "recibido")
        self.assertEqual(pedido["cliente"]["nombre"], "Rosa Mamani")
        self.assertFalse(pedido["con_convenio"])
        self.assertEqual(pedido["pago"]["estado"], "falta_adelanto")          # seña del 50 %
        guardado = Pedido.objects.get()                                       # también en la base
        self.assertEqual(guardado.invitado.datos_personales_version, settings.VERSION_AVISO_DATOS)   # Ley N° 21.719
        self.assertEqual((guardado.numero, guardado.tipo_cliente), (pedido["numero"], "invitado"))
        self.assertEqual(guardado.invitado.rut, pedido["cliente"]["rut"])
        self.assertIsNone(guardado.cliente)

        # El N° del pedido y su detalle llegan al correo
        correo = mail.outbox[-1]
        self.assertIn(pedido["numero"], correo.subject)
        self.assertIn("Seña del 50 %", correo.body)
        self.assertIn("tu RUT", correo.body)

        enviado = self.client.get(reverse("pedidos:invitado_enviado"))
        self.assertContains(enviado, pedido["numero"])
        self.assertContains(enviado, "Crear mi cuenta")
        self.assertContains(enviado, reverse("pedidos:invitado_estado_pedido", args=[pedido["numero"]]))

    def test_despues_de_pedir_ve_su_estado(self):
        pedido = self.pedir()
        respuesta = self.client.get(reverse("pedidos:invitado_estado_pedido", args=[pedido["numero"]]))
        self.assertContains(respuesta, "Pedido recibido")
        self.assertNotContains(respuesta, "Descargar o imprimir")

    def test_paga_la_sena_en_la_optica(self):
        pedido = self.pedir()
        self.client.post(reverse("pedidos:invitado_pago", args=[pedido["numero"]]), {"accion": "presencial"})
        self.assertEqual(guardado(pedido["numero"])["pago"]["metodo"], "presencial")


class InvitadoConCuentaPruebas(InvitadoBase):
    """Cliente con cuenta que pide en la óptica como invitado (sin dar su clave)."""

    def crear_cuenta(self, **cambios):
        datos = {"username": DATOS["rut"], "password": "x", "rol": "cliente", "tipo_cliente": "convenio",
                 "email": "ROSA@correo.cl", **cambios}
        return get_user_model().objects.create_user(**datos)

    def test_el_pedido_pasa_a_su_cuenta(self):
        cuenta = self.crear_cuenta()
        pedido = self.pedir()
        guardado_ = Pedido.objects.get()
        self.assertEqual((guardado_.cliente, guardado_.invitado), (cuenta, None))
        self.assertEqual(Receta.objects.get().titular, cuenta)
        self.assertFalse(pedido["con_convenio"])                      # como invitado: particular, sin convenio
        enviado = self.client.get(reverse("pedidos:invitado_enviado"))
        self.assertContains(enviado, "quedó también en tu cuenta")
        self.assertNotContains(enviado, "Crear mi cuenta")
        # Lo sigue viendo y pagando desde el modo invitado
        self.client.post(reverse("pedidos:invitado_pago", args=[pedido["numero"]]), {"accion": "presencial"})
        self.assertEqual(guardado(pedido["numero"])["pago"]["metodo"], "presencial")

    def test_con_otro_correo_queda_como_invitado(self):
        self.crear_cuenta(email="otra@correo.cl")
        self.pedir()
        self.assertIsNone(Pedido.objects.get().cliente)

    def test_no_pasa_a_una_cuenta_del_personal(self):
        self.crear_cuenta(rol="trabajador", tipo_cliente="")
        self.pedir()
        self.assertIsNone(Pedido.objects.get().cliente)


class EstadoInvitadoPruebas(InvitadoBase, ConDatosDelScript):
    """Revisar el estado con el N° del pedido y el RUT (HU39). OA-0007 es de la invitada del script."""

    def setUp(self):
        super().setUp()
        self.pedido = guardado("OA-0007")

    def consultar(self, numero, rut):
        return self.client.post(reverse("pedidos:invitado_estado"), {"numero": numero, "rut": rut})

    def test_numero_y_rut_correctos(self):
        respuesta = self.consultar("oa-7", self.pedido["cliente"]["rut"])
        self.assertRedirects(respuesta, reverse("pedidos:invitado_estado_pedido", args=["OA-0007"]))

    def test_rut_de_otra_persona_no_muestra_nada(self):
        respuesta = self.consultar("OA-0007", "11.111.111-1")
        self.assertContains(respuesta, "No encontramos un pedido con ese número y RUT")

    def test_sin_consultar_no_ve_el_estado(self):
        respuesta = self.client.get(reverse("pedidos:invitado_estado_pedido", args=["OA-0007"]))
        self.assertRedirects(respuesta, reverse("pedidos:invitado_estado"))

    def test_no_paga_un_pedido_que_no_consulto(self):
        self.client.post(reverse("pedidos:invitado_pago", args=["OA-0013"]), {"accion": "presencial"})
        self.assertEqual(guardado("OA-0013")["pago"]["metodo"], "")


    def test_bloquea_despues_de_varios_intentos_fallidos(self):
        for _ in range(5):
            self.consultar("OA-0007", "11.111.111-1")
        # Ni con el RUT correcto: debe esperar
        respuesta = self.consultar("OA-0007", self.pedido["cliente"]["rut"])
        self.assertContains(respuesta, "Hiciste demasiados intentos")
        # Desde otra conexión no está bloqueado
        otra = self.client.post(reverse("pedidos:invitado_estado"), {"numero": "OA-0007", "rut": self.pedido["cliente"]["rut"]},
                                REMOTE_ADDR="10.0.0.9")
        self.assertRedirects(otra, reverse("pedidos:invitado_estado_pedido", args=["OA-0007"]))


class RecetaInvitadoPruebas(InvitadoBase):
    """Al firmar, el invitado y su receta quedan en la base de datos."""

    def test_guarda_al_invitado_y_su_receta(self):
        pedido = self.pedir()
        persona = ClienteInvitado.objects.get()
        self.assertEqual((persona.rut, persona.correo), (DATOS["rut"], DATOS["correo"]))
        self.assertIsNotNone(persona.correo_verificado_en)
        self.assertEqual(persona.datos_personales_version, settings.VERSION_AVISO_DATOS)     # Ley N° 21.719
        receta = persona.recetas.get()
        self.assertEqual((Pedido.objects.get().invitado, pedido["receta_id"]), (persona, receta.pk))
        self.assertEqual(receta.nombre_original, "receta.pdf")
        self.assertEqual(receta.estado, "por_revisar")
        # El archivo del paso 1 ya no queda en disco
        carpeta = Path(settings.MEDIA_ROOT) / "recetas_invitado"
        self.assertEqual(list(carpeta.glob("*")), [])

    def test_sin_firmar_no_se_guarda_nada(self):
        self.paso1()
        self.verificar()
        self.assertFalse(ClienteInvitado.objects.exists())

    def test_solo_el_personal_ve_la_receta(self):
        pedido = self.pedir()
        url = reverse("recetas:ver", args=[pedido["receta_id"]])
        self.assertNotEqual(self.client.get(url).status_code, 200)            # el invitado no tiene sesión
        cliente = get_user_model().objects.create_user(username="15.234.678-9", password="x", rol="cliente", email="c@correo.cl")
        self.client.force_login(cliente)
        self.assertEqual(self.client.get(url).status_code, 404)               # ni otro cliente

        trabajador = get_user_model().objects.create_user(username="22.222.222-2", password="x", rol="trabajador",
                                                          email="t@correo.cl")
        self.client.force_login(trabajador)
        self.assertEqual(self.client.get(url).status_code, 200)
        detalle = self.client.get(reverse("pedidos:personal_detalle", args=[pedido["numero"]]))
        self.assertContains(detalle, "sin cuenta (invitado)")
        self.assertContains(detalle, url)

    def test_pasa_por_recetas_por_revisar_y_avisa_si_vence(self):
        pedido = self.pedir()
        trabajador = get_user_model().objects.create_user(username="22.222.222-2", password="x", rol="trabajador",
                                                          email="t@correo.cl")
        self.client.force_login(trabajador)
        self.assertContains(self.client.get(reverse("recetas:por_revisar")), "Rosa Mamani (sin cuenta)")
        Receta.objects.filter(pk=pedido["receta_id"]).update(fecha_emision=date.today() - timedelta(days=400))
        self.client.post(reverse("recetas:marcar", args=[pedido["receta_id"]]), {"estado": "vencida"})
        self.assertEqual(mail.outbox[-1].to, [DATOS["correo"]])
        self.assertIn("Hola, Rosa", mail.outbox[-1].body)

    def test_puede_pedir_otra_vez_en_la_misma_sesion(self):
        self.pedir()
        # El correo ya está verificado: sube otra receta y sigue directo al lente
        self.assertRedirects(self.paso1(), reverse("pedidos:invitado_lente"))
        self.client.post(reverse("pedidos:invitado_lente"), {"color": "Negro", "talla": "M", "cristal": "monofocal"})
        self.client.post(reverse("pedidos:invitado_firmar"), {"acepto": "1", "metodo": "dibujo"})
        self.assertEqual(Receta.objects.count(), 2)
        self.assertEqual(Pedido.objects.filter(invitado__rut=DATOS["rut"]).count(), 2)

