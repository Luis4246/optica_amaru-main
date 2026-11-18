"""Pruebas de solicitar lentes (Ciclo 2 · frontend con vistas TEMPORALES)."""

import base64
import shutil
import tempfile
from datetime import date
from io import BytesIO

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image, ImageDraw

from . import temporal

from apps.catalogo.models import Armazon, ArmazonVariante
from apps.convenios.models import Convenio
from apps.usuarios.models import DatosEmpresa


def firma_dibujada():
    """Una firma como la que envía el canvas: PNG de 600 x 260 con un trazo (HU24)."""
    imagen = Image.new("RGBA", (600, 260), (0, 0, 0, 0))
    ImageDraw.Draw(imagen).line([(50, 130), (550, 130)], fill=(0, 0, 0, 255), width=4)
    salida = BytesIO()
    imagen.save(salida, format="PNG")
    return "data:image/png;base64," + base64.b64encode(salida.getvalue()).decode("ascii")


class ConDatosTemporales(TestCase):
    """Cada prueba usa su propia carpeta multimedia (y su propio archivo de
    datos temporales con los datos de ejemplo), que se borra al terminar."""

    def setUp(self):
        carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, carpeta, ignore_errors=True)
        ajuste = override_settings(MEDIA_ROOT=carpeta)
        ajuste.enable()
        self.addCleanup(ajuste.disable)


class ClienteConConvenio(ConDatosTemporales):
    """Datos comunes: un cliente con convenio y un armazón con stock."""

    def setUp(self):
        super().setUp()
        Usuario = get_user_model()
        self.convenio = Convenio.objects.create(empresa="Minera Norte", codigo="MINERA-2026", vigente_hasta="2030-12-31")
        self.cliente = Usuario.objects.create_user(
            username="15.234.678-9", password="Cliente2026!", rol="cliente", tipo_cliente="convenio",
            convenio=self.convenio, first_name="Carlos", last_name="Rojas", email="carlos@correo.cl",
        )
        self.cliente.datos_personales_leidos_en = "2026-11-01T10:00:00Z"
        self.cliente.save()
        self.armazon = Armazon.objects.create(modelo="Steelpro Spy", tipo_uso="seguridad", precio=25000)
        ArmazonVariante.objects.create(armazon=self.armazon, color="Negro", talla="M", stock=3)

    def paso1(self, **datos):
        """Paso 1 con una receta subida hoy (HU05)."""
        receta = SimpleUploadedFile("receta.pdf", b"%PDF-1.4 prueba", content_type="application/pdf")
        return self.client.post(reverse("pedidos:solicitar"), {
            "beneficiario": "titular", "receta": "subir", "archivo_receta": receta,
            "fecha_emision": date.today().isoformat(), **datos})


