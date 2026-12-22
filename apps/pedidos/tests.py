"""Pruebas de solicitar lentes, Mis pedidos, el panel del personal y la seña (Ciclo 2)."""

import base64
import re
import shutil
import tempfile
from datetime import date
from io import BytesIO
from pathlib import Path
from unittest import skipUnless

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image, ImageDraw

from . import opciones, presentar
from .models import Pedido

from apps.catalogo.models import Armazon, ArmazonVariante
from apps.convenios.models import Convenio
from apps.usuarios.models import DatosEmpresa
from apps.nucleo.archivos_prueba import PDF_PRUEBA


def firma_dibujada():
    """Una firma como la que envía el canvas: PNG de 600 x 260 con un trazo (HU24)."""
    imagen = Image.new("RGBA", (600, 260), (0, 0, 0, 0))
    ImageDraw.Draw(imagen).line([(50, 130), (550, 130)], fill=(0, 0, 0, 255), width=4)
    salida = BytesIO()
    imagen.save(salida, format="PNG")
    return "data:image/png;base64," + base64.b64encode(salida.getvalue()).decode("ascii")


def foto_jpg():
    """Una foto JPG de verdad (las subidas se revisan con Pillow, PS-09)."""
    salida = BytesIO()
    Image.new("RGB", (4, 4), (200, 30, 30)).save(salida, format="JPEG")
    return salida.getvalue()


def guardado(numero):
    """El pedido de la base como lo reciben las plantillas."""
    return presentar.pedido_dict(presentar.buscar(numero))


def cuenta(rut):
    """Una cuenta del script de datos ficticios (11.111.111-1 gerente, 22.222.222-2 trabajador...)."""
    return get_user_model().objects.get(username=rut)


# El mismo script que importa el equipo (está junto a manage.py)
SCRIPT = Path(__file__).parent / "fixtures" / "pruebas_mariadb.sql"


def cargar_script():
    """
    Ejecuta el script de datos ficticios en la base de pruebas.

    Se salta START TRANSACTION, COMMIT y ALTER TABLE: confirmarían la
    transacción de la prueba y los datos no se borrarían al terminar. Los
    ALTER TABLE del script no hacen falta aquí (la base ya está migrada).
    """
    if not str(connection.settings_dict["NAME"]).startswith("test_"):
        raise RuntimeError("El script de prueba solo puede ejecutarse en una base test_.")
    for sentencia in re.split(r";\s*\n", SCRIPT.read_text(encoding="utf-8")):
        sentencia = "\n".join(l for l in sentencia.splitlines() if not l.lstrip().startswith("--")).strip()
        if sentencia and not sentencia.upper().startswith(("START TRANSACTION", "COMMIT", "ALTER TABLE")):
            with connection.cursor() as cursor:
                cursor.execute(sentencia)


class ConCarpeta(TestCase):
    """Cada prueba usa su propia carpeta multimedia, que se borra al terminar."""

    def setUp(self):
        carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, carpeta, ignore_errors=True)
        ajuste = override_settings(MEDIA_ROOT=carpeta)
        ajuste.enable()
        self.addCleanup(ajuste.disable)


@skipUnless(connection.vendor == "mysql", "Carga el script de datos ficticios: necesita MariaDB (USAR_SQLITE=0)")
class ConDatosDelScript(ConCarpeta):
    """
    Los datos del script del equipo: cuentas, catálogo y los pedidos OA-0001 a
    OA-0013 (el siguiente es OA-0014). Se cargan una vez por clase y cada
    prueba los deja como estaban. Los que más se usan:

        OA-0001  33.333.333-3  retirado         OA-0008  33.333.333-3  listo, falta el saldo
        OA-0006  55.555.555-5  rechazado (L-0003) OA-0009  33.333.333-3  en laboratorio (OT-0008)
        OA-0007  invitada      en laboratorio   OA-0011  55.555.555-5  por autorizar, sin lote
        OA-0010  76.123.456-0  grupal           OA-0012  77.777.777-7  por autorizar, sin lote
        OA-0013  33.333.333-3  recibido, seña pendiente

    Los números que da la base (OT-, L-, G-) no vuelven atrás entre pruebas:
    no se comparan con un número fijo.
    """

    @classmethod
    def setUpTestData(cls):
        cargar_script()