class SolicitarLentesPruebas(ClienteConConvenio):
    """El cliente recorre los pasos y llega a la confirmación."""

    def test_personal_no_entra(self):
        trabajador = get_user_model().objects.create_user(
            username="12.345.678-5", password="clave12345", rol="trabajador", email="t@correo.cl")
        self.client.force_login(trabajador)
        self.assertEqual(self.client.get(reverse("pedidos:solicitar")).status_code, 403)

    def test_sin_sesion_va_al_ingreso(self):
        respuesta = self.client.get(reverse("pedidos:solicitar"))
        self.assertEqual(respuesta.status_code, 302)

    def test_recorrido_completo_con_convenio(self):
        self.client.force_login(self.cliente)
        # Desde el catálogo, con el armazón elegido
        self.assertEqual(self.client.get(reverse("pedidos:solicitar") + f"?armazon={self.armazon.pk}").status_code, 200)
        r = self.paso1()
        self.assertRedirects(r, reverse("pedidos:solicitar_lente"))
        self.assertContains(self.client.get(reverse("pedidos:solicitar_lente")), "Steelpro Spy")
        r = self.client.post(reverse("pedidos:solicitar_lente"),
                             {"color": "Negro", "talla": "M", "cristal": "monofocal", "tratamientos": ["antirreflejo"]})
        self.assertRedirects(r, reverse("pedidos:solicitar_resumen"))
        resumen = self.client.get(reverse("pedidos:solicitar_resumen"))
        # 25.000 + 29.990 + 14.990 = 69.980; cubre 50 % = 34.990
        self.assertContains(resumen, "$69.980")
        self.assertContains(resumen, "Cubre Minera Norte")
        r = self.client.post(reverse("pedidos:solicitar_resumen"), {"cuotas": "3", "mes_inicio": "Diciembre 2026"})
        self.assertRedirects(r, reverse("pedidos:firmar"))
        self.assertEqual(self.client.get(reverse("pedidos:firmar")).status_code, 200)
        r = self.client.post(reverse("pedidos:firmar"), {"metodo": "dibujo", "firma": firma_dibujada(), "acepto": "on"})
        self.assertRedirects(r, reverse("pedidos:enviado"))
        self.assertContains(self.client.get(reverse("pedidos:enviado")), "Por autorizar")

        # El N° del pedido y su detalle llegan al correo del cliente (todos los pedidos)
        pedido = temporal.pedidos_del_cliente(self.cliente.username)[0]
        correo = mail.outbox[-1]
        self.assertEqual(correo.to, ["carlos@correo.cl"])
        self.assertIn(pedido["numero"], correo.subject)
        self.assertIn("Cubre Minera Norte", correo.body)
        self.assertIn(reverse("pedidos:detalle", args=[pedido["numero"]]), correo.body)

    def test_usa_el_descuento_del_convenio(self):
        self.convenio.valor_descuento = 100
        self.convenio.cuotas_maximo = 2
        self.convenio.save()
        self.client.force_login(self.cliente)
        self.client.get(reverse("pedidos:solicitar") + f"?armazon={self.armazon.pk}")
        self.paso1()
        self.client.post(reverse("pedidos:solicitar_lente"), {"color": "Negro", "talla": "M", "cristal": "monofocal"})
        resumen = self.client.get(reverse("pedidos:solicitar_resumen"))
        self.assertContains(resumen, "Cubre Minera Norte (100 %)")
        self.assertEqual(resumen.context["pedido"]["cuotas_opciones"], [1, 2])

    def test_descuento_de_monto_fijo_en_el_resumen(self):
        self.convenio.tipo_descuento = "monto"
        self.convenio.valor_descuento = 20000
        self.convenio.save()
        self.client.force_login(self.cliente)
        self.client.get(reverse("pedidos:solicitar") + f"?armazon={self.armazon.pk}")
        self.paso1()
        self.client.post(reverse("pedidos:solicitar_lente"), {"color": "Negro", "talla": "M", "cristal": "monofocal"})
        resumen = self.client.get(reverse("pedidos:solicitar_resumen"))
        # 25.000 + 29.990 = 54.990; la empresa paga $20.000 y el trabajador $34.990
        self.assertContains(resumen, "Cubre Minera Norte ($20.000)")
        self.assertEqual(resumen.context["pedido"]["paga"], 34990)

    def test_sin_receta_no_avanza(self):
        self.client.force_login(self.cliente)
        r = self.client.post(reverse("pedidos:solicitar"), {"beneficiario": "titular", "receta": "sin_receta"})
        self.assertRedirects(r, reverse("pedidos:solicitar"))

    def test_sin_armazon_invita_al_catalogo(self):
        self.client.force_login(self.cliente)
        self.assertContains(self.client.get(reverse("pedidos:solicitar_lente")), "Ir al catálogo")


class FirmaPruebas(ClienteConConvenio):
    """HU24: sin una firma dibujada de verdad no se crea el pedido."""

    def test_firma_vacia_no_crea_el_pedido(self):
        self.client.get(reverse("pedidos:solicitar") + f"?armazon={self.armazon.pk}")
        self.client.post(reverse("pedidos:solicitar_lente"), {"color": "Negro", "talla": "M", "cristal": "monofocal"})
        self.client.post(reverse("pedidos:firmar"), {"metodo": "dibujo", "firma": "x", "acepto": "on"})
        self.assertEqual(temporal.pedidos_del_cliente(self.cliente.username), [])