class ClienteConConvenio(ConCarpeta):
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
        receta = SimpleUploadedFile("receta.pdf", PDF_PRUEBA, content_type="application/pdf")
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
        pedido = presentar.pedidos_del_cliente(self.cliente)[0]
        correo = mail.outbox[-1]
        self.assertEqual(correo.to, ["carlos@correo.cl"])
        self.assertIn(pedido["numero"], correo.subject)
        self.assertIn("Cubre Minera Norte", correo.body)
        self.assertIn(reverse("pedidos:detalle", args=[pedido["numero"]]), correo.body)

        # También queda en la base de datos, con el mismo número, sus líneas y su historial
        guardado = Pedido.objects.get()
        self.assertEqual(guardado.numero, pedido["numero"])
        self.assertEqual((guardado.cliente, guardado.tipo_cliente, guardado.estado), (self.cliente, "convenio", "por_autorizar"))
        self.assertEqual((guardado.total, guardado.cubre, guardado.cuotas), (69980, 34990, 3))
        self.assertEqual(guardado.convenio, self.convenio)
        self.assertEqual(guardado.variante.color, "Negro")
        self.assertEqual(guardado.firma_archivo, pedido["firma_archivo"])
        self.assertEqual(sum(guardado.lineas.values_list("monto", flat=True)), 69980)
        self.assertEqual(list(guardado.historial.values_list("estado", flat=True)), ["recibido", "firmado"])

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

    def test_sin_graduacion_cobra_solo_el_armazon(self):
        self.client.force_login(self.cliente)
        self.client.get(reverse("pedidos:solicitar") + f"?armazon={self.armazon.pk}")
        r = self.client.post(reverse("pedidos:solicitar"), {"beneficiario": "titular", "receta": "sin_receta"})
        self.assertRedirects(r, reverse("pedidos:solicitar_lente"))
        paso2 = self.client.get(reverse("pedidos:solicitar_lente"))
        self.assertContains(paso2, "sin graduación")
        self.assertNotContains(paso2, "Tipo de cristal")
        # Aunque llegue un cristal, no se cobra
        self.client.post(reverse("pedidos:solicitar_lente"), {"color": "Negro", "talla": "M", "cristal": "monofocal"})
        resumen = self.client.get(reverse("pedidos:solicitar_resumen"))
        self.assertEqual(len(resumen.context["pedido"]["lineas"]), 1)
        self.assertContains(resumen, "$25.000")
        self.assertContains(resumen, "Sin graduación (sin receta)")
        self.client.post(reverse("pedidos:solicitar_resumen"), {"cuotas": "1", "mes_inicio": "Diciembre 2026"})
        self.client.post(reverse("pedidos:firmar"), {"metodo": "dibujo", "firma": firma_dibujada(), "acepto": "on"})
        guardado = Pedido.objects.get()
        self.assertEqual((guardado.total, guardado.cristal, guardado.receta), (25000, "", None))
        self.assertEqual(guardado.plazo, "1 día hábil")
        # El personal ve que no necesita receta
        self.client.force_login(get_user_model().objects.create_user(username="22.222.222-2", password="x", rol="trabajador"))
        self.assertContains(self.client.get(reverse("pedidos:personal_detalle", args=[guardado.numero])),
                            "Pedido sin graduación")

    def test_del_catalogo_vuelve_al_paso_2(self):
        # Paso 2 sin armazón -> "Ir al catálogo" -> "Pedir este modelo": sigue en el paso 2
        self.client.force_login(self.cliente)
        self.paso1()
        self.assertContains(self.client.get(reverse("pedidos:solicitar_lente")), "Ir al catálogo")
        r = self.client.get(reverse("pedidos:solicitar") + f"?armazon={self.armazon.pk}")
        self.assertRedirects(r, reverse("pedidos:solicitar_lente"))
        self.assertContains(self.client.get(reverse("pedidos:solicitar_lente")), "Steelpro Spy")

    def test_del_catalogo_sin_paso_1_empieza_por_el_paso_1(self):
        self.client.force_login(self.cliente)
        r = self.client.get(reverse("pedidos:solicitar") + f"?armazon={self.armazon.pk}")
        self.assertEqual(r.status_code, 200)

    def test_sin_armazon_invita_al_catalogo(self):
        self.client.force_login(self.cliente)
        self.assertContains(self.client.get(reverse("pedidos:solicitar_lente")), "Ir al catálogo")