class MisPedidosPruebas(ClienteConConvenio):
    """Después de firmar, el pedido aparece en "Mis pedidos" con su estado."""

    def enviar_pedido(self):
        self.client.force_login(self.cliente)
        self.client.get(reverse("pedidos:solicitar") + f"?armazon={self.armazon.pk}")
        self.paso1()
        self.client.post(reverse("pedidos:solicitar_lente"), {"color": "Negro", "talla": "M", "cristal": "monofocal"})
        self.client.post(reverse("pedidos:solicitar_resumen"), {"cuotas": "2", "mes_inicio": "Enero 2027"})
        self.client.post(reverse("pedidos:firmar"), {"metodo": "dibujo", "firma": firma_dibujada(), "acepto": "on"})

    def test_sin_pedidos(self):
        self.client.force_login(self.cliente)
        self.assertContains(self.client.get(reverse("pedidos:mis_pedidos")), "Aún no tienes pedidos")

    def test_pedido_en_la_lista_y_detalle(self):
        self.enviar_pedido()
        # Los datos de ejemplo llegan hasta OA-0008: el nuevo es OA-0009
        self.assertContains(self.client.get(reverse("pedidos:mis_pedidos")), "OA-0009")
        detalle = self.client.get(reverse("pedidos:detalle", args=["OA-0009"]))
        self.assertContains(detalle, "Esperando la autorización de Minera Norte")
        self.assertContains(detalle, "Autorizado por tu empresa")

    def test_no_ve_pedidos_de_otros_clientes(self):
        self.client.force_login(self.cliente)
        self.assertEqual(self.client.get(reverse("pedidos:detalle", args=["OA-0001"])).status_code, 404)

    def test_rechazado_pagar_total(self):
        self.enviar_pedido()
        datos = temporal.leer()
        temporal.buscar_pedido(datos, "OA-0009")["estado"] = "rechazado"
        temporal.guardar(datos)
        self.assertContains(self.client.get(reverse("pedidos:detalle", args=["OA-0009"])), "Pagar el 100 %")
        self.client.post(reverse("pedidos:decidir", args=["OA-0009"]), {"decision": "pagar_total"})
        pedido = temporal.buscar_pedido(temporal.leer(), "OA-0009")
        self.assertEqual(pedido["estado"], "recibido")
        self.assertFalse(pedido["con_convenio"])

    def test_pedido_que_no_existe(self):
        self.client.force_login(self.cliente)
        self.assertEqual(self.client.get(reverse("pedidos:detalle", args=["OA-9999"])).status_code, 404)


class PanelPersonalPruebas(ConDatosTemporales):
    """El trabajador ve los pedidos, cambia su estado y gestiona la orden (HU10-HU12)."""

    def setUp(self):
        super().setUp()
        Usuario = get_user_model()
        self.trabajador = Usuario.objects.create_user(
            username="12.345.678-5", password="clave12345", rol="trabajador",
            first_name="Luis", last_name="Flores", email="t@correo.cl")
        self.client.force_login(self.trabajador)

    def test_cliente_no_entra(self):
        cliente = get_user_model().objects.create_user(
            username="15.234.678-9", password="x", rol="cliente", email="c@correo.cl")
        self.client.force_login(cliente)
        self.assertEqual(self.client.get(reverse("pedidos:personal_lista")).status_code, 403)

    def test_lista_y_filtros(self):
        self.assertContains(self.client.get(reverse("pedidos:personal_lista")), "OA-0008")
        listos = self.client.get(reverse("pedidos:personal_lista") + "?estado=listo")
        self.assertContains(listos, "OA-0004")
        self.assertNotContains(listos, "OA-0008")
        self.assertContains(self.client.get(reverse("pedidos:personal_lista") + "?estado=todos&q=19654872"), "Ana Gutiérrez")

    def test_enviar_a_laboratorio_crea_la_orden(self):
        url = reverse("pedidos:personal_accion", args=["OA-0008"])
        # Particular: primero el adelanto del 50 % (pago 50/50)
        self.client.post(url, {"accion": "pago_adelanto", "medio": "Transferencia"})
        self.client.post(url, {"accion": "enviar_laboratorio", "laboratorio": temporal.LABORATORIOS[1]})
        pedido = temporal.buscar_pedido(temporal.leer(), "OA-0008")
        self.assertEqual(pedido["estado"], "en_laboratorio")
        self.assertEqual(pedido["orden"]["numero"], "OT-0004")
        self.assertEqual(pedido["historial"][-1]["responsable"], "Luis Flores")
        self.assertEqual(self.client.get(reverse("pedidos:personal_orden", args=["OA-0008"])).status_code, 200)

    def test_sin_adelanto_no_se_envia_a_fabricar(self):
        url = reverse("pedidos:personal_accion", args=["OA-0008"])
        self.client.post(url, {"accion": "enviar_laboratorio", "laboratorio": temporal.LABORATORIOS[1]})
        self.assertEqual(temporal.buscar_pedido(temporal.leer(), "OA-0008")["estado"], "recibido")

    def test_pago_adelanto_y_saldo(self):
        url = reverse("pedidos:personal_accion", args=["OA-0008"])
        pago = temporal.buscar_pedido(temporal.leer(), "OA-0008")["pago"]
        self.assertEqual(pago["estado"], "falta_adelanto")
        self.assertEqual(pago["adelanto"] + pago["saldo"], pago["total"])
        # El saldo no se puede registrar antes del adelanto
        self.client.post(url, {"accion": "pago_saldo", "medio": "Efectivo"})
        self.assertEqual(temporal.buscar_pedido(temporal.leer(), "OA-0008")["pago"]["estado"], "falta_adelanto")
        self.client.post(url, {"accion": "pago_adelanto", "medio": "Transferencia"})
        self.assertEqual(temporal.buscar_pedido(temporal.leer(), "OA-0008")["pago"]["estado"], "falta_saldo")
        self.client.post(url, {"accion": "pago_saldo", "medio": "Efectivo"})
        self.assertEqual(temporal.buscar_pedido(temporal.leer(), "OA-0008")["pago"]["estado"], "pagado")

    def test_filtro_por_cobrar(self):
        respuesta = self.client.get(reverse("pedidos:personal_lista") + "?estado=por_cobrar")
        self.assertContains(respuesta, "OA-0008")
        self.assertContains(respuesta, "Seña pendiente")

    def test_listo_y_reasignar_orden(self):
        url = reverse("pedidos:personal_accion", args=["OA-0003"])
        self.client.post(url, {"accion": "orden", "responsable": "Luis Flores",
                               "laboratorio": temporal.LABORATORIOS[0], "observaciones": "Urgente"})
        self.client.post(url, {"accion": "listo"})
        pedido = temporal.buscar_pedido(temporal.leer(), "OA-0003")
        self.assertEqual(pedido["estado"], "listo")
        self.assertEqual(pedido["orden"]["responsable"], "Luis Flores")
        self.assertIn("Reasignada a Luis Flores", [p["texto"] for p in pedido["orden"]["historial"]])

    def test_listo_avisa_al_cliente_por_correo(self):
        """HU19: al quedar listo, el cliente recibe dónde y cuándo retirar."""
        self.client.post(reverse("pedidos:personal_accion", args=["OA-0003"]), {"accion": "listo"})
        self.assertEqual(len(mail.outbox), 1)
        correo = mail.outbox[0]
        self.assertEqual(correo.to, ["jorge.mamani@correo.cl"])
        self.assertIn("OA-0003", correo.subject)
        self.assertIn("cédula de identidad", correo.body)
        self.assertIn(reverse("pedidos:detalle", args=["OA-0003"]), correo.body)
        self.assertNotIn("saldo", correo.body)                 # con convenio no hay pago 50/50

    def test_si_el_correo_falla_el_pedido_queda_listo_y_se_anota(self):
        with override_settings(EMAIL_BACKEND="django.core.mail.backends.smtp.EmailBackend",
                               EMAIL_HOST="localhost", EMAIL_PORT=1, EMAIL_TIMEOUT=1):
            self.client.post(reverse("pedidos:personal_accion", args=["OA-0003"]), {"accion": "listo"})
        pedido = temporal.buscar_pedido(temporal.leer(), "OA-0003")
        self.assertEqual(pedido["estado"], "listo")
        self.assertIn("No se pudo enviar el correo de aviso", pedido["historial"][-1]["texto"])

    def test_accion_que_no_corresponde_no_cambia_nada(self):
        self.client.post(reverse("pedidos:personal_accion", args=["OA-0001"]), {"accion": "listo"})
        self.assertEqual(temporal.buscar_pedido(temporal.leer(), "OA-0001")["estado"], "retirado")