class FirmaPruebas(ClienteConConvenio):
    """HU24: sin una firma dibujada de verdad no se crea el pedido."""

    def test_firma_vacia_no_crea_el_pedido(self):
        self.client.get(reverse("pedidos:solicitar") + f"?armazon={self.armazon.pk}")
        self.client.post(reverse("pedidos:solicitar_lente"), {"color": "Negro", "talla": "M", "cristal": "monofocal"})
        self.client.post(reverse("pedidos:firmar"), {"metodo": "dibujo", "firma": "x", "acepto": "on"})
        self.assertFalse(self.cliente.pedidos.exists())


class MisPedidosPruebas(ClienteConConvenio, ConDatosDelScript):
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
        # Los pedidos del script llegan hasta OA-0013: el nuevo es OA-0014
        mis_pedidos = self.client.get(reverse("pedidos:mis_pedidos"))
        self.assertContains(mis_pedidos, "OA-0014")
        self.assertNotContains(mis_pedidos, "OA-0013")                    # es de otro cliente
        detalle = self.client.get(reverse("pedidos:detalle", args=["OA-0014"]))
        self.assertContains(detalle, "Esperando la autorización de Minera Norte")
        self.assertContains(detalle, "Autorizado por tu empresa")

    def test_no_ve_pedidos_de_otros_clientes(self):
        self.client.force_login(self.cliente)
        self.assertEqual(self.client.get(reverse("pedidos:detalle", args=["OA-0001"])).status_code, 404)

    def test_rechazado_pagar_total(self):
        self.enviar_pedido()
        Pedido.objects.filter(pk=14).update(estado="rechazado")
        self.assertContains(self.client.get(reverse("pedidos:detalle", args=["OA-0014"])), "Pagar el 100 %")
        self.client.post(reverse("pedidos:decidir", args=["OA-0014"]), {"decision": "pagar_total"})
        pedido = guardado("OA-0014")
        self.assertEqual(pedido["estado"], "recibido")
        self.assertFalse(pedido["con_convenio"])
        self.assertEqual(pedido["pago"]["estado"], "falta_adelanto")        # ahora paga la seña del 50 %
        self.assertEqual(pedido["historial"][-1]["estado"], "pago_total")

    def test_pedido_que_no_existe(self):
        self.client.force_login(self.cliente)
        self.assertEqual(self.client.get(reverse("pedidos:detalle", args=["OA-9999"])).status_code, 404)