class BeneficiarioPruebas(ClienteConConvenio):
    """HU08: para quién son los lentes (paso 1)."""

    def setUp(self):
        super().setUp()
        self.client.force_login(self.cliente)

    def enviar(self, **datos):
        return self.paso1(beneficiario="otra", **datos)

    def test_para_el_titular_no_crea_beneficiario(self):
        self.paso1()
        self.assertFalse(self.cliente.beneficiarios.exists())
        self.assertIsNone(self.client.session["solicitud"]["beneficiario_id"])

    def test_otra_persona_queda_registrada(self):
        r = self.enviar(nombre_beneficiario="Sofía Rojas", rut_beneficiario="223456782", parentesco="hijo")
        self.assertRedirects(r, reverse("pedidos:solicitar_lente"), fetch_redirect_response=False)
        sofia = self.cliente.beneficiarios.get()
        self.assertEqual(sofia.rut, "22.345.678-2")
        self.assertEqual(self.client.session["solicitud"]["beneficiario_id"], sofia.pk)

    def test_mismo_rut_reutiliza_y_actualiza(self):
        self.enviar(nombre_beneficiario="Sofia Rojas", rut_beneficiario="22.345.678-2", parentesco="hijo")
        self.enviar(nombre_beneficiario="Sofía Rojas Pérez", rut_beneficiario="223456782", parentesco="hijo")
        sofia = self.cliente.beneficiarios.get()       # sigue siendo uno solo
        self.assertEqual(sofia.nombre, "Sofía Rojas Pérez")

    def test_rut_invalido_no_avanza_y_conserva_lo_escrito(self):
        r = self.enviar(nombre_beneficiario="Sofía Rojas", rut_beneficiario="22.345.678-0", parentesco="hijo")
        self.assertEqual(r.status_code, 200)                    # misma página, sin redirigir
        self.assertContains(r, "El dígito verificador del RUT no es correcto.")
        self.assertContains(r, 'value="Sofía Rojas"')
        self.assertContains(r, '<option value="hijo" selected>')
        self.assertFalse(self.cliente.beneficiarios.exists())

    def test_faltan_datos_no_avanza(self):
        r = self.enviar(nombre_beneficiario="", rut_beneficiario="", parentesco="")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Escribe el nombre de la persona que usará los lentes.")
        self.assertContains(r, "Elige el parentesco.")
        self.assertContains(r, 'id="beneficiario-otra" checked')
        self.assertFalse(self.cliente.beneficiarios.exists())

    def test_al_volver_del_paso_2_muestra_la_persona_elegida(self):
        self.enviar(nombre_beneficiario="Sofía Rojas", rut_beneficiario="223456782", parentesco="hijo")
        r = self.client.get(reverse("pedidos:solicitar"))
        self.assertContains(r, 'value="22.345.678-2"')
        self.assertContains(r, '<option value="hijo" selected>')