class PanelPersonalPruebas(ConDatosDelScript):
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
        self.assertContains(listos, "OA-0008")
        self.assertNotContains(listos, "OA-0013")
        self.assertContains(self.client.get(reverse("pedidos:personal_lista") + "?estado=todos&q=55555555"), "Cliente Convenio")

    def test_enviar_a_laboratorio_crea_la_orden(self):
        url = reverse("pedidos:personal_accion", args=["OA-0013"])
        # Particular: primero el adelanto del 50 % (pago 50/50)
        self.client.post(url, {"accion": "pago_adelanto", "medio": "Transferencia"})
        self.client.post(url, {"accion": "enviar_laboratorio", "laboratorio": opciones.laboratorios()[1]})
        pedido = guardado("OA-0013")
        self.assertEqual(pedido["estado"], "en_laboratorio")
        self.assertEqual(pedido["orden"]["laboratorio"], opciones.laboratorios()[1])
        # El historial va por fecha y el pedido del script es de hoy: se busca el paso, no el último
        enviado = next(p for p in pedido["historial"] if p["estado"] == "en_laboratorio")
        self.assertIn(pedido["orden"]["numero"], enviado["texto"])
        self.assertEqual(enviado["responsable"], "Luis Flores")
        self.assertEqual(self.client.get(reverse("pedidos:personal_orden", args=["OA-0013"])).status_code, 200)

    def test_sin_adelanto_no_se_envia_a_fabricar(self):
        url = reverse("pedidos:personal_accion", args=["OA-0013"])
        self.client.post(url, {"accion": "enviar_laboratorio", "laboratorio": opciones.laboratorios()[1]})
        self.assertEqual(guardado("OA-0013")["estado"], "recibido")

    def test_pago_adelanto_y_saldo(self):
        url = reverse("pedidos:personal_accion", args=["OA-0013"])
        pago = guardado("OA-0013")["pago"]
        self.assertEqual(pago["estado"], "falta_adelanto")
        self.assertEqual(pago["adelanto"] + pago["saldo"], pago["total"])
        # El saldo no se puede registrar antes del adelanto
        self.client.post(url, {"accion": "pago_saldo", "medio": "Efectivo"})
        self.assertEqual(guardado("OA-0013")["pago"]["estado"], "falta_adelanto")
        self.client.post(url, {"accion": "pago_adelanto", "medio": "Transferencia"})
        self.assertEqual(guardado("OA-0013")["pago"]["estado"], "falta_saldo")
        self.client.post(url, {"accion": "pago_saldo", "medio": "Efectivo"})
        self.assertEqual(guardado("OA-0013")["pago"]["estado"], "pagado")

    def test_filtro_por_cobrar(self):
        respuesta = self.client.get(reverse("pedidos:personal_lista") + "?estado=por_cobrar")
        self.assertContains(respuesta, "OA-0013")
        self.assertContains(respuesta, "Seña pendiente")

    def test_listo_y_reasignar_orden(self):
        url = reverse("pedidos:personal_accion", args=["OA-0009"])
        self.client.post(url, {"accion": "orden", "responsable": "Luis Flores",
                               "laboratorio": opciones.laboratorios()[0], "observaciones": "Urgente"})
        self.client.post(url, {"accion": "listo"})
        pedido = guardado("OA-0009")
        self.assertEqual(pedido["estado"], "listo")
        self.assertEqual(pedido["orden"]["responsable"], "Luis Flores")
        self.assertIn("Reasignada a Luis Flores", [p["texto"] for p in pedido["orden"]["historial"]])

    def test_listo_avisa_al_cliente_por_correo(self):
        """HU19: al quedar listo, el cliente recibe dónde y cuándo retirar."""
        self.client.post(reverse("pedidos:personal_accion", args=["OA-0009"]), {"accion": "listo"})
        self.assertEqual(len(mail.outbox), 1)
        correo = mail.outbox[0]
        self.assertEqual(correo.to, [cuenta("33.333.333-3").email])
        self.assertIn("OA-0009", correo.subject)
        self.assertIn("cédula de identidad", correo.body)
        self.assertIn(reverse("pedidos:detalle", args=["OA-0009"]), correo.body)
        self.assertIn("Al retirar pagas el saldo", correo.body)       # particular: pago 50/50

    def test_si_el_correo_falla_el_pedido_queda_listo_y_se_anota(self):
        with override_settings(EMAIL_BACKEND="django.core.mail.backends.smtp.EmailBackend",
                               EMAIL_HOST="localhost", EMAIL_PORT=1, EMAIL_TIMEOUT=1):
            self.client.post(reverse("pedidos:personal_accion", args=["OA-0009"]), {"accion": "listo"})
        pedido = guardado("OA-0009")
        self.assertEqual(pedido["estado"], "listo")
        self.assertIn("No se pudo enviar el correo de aviso", pedido["historial"][-1]["texto"])

    def test_accion_que_no_corresponde_no_cambia_nada(self):
        self.client.post(reverse("pedidos:personal_accion", args=["OA-0001"]), {"accion": "listo"})
        self.assertEqual(guardado("OA-0001")["estado"], "retirado")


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
class PedidoEmpresaPruebas(ConCarpeta):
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
        pedido = presentar.pedidos_del_cliente(self.encargado)[0]
        self.assertIn(pedido["numero"], mail.outbox[-1].subject)        # también le llega por correo
        self.assertTrue(pedido["grupal"])
        self.assertEqual(len(pedido["trabajadores"]), 2)
        self.assertEqual(pedido["factura"]["rut"], "76.086.428-5")
        guardado = Pedido.objects.get()                                   # también en la base
        self.assertEqual((guardado.numero, guardado.tipo_cliente, guardado.total), (pedido["numero"], "empresa", 50000))
        self.assertEqual(guardado.metodo_firma, "casilla")
        self.assertEqual(guardado.lineas.count(), 2)                    # una línea por trabajador
        self.assertEqual(list(guardado.lineas.values_list("trabajador_rut", flat=True)), ["11.111.111-1", "22.222.222-2"])

    def test_la_factura_del_pedido_no_cambia_si_la_empresa_cambia_sus_datos(self):
        self.client.post(reverse("pedidos:empresa"), self.fila(0, "Juan Pérez", "11.111.111-1"))
        self.client.post(reverse("pedidos:empresa_resumen"), {"acepto": "1"})
        guardado = Pedido.objects.get()
        self.assertEqual((guardado.factura_rut, guardado.factura_razon_social), ("76.086.428-5", "Constructora Andes SpA"))
        DatosEmpresa.objects.filter(usuario=self.encargado).update(razon_social="Nombre nuevo SpA")
        factura = presentar.pedidos_del_cliente(self.encargado)[0]["factura"]
        self.assertEqual((factura["razon_social"], factura["giro"]), ("Constructora Andes SpA", "Construcción"))

    def test_rut_repetido_o_invalido_no_avanza(self):
        datos = {**self.fila(0, "Juan Pérez", "11.111.111-1"), **self.fila(1, "Otro", "11.111.111-1"),
                 **self.fila(2, "Sin RUT", "123")}
        respuesta = self.client.post(reverse("pedidos:empresa"), datos)
        self.assertContains(respuesta, "Este RUT ya está en la lista.")
        self.assertContains(respuesta, "Revisa el RUT del trabajador.")

    def test_con_graduacion_pide_receta(self):
        datos = self.fila(0, "Juan Pérez", "11.111.111-1", graduacion="1", cristal="monofocal")
        self.assertContains(self.client.post(reverse("pedidos:empresa"), datos), "Elige una foto (JPG o PNG) o un PDF")

        receta = SimpleUploadedFile("receta.pdf", PDF_PRUEBA, content_type="application/pdf")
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