class RecetaEnPaso1Pruebas(ClienteConConvenio):
    """HU05: la receta del paso 1 queda asociada a quien usará los lentes."""

    def setUp(self):
        super().setUp()
        self.client.force_login(self.cliente)

    def test_receta_subida_para_otra_persona_queda_asociada(self):
        r = self.paso1(beneficiario="otra", nombre_beneficiario="Sofía Rojas", rut_beneficiario="223456782", parentesco="hijo")
        self.assertRedirects(r, reverse("pedidos:solicitar_lente"), fetch_redirect_response=False)
        receta = self.cliente.recetas.get()
        self.assertEqual(receta.beneficiario.nombre, "Sofía Rojas")
        self.assertEqual(self.client.session["solicitud"]["receta_id"], receta.pk)

    def test_usar_la_receta_cargada_del_titular(self):
        self.paso1()                                            # la sube una vez
        r = self.client.post(reverse("pedidos:solicitar"), {"beneficiario": "titular", "receta": "guardada"})
        self.assertRedirects(r, reverse("pedidos:solicitar_lente"), fetch_redirect_response=False)
        self.assertEqual(self.cliente.recetas.count(), 1)       # no se duplica

    def test_sin_receta_cargada_no_avanza(self):
        r = self.client.post(reverse("pedidos:solicitar"), {"beneficiario": "titular", "receta": "guardada"})
        self.assertContains(r, "No tenemos una receta vigente de ti.")

    def test_carga_nueva_sin_receta_no_queda_registrada(self):
        r = self.client.post(reverse("pedidos:solicitar"), {
            "beneficiario": "otra", "receta": "guardada",
            "nombre_beneficiario": "Sofía Rojas", "rut_beneficiario": "223456782", "parentesco": "hijo"})
        self.assertContains(r, "No tenemos una receta vigente de Sofía Rojas.")
        self.assertFalse(self.cliente.beneficiarios.exists())
        self.assertContains(r, 'value="Sofía Rojas"')            # no pierde lo escrito

    def test_receta_de_mas_de_un_anio_no_sirve_para_pedir(self):
        r = self.paso1(fecha_emision="2020-01-15")
        self.assertContains(r, "Esa receta tiene más de un año.")
        self.assertFalse(self.cliente.recetas.exists())

    def test_sin_archivo_no_avanza(self):
        r = self.client.post(reverse("pedidos:solicitar"), {"beneficiario": "titular", "receta": "subir"})
        self.assertContains(r, "Elige una foto (JPG o PNG) o un PDF de tu receta.")


# =============================================================================
# PEDIDO GRUPAL DE EMPRESA SIN CONVENIO (views_empresa.py)
# =============================================================================
class PedidoEmpresaPruebas(ConDatosTemporales):
    """El encargado pide lentes para varios trabajadores y se factura a la empresa."""

    def setUp(self):
        super().setUp()
        from django.conf import settings
        from django.utils import timezone

        self.encargado = get_user_model().objects.create_user(
            username="15.234.678-6", password="Empresa2026!", rol="cliente", tipo_cliente="empresa",
            first_name="Paula", last_name="Rojas", email="paula@andes.cl",
            correo_verificado_en=timezone.now(), datos_personales_leidos_en=timezone.now(),
            datos_personales_version=settings.VERSION_AVISO_DATOS)
        self.armazon = Armazon.objects.create(modelo="Steelpro Spy", tipo_uso="seguridad", precio=25000)
        ArmazonVariante.objects.create(armazon=self.armazon, color="Negro", talla="M", stock=30)
        self.client.force_login(self.encargado)

    # Datos de la empresa para la factura (se piden en el paso 1)
    FACTURA = {"empresa_rut": "76.086.428-5", "empresa_razon_social": "Constructora Andes SpA",
               "empresa_giro": "Construcción", "empresa_direccion": "Calama", "empresa_cargo": "Prevencionista"}

    def fila(self, n, nombre, rut, **extra):
        datos = {f"t{n}-nombre": nombre, f"t{n}-rut": rut, f"t{n}-armazon": str(self.armazon.pk),
                 f"t{n}-color": "Negro", f"t{n}-talla": "M"}
        datos.update({f"t{n}-{campo}": valor for campo, valor in extra.items()})
        return {**self.FACTURA, **datos}

    def test_solicitar_lleva_al_pedido_de_empresa(self):
        self.assertRedirects(self.client.get(reverse("pedidos:solicitar")), reverse("pedidos:empresa"))

    def test_pedido_de_dos_trabajadores_queda_con_factura(self):
        datos = {**self.fila(0, "Juan Pérez", "11.111.111-1"), **self.fila(1, "María Soto", "22.222.222-2")}
        self.assertRedirects(self.client.post(reverse("pedidos:empresa"), datos), reverse("pedidos:empresa_resumen"))

        resumen = self.client.get(reverse("pedidos:empresa_resumen"))
        self.assertContains(resumen, "Constructora Andes SpA")
        self.assertContains(resumen, "$50.000")

        self.assertRedirects(self.client.post(reverse("pedidos:empresa_resumen"), {"acepto": "1"}), reverse("pedidos:enviado"))
        pedido = temporal.pedidos_del_cliente(self.encargado.username)[0]
        self.assertIn(pedido["numero"], mail.outbox[-1].subject)        # también le llega por correo
        self.assertTrue(pedido["grupal"])
        self.assertEqual(len(pedido["trabajadores"]), 2)
        self.assertEqual(pedido["factura"]["rut"], "76.086.428-5")

    def test_rut_repetido_o_invalido_no_avanza(self):
        datos = {**self.fila(0, "Juan Pérez", "11.111.111-1"), **self.fila(1, "Otro", "11.111.111-1"),
                 **self.fila(2, "Sin RUT", "123")}
        respuesta = self.client.post(reverse("pedidos:empresa"), datos)
        self.assertContains(respuesta, "Este RUT ya está en la lista.")
        self.assertContains(respuesta, "Revisa el RUT del trabajador.")

    def test_con_graduacion_pide_receta(self):
        datos = self.fila(0, "Juan Pérez", "11.111.111-1", graduacion="1", cristal="monofocal")
        self.assertContains(self.client.post(reverse("pedidos:empresa"), datos), "Elige una foto (JPG o PNG) o un PDF")

        receta = SimpleUploadedFile("receta.pdf", b"%PDF-1.4 prueba", content_type="application/pdf")
        datos.update({"t0-archivo_receta": receta, "t0-fecha_emision": date.today().isoformat()})
        self.assertRedirects(self.client.post(reverse("pedidos:empresa"), datos), reverse("pedidos:empresa_resumen"))
        self.assertEqual(self.encargado.recetas.count(), 1)

    def test_sin_datos_de_factura_no_avanza(self):
        datos = dict(self.fila(0, "Juan Pérez", "11.111.111-1"), empresa_razon_social="")
        respuesta = self.client.post(reverse("pedidos:empresa"), datos)
        self.assertContains(respuesta, "Ingresa la razón social.")
        self.assertFalse(DatosEmpresa.objects.filter(usuario=self.encargado).exists())

    def test_usa_los_datos_del_registro(self):
        DatosEmpresa.objects.create(usuario=self.encargado, rut="76.086.428-5", razon_social="Minera Calama SpA",
                                    giro="Minería", direccion="Av. Granaderos 1500, Calama", cargo="Jefa de bodega")
        paso1 = self.client.get(reverse("pedidos:empresa"))
        self.assertContains(paso1, "Minera Calama SpA")
        self.assertNotContains(paso1, 'class="factura-empresa" open')    # cerrado: ya tiene los datos

    def test_cambiar_los_datos_en_el_pedido_actualiza_el_registro(self):
        DatosEmpresa.objects.create(usuario=self.encargado, rut="76.086.428-5", razon_social="Nombre antiguo",
                                    giro="Construcción", direccion="Calama", cargo="Prevencionista")
        self.client.post(reverse("pedidos:empresa"), self.fila(0, "Juan Pérez", "11.111.111-1"))
        empresa = DatosEmpresa.objects.get(usuario=self.encargado)
        self.assertEqual(empresa.razon_social, "Constructora Andes SpA")
        self.assertEqual(DatosEmpresa.objects.filter(usuario=self.encargado).count(), 1)

    def test_cuenta_sin_datos_los_guarda_en_el_modelo(self):
        self.client.post(reverse("pedidos:empresa"), self.fila(0, "Juan Pérez", "11.111.111-1"))
        self.assertEqual(DatosEmpresa.objects.get(usuario=self.encargado).cargo, "Prevencionista")

    def test_particular_no_entra_al_pedido_de_empresa(self):
        self.encargado.tipo_cliente = "particular"
        self.encargado.save()
        self.assertRedirects(self.client.get(reverse("pedidos:empresa")), reverse("pedidos:solicitar"), fetch_redirect_response=False)