class SenaClientePruebas(ConDatosDelScript):
    """El cliente elige cómo pagar la seña del 50 % (pagar en la óptica o subir el comprobante)."""

    def setUp(self):
        super().setUp()
        self.cliente = cuenta("33.333.333-3")                 # OA-0013: particular, seña pendiente
        self.client.force_login(self.cliente)
        self.url = reverse("pedidos:pago", args=["OA-0013"])

    def pago(self):
        return guardado("OA-0013")["pago"]

    def test_muestra_opciones_y_plazo(self):
        respuesta = self.client.get(reverse("pedidos:detalle", args=["OA-0013"]))
        self.assertContains(respuesta, "Pagaré en la óptica")
        self.assertContains(respuesta, "Pagar por transferencia")
        self.assertContains(respuesta, self.pago()["limite"])

    def test_pagare_en_la_optica_queda_en_el_historial(self):
        self.client.post(self.url, {"accion": "presencial"})
        pedido = guardado("OA-0013")
        self.assertEqual(pedido["pago"]["metodo"], "presencial")
        paso = next(p for p in pedido["historial"] if p["estado"] == "pago_presencial")
        self.assertIn("en la óptica", paso["texto"])

    def test_subir_comprobante(self):
        archivo = SimpleUploadedFile("comprobante.pdf", PDF_PRUEBA, content_type="application/pdf")
        self.client.post(self.url, {"accion": "comprobante", "comprobante": archivo})
        self.assertEqual(self.pago()["metodo"], "transferencia")
        self.assertEqual(self.client.get(reverse("pedidos:comprobante", args=["OA-0013"])).status_code, 200)
        # El personal registra la seña: se completa el mismo Pago y conserva el comprobante
        self.client.force_login(cuenta("22.222.222-2"))
        self.client.post(reverse("pedidos:personal_accion", args=["OA-0013"]), {"accion": "pago_adelanto", "medio": "Transferencia"})
        sena = Pedido.objects.get(pk=13).pagos.get()
        self.assertTrue(sena.recibido)
        self.assertEqual(sena.registrado_por, "Trabajador Prueba")
        self.assertTrue(sena.comprobante)

    def test_comprobante_con_extension_no_permitida(self):
        archivo = SimpleUploadedFile("virus.exe", b"MZ", content_type="application/octet-stream")
        self.client.post(self.url, {"accion": "comprobante", "comprobante": archivo})
        self.assertEqual(self.pago()["comprobante"], "")

    def test_otro_cliente_no_ve_el_comprobante(self):
        archivo = SimpleUploadedFile("comprobante.pdf", PDF_PRUEBA, content_type="application/pdf")
        self.client.post(self.url, {"accion": "comprobante", "comprobante": archivo})
        otro = get_user_model().objects.create_user(username="12.345.678-5", password="x", rol="cliente", email="o@c.cl")
        self.client.force_login(otro)
        self.assertEqual(self.client.get(reverse("pedidos:comprobante", args=["OA-0013"])).status_code, 404)

    def test_plazo_de_cinco_dias_habiles(self):
        from datetime import date
        self.assertEqual(presentar.sumar_dias_habiles(date(2026, 11, 13), 5), date(2026, 11, 20))   # viernes -> viernes