class SenaClientePruebas(ConDatosTemporales):
    """El cliente elige cómo pagar la seña del 50 % (pagar en la óptica o subir el comprobante)."""

    def setUp(self):
        super().setUp()
        from django.conf import settings
        from django.utils import timezone
        datos = temporal.leer()
        self.pedido = temporal.buscar_pedido(datos, "OA-0008")       # particular, seña pendiente
        self.cliente = get_user_model().objects.create_user(
            username=self.pedido["cliente"]["rut"], password="x", rol="cliente", tipo_cliente="particular",
            email="ana@correo.cl", correo_verificado_en=timezone.now(), datos_personales_leidos_en=timezone.now(),
            datos_personales_version=settings.VERSION_AVISO_DATOS)
        self.client.force_login(self.cliente)
        self.url = reverse("pedidos:pago", args=["OA-0008"])

    def pago(self):
        return temporal.buscar_pedido(temporal.leer(), "OA-0008")["pago"]

    def test_muestra_opciones_y_plazo(self):
        respuesta = self.client.get(reverse("pedidos:detalle", args=["OA-0008"]))
        self.assertContains(respuesta, "Pagaré en la óptica")
        self.assertContains(respuesta, "Pagar por transferencia")
        self.assertContains(respuesta, self.pago()["limite"])

    def test_pagare_en_la_optica_queda_en_el_historial(self):
        self.client.post(self.url, {"accion": "presencial"})
        pedido = temporal.buscar_pedido(temporal.leer(), "OA-0008")
        self.assertEqual(pedido["pago"]["metodo"], "presencial")
        self.assertIn("en la óptica", pedido["historial"][-1]["texto"])

    def test_subir_comprobante(self):
        archivo = SimpleUploadedFile("comprobante.pdf", b"%PDF-1.4 prueba", content_type="application/pdf")
        self.client.post(self.url, {"accion": "comprobante", "comprobante": archivo})
        self.assertEqual(self.pago()["metodo"], "transferencia")
        self.assertEqual(self.client.get(reverse("pedidos:comprobante", args=["OA-0008"])).status_code, 200)

    def test_comprobante_con_extension_no_permitida(self):
        archivo = SimpleUploadedFile("virus.exe", b"MZ", content_type="application/octet-stream")
        self.client.post(self.url, {"accion": "comprobante", "comprobante": archivo})
        self.assertEqual(self.pago()["comprobante"], "")

    def test_otro_cliente_no_ve_el_comprobante(self):
        archivo = SimpleUploadedFile("comprobante.pdf", b"%PDF-1.4 prueba", content_type="application/pdf")
        self.client.post(self.url, {"accion": "comprobante", "comprobante": archivo})
        otro = get_user_model().objects.create_user(username="12.345.678-5", password="x", rol="cliente", email="o@c.cl")
        self.client.force_login(otro)
        self.assertEqual(self.client.get(reverse("pedidos:comprobante", args=["OA-0008"])).status_code, 404)

    def test_plazo_de_cinco_dias_habiles(self):
        from datetime import date
        self.assertEqual(temporal.sumar_dias_habiles(date(2026, 11, 13), 5), date(2026, 11, 20))   # viernes -> viernes