class IvaPruebas(ConDatosDelScript):
    """Los precios ya traen el IVA: se aclara junto al Total y a la empresa se le desglosa."""

    def test_el_total_dice_iva_incluido(self):
        self.client.force_login(cuenta("11.111.111-1"))
        respuesta = self.client.get(reverse("pedidos:personal_detalle", args=["OA-0013"]))
        self.assertContains(respuesta, "IVA incluido")
        self.client.force_login(cuenta("33.333.333-3"))        # el detalle para imprimir es del cliente
        impreso = self.client.get(reverse("pedidos:imprimir", args=["OA-0013"]))
        self.assertContains(impreso, "Total (IVA incluido)")

    def test_la_empresa_ve_neto_e_iva(self):
        self.client.force_login(cuenta("76.123.456-0"))
        impreso = self.client.get(reverse("pedidos:imprimir", args=["OA-0010"]))
        self.assertContains(impreso, "IVA (19 %)")
        self.assertContains(impreso, "Neto")


class DatosOpticaPruebas(ConDatosDelScript):
    """La boleta y la nota guardadas se ven como texto, con "Editar datos"."""

    def test_guardados_se_ven_como_texto(self):
        self.client.force_login(cuenta("11.111.111-1"))
        url = reverse("pedidos:personal_detalle", args=["OA-0013"])
        self.assertContains(self.client.get(url), "datos-optica--vacio")           # sin datos: formulario abierto
        self.client.post(reverse("pedidos:personal_accion", args=["OA-0013"]),
                         {"accion": "datos", "boleta": "B-234", "notas": ""})
        respuesta = self.client.get(url)
        self.assertContains(respuesta, "<dd>B-234</dd>", html=True)
        self.assertNotContains(respuesta, "datos-optica--vacio")                   # con datos: "Editar datos"
        # Un pedido particular no habla de la autorización del sindicato
        self.assertNotContains(respuesta, "Va en la autorización de descuento del sindicato")


class AvisosClientePruebas(ConDatosDelScript):
    """Cada cambio de estado avisa por correo, y el personal puede avisar por WhatsApp."""

    def test_numero_para_whatsapp(self):
        from apps.pedidos.whatsapp import numero_whatsapp
        self.assertEqual(numero_whatsapp("+56 9 9876 1823"), "56998761823")
        self.assertEqual(numero_whatsapp("998761823"), "56998761823")
        self.assertEqual(numero_whatsapp("552123456"), "")          # fijo: no tiene WhatsApp
        self.assertEqual(numero_whatsapp(""), "")

    def test_boton_avisar_por_whatsapp(self):
        self.client.force_login(cuenta("11.111.111-1"))
        respuesta = self.client.get(reverse("pedidos:personal_detalle", args=["OA-0013"]))
        self.assertContains(respuesta, "Avisar por WhatsApp")
        self.assertContains(respuesta, "https://wa.me/56900000003?text=")
        self.assertContains(respuesta, "OA-0013")

    def test_enviar_a_laboratorio_avisa_por_correo(self):
        from django.core import mail
        self.client.force_login(cuenta("11.111.111-1"))
        # OA-0011 (convenio, sin seña): ya autorizado en el script
        pedido = Pedido.objects.get(pk=11)
        pedido.estado = "recibido"
        pedido.save(update_fields=["estado"])
        mail.outbox.clear()
        self.client.post(reverse("pedidos:personal_accion", args=["OA-0011"]),
                         {"accion": "enviar_laboratorio", "laboratorio": opciones_laboratorio()})
        self.assertEqual(Pedido.objects.get(pk=11).estado, "en_laboratorio")
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("se están fabricando", mail.outbox[0].subject)


def opciones_laboratorio():
    from apps.pedidos import opciones
    return opciones.laboratorios()[0]
