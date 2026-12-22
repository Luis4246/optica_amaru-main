"""Pruebas del módulo catalogo."""

import tempfile
from datetime import timedelta
from io import BytesIO

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.forms import inlineformset_factory, modelform_factory
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from apps.usuarios.models import Usuario

from .forms import ArmazonVarianteForm
from .models import Armazon, ArmazonVariante, Banner, Certificacion
from .validadores import TAMANO_MAXIMO_MB, validar_tamano_foto
from apps.nucleo.archivos_prueba import PDF_PRUEBA


def imagen_png(nombre="foto.png"):
    """Imagen real de 1 píxel."""
    contenido = BytesIO()
    Image.new("RGB", (1, 1)).save(contenido, "PNG")
    return SimpleUploadedFile(nombre, contenido.getvalue(), content_type="image/png")


class PaginasPruebas(TestCase):
    """Permisos de las páginas del módulo."""

    def setUp(self):
        self.armazon = Armazon.objects.create(modelo="Andes", tipo_uso="seguridad", precio=25000)
        self.rutas = [
            reverse("catalogo:administrar"),
            reverse("catalogo:nuevo"),
            reverse("catalogo:editar", args=[self.armazon.pk]),
        ]

    def test_listado_es_publico(self):
        self.assertEqual(self.client.get(reverse("catalogo:listado")).status_code, 200)

    def test_sin_sesion_no_entra(self):
        for url in self.rutas:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 302)

    def test_solo_la_gerente_entra(self):
        for rol, rut, esperado in [("trabajador", "22.222.222-2", 302), ("cliente", "33.333.333-3", 302), ("gerente", "11.111.111-1", 200)]:
            self.client.force_login(Usuario.objects.create_user(username=rut, email=f"{rol}@ejemplo.cl", rol=rol))
            for url in self.rutas:
                with self.subTest(rol=rol, url=url):
                    self.assertEqual(self.client.get(url).status_code, esperado)

    def test_trabajador_no_cambia_el_estado(self):
        self.client.force_login(Usuario.objects.create_user(username="22.222.222-2", email="t@ejemplo.cl", rol="trabajador"))
        self.client.post(reverse("catalogo:estado", args=[self.armazon.pk]))
        self.armazon.refresh_from_db()
        self.assertTrue(self.armazon.activo)


class AccesoGerenciaPruebas(TestCase):
    """solo_gerente manda al login del personal; se usa en estos tres módulos."""

    def setUp(self):
        self.rutas = [reverse("catalogo:administrar"), reverse("personal:listado"), reverse("convenios:listado")]
        self.login_personal = reverse("usuarios:ingresar_personal")

    def test_sin_sesion_va_al_login_del_personal(self):
        for url in self.rutas:
            with self.subTest(url=url):
                self.assertRedirects(self.client.get(url), f"{self.login_personal}?next={url}")

    def test_trabajador_vuelve_a_su_panel(self):
        self.client.force_login(Usuario.objects.create_user(username="22.222.222-2", email="t@ejemplo.cl", rol="trabajador"))
        for url in self.rutas:
            with self.subTest(url=url):
                self.assertRedirects(self.client.get(url, follow=True), reverse("usuarios:inicio_trabajador"))

    def test_cliente_ve_el_login_del_personal_sin_bucle(self):
        self.client.force_login(Usuario.objects.create_user(username="33.333.333-3", email="c@ejemplo.cl", rol="cliente"))
        for url in self.rutas:
            with self.subTest(url=url):
                respuesta = self.client.get(url, follow=True)
                self.assertEqual(respuesta.status_code, 200)
                self.assertTemplateUsed(respuesta, "usuarios/ingresar_personal.html")


@override_settings(MEDIA_ROOT=tempfile.mkdtemp())
class AdministrarPruebas(TestCase):
    """Agregar, editar y desactivar armazones (HU35)."""

    def setUp(self):
        self.client.force_login(Usuario.objects.create_user(username="11.111.111-1", email="g@ejemplo.cl", rol="gerente"))
        Certificacion.objects.create(nombre="ANSI Z87.1")      # se elige de la lista al guardar un armazón
        self.armazon = Armazon.objects.create(modelo="Andes", tipo_uso="seguridad", precio=25000)
        self.variante = ArmazonVariante.objects.create(armazon=self.armazon, color="Negro", talla="M", stock=4)

    def datos(self, filas, guardada=None, **cambios):
        """Datos del formulario; si hay una variante guardada, llega en la primera fila."""
        datos = {
            "modelo": "Atacama",
            "tipo_uso": "seguridad",
            "certificacion": "ANSI Z87.1",
            "precio": 28990,
            "variantes-TOTAL_FORMS": len(filas),
            "variantes-INITIAL_FORMS": 1 if guardada else 0,
            "variantes-MIN_NUM_FORMS": 1,
            "variantes-MAX_NUM_FORMS": 1000,
        }
        if guardada:
            datos["variantes-0-id"] = guardada.pk
        for i, (color, talla, stock) in enumerate(filas):
            datos.update({f"variantes-{i}-color": color, f"variantes-{i}-talla": talla, f"variantes-{i}-stock": stock})
        datos.update(cambios)
        return datos

    def test_listado_muestra_inactivos_y_stock(self):
        Armazon.objects.create(modelo="Patagonia", tipo_uso="optico", precio=52990, activo=False)
        armazones = self.client.get(reverse("catalogo:administrar")).context["armazones"]
        self.assertTrue(armazones.filter(modelo="Patagonia").exists())
        self.assertEqual(armazones.get(modelo="Andes").stock_total, 4)

    def modelos_filtrados(self, **filtros):
        """Modelos que quedan en administrar con esos filtros GET."""
        respuesta = self.client.get(reverse("catalogo:administrar"), filtros)
        return [armazon.modelo for armazon in respuesta.context["armazones"]]

    def test_filtros_de_administrar(self):
        # Andes (setUp): seguridad, activo y con stock 4.
        # Patagonia: óptico, inactivo y solo con una variante agotada.
        # Sin Variantes: Sum devuelve NULL y debe contar como sin stock.
        patagonia = Armazon.objects.create(modelo="Patagonia", tipo_uso="optico", precio=52990, activo=False)
        ArmazonVariante.objects.create(armazon=patagonia, color="Gris", talla="L", stock=0)
        Armazon.objects.create(modelo="Sin Variantes", tipo_uso="seguridad", precio=10000)

        casos = [
            ({}, ["Andes", "Patagonia", "Sin Variantes"]),
            ({"tipo": "optico"}, ["Patagonia"]),
            ({"tipo": "seguridad"}, ["Andes", "Sin Variantes"]),
            ({"estado": "activo"}, ["Andes", "Sin Variantes"]),
            ({"estado": "inactivo"}, ["Patagonia"]),
            ({"estado": "otro"}, ["Andes", "Patagonia", "Sin Variantes"]),
            ({"stock": "con"}, ["Andes"]),
            ({"stock": "sin"}, ["Patagonia", "Sin Variantes"]),
            ({"q": "pata"}, ["Patagonia"]),
            ({"q": "  ANDES "}, ["Andes"]),
            ({"q": "no existe"}, []),
            ({"tipo": "seguridad", "estado": "activo", "stock": "sin"}, ["Sin Variantes"]),
        ]
        for filtros, esperado in casos:
            with self.subTest(filtros=filtros):
                self.assertEqual(self.modelos_filtrados(**filtros), esperado)

    def test_sin_variantes_el_stock_total_es_cero(self):
        Armazon.objects.create(modelo="Sin Variantes", tipo_uso="seguridad", precio=10000)
        armazones = self.client.get(reverse("catalogo:administrar")).context["armazones"]
        self.assertEqual(armazones.get(modelo="Sin Variantes").stock_total, 0)

    def test_filtros_se_conservan_en_la_pagina(self):
        respuesta = self.client.get(reverse("catalogo:administrar"), {"q": "andes", "tipo": "seguridad", "estado": "activo", "stock": "con"})
        self.assertContains(respuesta, 'value="andes"')
        self.assertContains(respuesta, '<option value="seguridad" selected>', html=False)
        self.assertContains(respuesta, '<option value="activo" selected>', html=False)
        self.assertContains(respuesta, '<option value="con" selected>', html=False)
        self.assertContains(respuesta, "Quitar filtros")

    def test_mensaje_cuando_los_filtros_no_encuentran_nada(self):
        respuesta = self.client.get(reverse("catalogo:administrar"), {"q": "no existe"})
        self.assertContains(respuesta, "No hay armazones con esos filtros")
        self.assertNotContains(respuesta, "El catálogo está vacío")

    def test_mensaje_cuando_el_catalogo_esta_vacio(self):
        Armazon.objects.all().delete()
        respuesta = self.client.get(reverse("catalogo:administrar"))
        self.assertContains(respuesta, "El catálogo está vacío")
        self.assertNotContains(respuesta, "Quitar filtros")

    def test_formulario_recibe_sus_datos(self):
        contexto = self.client.get(reverse("catalogo:nuevo")).context
        self.assertFalse(contexto["editando"])
        self.assertEqual(len(contexto["variantes"].forms), 3)

        contexto = self.client.get(reverse("catalogo:editar", args=[self.armazon.pk])).context
        self.assertTrue(contexto["editando"])
        self.assertEqual(contexto["form"].instance, self.armazon)

    def test_crear_con_foto_y_variantes(self):
        datos = self.datos([("azul", "m", 5), ("Gris", "L", 0)], foto=imagen_png())
        respuesta = self.client.post(reverse("catalogo:nuevo"), datos)
        self.assertRedirects(respuesta, reverse("catalogo:administrar"))
        armazon = Armazon.objects.get(modelo="Atacama")
        self.assertTrue(armazon.activo)
        self.assertTrue(armazon.foto.name.startswith("armazones/"))
        self.assertEqual(
            sorted(armazon.variantes.values_list("color", "talla", "stock")),
            [("Azul", "M", 5), ("Gris", "L", 0)],
        )

    def test_crear_sin_variantes_no_guarda(self):
        respuesta = self.client.post(reverse("catalogo:nuevo"), self.datos([("", "", "")]))
        self.assertEqual(respuesta.status_code, 200)
        self.assertFalse(Armazon.objects.filter(modelo="Atacama").exists())

    def test_foto_invalida_no_guarda(self):
        falsa = SimpleUploadedFile("foto.png", b"esto no es una imagen")
        respuesta = self.client.post(reverse("catalogo:nuevo"), self.datos([("Azul", "M", 1)], foto=falsa))
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn("foto", respuesta.context["form"].errors)
        self.assertFalse(Armazon.objects.filter(modelo="Atacama").exists())

    def test_editar_cambia_datos_y_agrega_variante(self):
        url = reverse("catalogo:editar", args=[self.armazon.pk])
        datos = self.datos([("Negro", "M", 9), ("Rojo", "S", 2)], self.variante, modelo="Andes", precio=30000)
        self.assertRedirects(self.client.post(url, datos), reverse("catalogo:administrar"))
        self.armazon.refresh_from_db()
        self.variante.refresh_from_db()
        self.assertEqual(self.armazon.precio, 30000)
        self.assertEqual(self.variante.stock, 9)
        self.assertEqual(self.armazon.variantes.count(), 2)

    def test_editar_conserva_la_foto(self):
        self.armazon.foto = imagen_png()
        self.armazon.save()
        nombre = self.armazon.foto.name
        url = reverse("catalogo:editar", args=[self.armazon.pk])
        self.client.post(url, self.datos([("Negro", "M", 4)], self.variante, modelo="Andes"))
        self.armazon.refresh_from_db()
        self.assertEqual(self.armazon.foto.name, nombre)

    def test_variante_repetida_muestra_error(self):
        url = reverse("catalogo:editar", args=[self.armazon.pk])
        datos = self.datos([("Negro", "M", 4), ("negro", "m", 1)], self.variante, modelo="Andes")
        respuesta = self.client.post(url, datos)
        self.assertEqual(respuesta.status_code, 200)
        self.assertTrue(respuesta.context["variantes"].non_form_errors())
        self.assertEqual(self.armazon.variantes.count(), 1)

    def test_desactivar_y_activar(self):
        url = reverse("catalogo:estado", args=[self.armazon.pk])

        self.client.post(url)
        self.armazon.refresh_from_db()
        self.assertFalse(self.armazon.activo)
        self.assertTrue(Armazon.objects.filter(pk=self.armazon.pk).exists())

        self.client.post(url)
        self.armazon.refresh_from_db()
        self.assertTrue(self.armazon.activo)

    def test_estado_no_cambia_por_get(self):
        respuesta = self.client.get(reverse("catalogo:estado", args=[self.armazon.pk]))
        self.assertEqual(respuesta.status_code, 405)

    def test_armazon_inexistente(self):
        self.assertEqual(self.client.get(reverse("catalogo:editar", args=[99999])).status_code, 404)


class ListadoPruebas(TestCase):
    """Catálogo público con sus filtros (HU34). Se prueba sin iniciar sesión."""

    def setUp(self):
        self.andes = Armazon.objects.create(modelo="Andes", tipo_uso="seguridad", precio=32990)
        ArmazonVariante.objects.create(armazon=self.andes, color="Negro", talla="M", stock=2)
        ArmazonVariante.objects.create(armazon=self.andes, color="Negro", talla="L", stock=0)
        ArmazonVariante.objects.create(armazon=self.andes, color="Gris", talla="S", stock=1)

        self.austral = Armazon.objects.create(modelo="Austral", tipo_uso="optico", precio=39990)
        ArmazonVariante.objects.create(armazon=self.austral, color="Rojo", talla="M", stock=0)

        inactivo = Armazon.objects.create(modelo="Patagonia", tipo_uso="optico", precio=52990, activo=False)
        ArmazonVariante.objects.create(armazon=inactivo, color="Azul", talla="XL", stock=5)

    def modelos(self, **filtros):
        """Modelos que muestra el catálogo con los filtros indicados."""
        respuesta = self.client.get(reverse("catalogo:listado"), filtros)
        return [armazon.modelo for armazon in respuesta.context["armazones"]]

    def test_solo_muestra_activos(self):
        self.assertEqual(self.modelos(), ["Andes", "Austral"])

    def test_muestra_los_que_no_tienen_stock(self):
        armazones = self.client.get(reverse("catalogo:listado")).context["armazones"]
        self.assertEqual({a.modelo: a.tiene_stock() for a in armazones}, {"Andes": True, "Austral": False})

    def test_filtra_por_tipo(self):
        self.assertEqual(self.modelos(tipo="optico"), ["Austral"])

    def test_filtra_por_color_sin_repetir(self):
        # Andes tiene dos variantes de color negro y debe aparecer una sola vez.
        self.assertEqual(self.modelos(color="Negro"), ["Andes"])

    def test_filtra_por_talla(self):
        self.assertEqual(self.modelos(talla="M"), ["Andes", "Austral"])

    def test_color_y_talla_son_de_la_misma_variante(self):
        self.assertEqual(self.modelos(color="Gris", talla="S"), ["Andes"])
        self.assertEqual(self.modelos(color="Gris", talla="M"), [])

    def test_filtros_combinados_y_sin_resultados(self):
        self.assertEqual(self.modelos(tipo="optico", color="Negro"), [])

    def test_no_muestra_un_inactivo_al_filtrar(self):
        self.assertEqual(self.modelos(color="Azul"), [])

    def test_las_opciones_no_incluyen_inactivos_ni_repetidos(self):
        contexto = self.client.get(reverse("catalogo:listado")).context
        self.assertEqual(list(contexto["colores"]), ["Gris", "Negro", "Rojo"])
        self.assertEqual(list(contexto["tallas"]), ["L", "M", "S"])

    def test_conserva_lo_que_eligio_el_cliente(self):
        contexto = self.client.get(reverse("catalogo:listado"), {"tipo": "optico", "talla": "M"}).context
        self.assertEqual((contexto["tipo"], contexto["color"], contexto["talla"]), ("optico", "", "M"))

    def test_stock_no_hace_una_consulta_por_armazon(self):
        armazones = list(self.client.get(reverse("catalogo:listado")).context["armazones"])
        with self.assertNumQueries(0):
            for armazon in armazones:
                armazon.tiene_stock()


class ArmazonPruebas(TestCase):
    """Reglas de los armazones y sus variantes (HU34, HU35)."""

    def setUp(self):
        self.armazon = Armazon.objects.create(modelo="Andes", tipo_uso="seguridad", precio=25000)

    def test_activo_por_defecto(self):
        self.assertTrue(self.armazon.activo)

    def test_precio_con_formato_chileno(self):
        self.assertEqual(self.armazon.precio_clp(), "$25.000")

    def test_tiene_stock(self):
        self.assertFalse(self.armazon.tiene_stock())

        variante = ArmazonVariante.objects.create(armazon=self.armazon, color="Negro", talla="M", stock=0)
        self.assertFalse(self.armazon.tiene_stock())

        variante.stock = 3
        variante.save()
        self.assertTrue(self.armazon.tiene_stock())

    def formset(self, filas, guardada=None):
        """Formset de variantes, como al guardar la ficha del armazón.

        Si hay una variante guardada, llega en la primera fila, igual que en la ficha.
        """
        Formset = inlineformset_factory(Armazon, ArmazonVariante, form=ArmazonVarianteForm)
        datos = {"variantes-TOTAL_FORMS": len(filas), "variantes-INITIAL_FORMS": 1 if guardada else 0}
        if guardada:
            datos["variantes-0-id"] = guardada.pk
        for i, (color, talla) in enumerate(filas):
            datos.update({f"variantes-{i}-color": color, f"variantes-{i}-talla": talla, f"variantes-{i}-stock": 1})
        return Formset(datos, instance=self.armazon)

    def test_color_y_talla_se_normalizan(self):
        formset = self.formset([("  nEGRO ", " m ")])
        self.assertTrue(formset.is_valid())
        variante = formset.save()[0]
        self.assertEqual(variante.color, "Negro")
        self.assertEqual(variante.talla, "M")

    def test_variante_repetida_en_el_mismo_guardado(self):
        self.assertFalse(self.formset([("negro", "M"), ("Negro", "m")]).is_valid())

    def test_variante_ya_guardada_se_rechaza(self):
        guardada = ArmazonVariante.objects.create(armazon=self.armazon, color="Negro", talla="M", stock=1)
        self.assertFalse(self.formset([("Negro", "M"), (" negro", "m")], guardada).is_valid())

    def test_modelo_repetido_se_rechaza(self):
        with self.assertRaises(ValidationError):
            Armazon(modelo="Andes", tipo_uso="optico", precio=30000).full_clean()


class FotoArmazonPruebas(TestCase):
    """Validación de las fotos con un formulario, como al subirlas (HU35)."""

    def formulario(self, foto):
        """Formulario del modelo con datos válidos y la foto indicada."""
        Formulario = modelform_factory(Armazon, fields=["modelo", "tipo_uso", "precio", "foto"])
        datos = {"modelo": "Andes", "tipo_uso": "seguridad", "precio": 25000}
        return Formulario(datos, {"foto": foto})

    def imagen(self, nombre="foto.png", formato="PNG"):
        """Imagen real de 1 píxel."""
        contenido = BytesIO()
        Image.new("RGB", (1, 1)).save(contenido, formato)
        return SimpleUploadedFile(nombre, contenido.getvalue())

    def test_acepta_png_y_jpg(self):
        self.assertTrue(self.formulario(self.imagen()).is_valid())
        self.assertTrue(self.formulario(self.imagen("foto.jpg", "JPEG")).is_valid())

    def test_rechaza_otro_formato(self):
        formulario = self.formulario(self.imagen("foto.gif", "GIF"))
        self.assertIn("foto", formulario.errors)

    def test_rechaza_archivo_que_no_es_imagen(self):
        formulario = self.formulario(SimpleUploadedFile("foto.png", b"esto no es una imagen"))
        self.assertIn("foto", formulario.errors)

    def test_rechaza_foto_muy_pesada(self):
        with self.assertRaises(ValidationError):
            validar_tamano_foto(SimpleUploadedFile("foto.png", b"x" * (TAMANO_MAXIMO_MB * 1024 * 1024 + 1)))


class CertificacionesPruebas(TestCase):
    """La gerente carga las certificaciones y se eligen de una lista en el armazón."""

    def setUp(self):
        self.client.force_login(Usuario.objects.create_user(username="11.111.111-1", email="g@ejemplo.cl", rol="gerente"))
        self.ansi = Certificacion.objects.create(nombre="ANSI Z87.1")
        self.armazon = Armazon.objects.create(modelo="Andes", tipo_uso="seguridad", precio=25000,
                                              certificacion="ANSI Z87.1")

    def test_agregar_y_no_repetir(self):
        url = reverse("catalogo:certificaciones")
        self.client.post(url, {"nombre": "ISO 12312-1", "detalle": "Lentes de sol"})
        self.assertTrue(Certificacion.objects.filter(nombre="ISO 12312-1").exists())
        respuesta = self.client.post(url, {"nombre": "iso 12312-1"})
        self.assertContains(respuesta, "ya está en la lista")
        self.assertEqual(Certificacion.objects.count(), 2)

    def test_el_armazon_la_elige_de_la_lista(self):
        Certificacion.objects.create(nombre="Vieja", activa=False)
        campo = self.client.get(reverse("catalogo:nuevo")).context["form"].fields["certificacion"]
        opciones = [valor for valor, _ in campo.choices]
        self.assertIn("ANSI Z87.1", opciones)
        self.assertNotIn("Vieja", opciones)                    # la desactivada no se ofrece
        self.assertIn("", opciones)                            # "Sin certificación"

    def test_cambiar_el_nombre_cambia_los_armazones(self):
        self.client.post(reverse("catalogo:certificacion_editar", args=[self.ansi.pk]),
                         {f"c{self.ansi.pk}-nombre": "ANSI Z87.1-2020", f"c{self.ansi.pk}-detalle": ""})
        self.armazon.refresh_from_db()
        self.assertEqual(self.armazon.certificacion, "ANSI Z87.1-2020")

    def test_solo_se_elimina_si_nadie_la_usa(self):
        self.client.post(reverse("catalogo:certificacion_eliminar", args=[self.ansi.pk]))
        self.assertTrue(Certificacion.objects.filter(pk=self.ansi.pk).exists())     # la usa Andes
        libre = Certificacion.objects.create(nombre="ISO 12312-1")
        self.client.post(reverse("catalogo:certificacion_eliminar", args=[libre.pk]))
        self.assertFalse(Certificacion.objects.filter(pk=libre.pk).exists())

    def test_desactivar(self):
        self.client.post(reverse("catalogo:certificacion_estado", args=[self.ansi.pk]))
        self.ansi.refresh_from_db()
        self.assertFalse(self.ansi.activa)

    def test_documento_opcional(self):
        """Se puede adjuntar el PDF de la norma; un archivo que no es PDF se rechaza."""
        with tempfile.TemporaryDirectory() as carpeta, override_settings(MEDIA_ROOT=carpeta):
            pdf = SimpleUploadedFile("iso.pdf", PDF_PRUEBA, content_type="application/pdf")
            self.client.post(reverse("catalogo:certificaciones"), {"nombre": "ISO 12312-1", "archivo": pdf})
            iso = Certificacion.objects.get(nombre="ISO 12312-1")
            self.assertTrue(iso.archivo.name.startswith("certificaciones/"))
            self.assertContains(self.client.get(reverse("catalogo:certificaciones")), "Ver documento")
            falso = SimpleUploadedFile("otro.pdf", b"MZ no soy un pdf", content_type="application/pdf")
            respuesta = self.client.post(reverse("catalogo:certificaciones"), {"nombre": "Otra", "archivo": falso})
            self.assertContains(respuesta, "no es un PDF, JPG o PNG válido")
            self.assertFalse(Certificacion.objects.filter(nombre="Otra").exists())



@override_settings(MEDIA_ROOT=tempfile.mkdtemp())
class BannersPruebas(TestCase):
    """La gerente sube banners de publicidad y los clientes los ven (inicio y catálogo)."""

    def setUp(self):
        self.gerente = Usuario.objects.create_user(username="11.111.111-1", email="g@ejemplo.cl", rol="gerente")
        self.client.force_login(self.gerente)
        self.url = reverse("catalogo:banners")

    def subir(self, **extra):
        datos = {"imagen": imagen_png("promo.png"), "texto": "20% en lentes de sol", "destino": "catalogo",
                 "ajuste": "llenar", "enfoque": "centro", "desde": "", "hasta": "", "posicion": ""}
        datos.update(extra)
        return self.client.post(self.url, datos)

    def test_subir_y_el_cliente_lo_ve(self):
        self.assertRedirects(self.subir(), self.url)
        banner = Banner.objects.get()
        self.assertEqual(banner.enlace, reverse("catalogo:listado"))
        cliente = Usuario.objects.create_user(username="33.333.333-3", email="c@ejemplo.cl", rol="cliente",
                                              tipo_cliente="particular", correo_verificado_en=timezone.now(),
                                              datos_personales_leidos_en=timezone.now(),
                                              datos_personales_version=settings.VERSION_AVISO_DATOS)
        self.client.force_login(cliente)
        respuesta = self.client.get(reverse("usuarios:inicio_cliente"))
        self.assertContains(respuesta, 'alt="20% en lentes de sol"')
        self.assertContains(respuesta, "banners__imagen--llenar banners__imagen--centro")
        self.assertContains(respuesta, f'href="{reverse("catalogo:listado")}" class="mosaico__casilla')
        self.assertNotContains(self.client.get(reverse("catalogo:listado")), "mosaico__casilla")   # ya no va en el catálogo
        # El trabajador también lo ve en su panel, sin enlace
        self.client.force_login(Usuario.objects.create_user(username="22.222.222-2", email="t@ejemplo.cl", rol="trabajador"))
        panel = self.client.get(reverse("usuarios:inicio_trabajador"))
        self.assertContains(panel, 'alt="20% en lentes de sol"')
        self.assertContains(panel, '<div class="mosaico__casilla mosaico__casilla--grande"')

    def test_agregar_banner_desde_el_panel_abre_el_formulario(self):
        panel = self.client.get(reverse("usuarios:inicio_gerencia"))
        self.assertContains(panel, f'href="{self.url}?nuevo=1"')
        self.assertContains(self.client.get(self.url + "?nuevo=1"), '<details class="agregar-desplegable" open>')

    def test_solo_imagen_de_verdad(self):
        falsa = SimpleUploadedFile("promo.png", b"no soy una imagen", content_type="image/png")
        self.assertContains(self.subir(imagen=falsa), "no es un JPG o PNG válido")
        self.assertFalse(Banner.objects.exists())

    def test_fechas_al_reves_no_se_guardan(self):
        self.assertContains(self.subir(desde="2026-12-10", hasta="2026-12-01"), "no puede ser antes")

    def test_solo_se_ven_los_activos_y_vigentes(self):
        hoy = timezone.localdate()
        self.subir(texto="Vigente")
        self.subir(texto="Programado", desde=(hoy + timedelta(days=3)).isoformat())
        self.subir(texto="Terminado", hasta=(hoy - timedelta(days=1)).isoformat())
        self.subir(texto="Apagado")
        apagado = Banner.objects.get(texto="Apagado")
        self.client.post(reverse("catalogo:banner_estado", args=[apagado.pk]))
        self.assertEqual([b.texto for b in Banner.visibles()], ["Vigente"])

    def test_editar_sin_cambiar_la_imagen_y_eliminar(self):
        self.subir()
        banner = Banner.objects.get()
        imagen = banner.imagen.name
        self.client.post(reverse("catalogo:banner_editar", args=[banner.pk]),
                         {f"b{banner.pk}-texto": "Nuevo texto", f"b{banner.pk}-destino": "cita",
                          f"b{banner.pk}-ajuste": "completa", f"b{banner.pk}-enfoque": "arriba",
                          f"b{banner.pk}-desde": "", f"b{banner.pk}-hasta": "", f"b{banner.pk}-posicion": 1})
        banner.refresh_from_db()
        self.assertEqual((banner.texto, banner.imagen.name, banner.orden), ("Nuevo texto", imagen, 1))
        self.assertEqual((banner.ajuste, banner.enfoque), ("completa", "arriba"))
        self.client.post(reverse("catalogo:banner_eliminar", args=[banner.pk]))
        self.assertFalse(Banner.objects.exists())

    def posiciones(self):
        return list(Banner.objects.order_by("orden").values_list("texto", "orden"))

    def test_posicion_automatica_y_sin_repetir(self):
        self.subir(texto="A")
        self.subir(texto="B")                                  # sin posición: al final
        self.subir(texto="C", posicion=1)                      # al principio: A y B se corren
        self.assertEqual(self.posiciones(), [("C", 1), ("A", 2), ("B", 3)])
        b = Banner.objects.get(texto="B")
        self.client.post(reverse("catalogo:banner_editar", args=[b.pk]),
                         {f"b{b.pk}-texto": "B", f"b{b.pk}-destino": "", f"b{b.pk}-ajuste": "llenar",
                          f"b{b.pk}-enfoque": "centro", f"b{b.pk}-desde": "",
                          f"b{b.pk}-hasta": "", f"b{b.pk}-posicion": 2})
        self.assertEqual(self.posiciones(), [("C", 1), ("B", 2), ("A", 3)])
        self.client.post(reverse("catalogo:banner_eliminar", args=[Banner.objects.get(texto="C").pk]))
        self.assertEqual(self.posiciones(), [("B", 1), ("A", 2)])                 # suben un lugar

    def test_maximo_cinco_banners(self):
        for letra in "ABCDE":
            self.subir(texto=letra)
        pagina = self.client.get(self.url)
        self.assertContains(pagina, "el máximo")
        self.assertNotContains(pagina, "agregar-desplegable__boton")
        self.subir(texto="F")
        self.assertEqual(Banner.objects.count(), 5)

    def test_solo_la_gerente(self):
        self.client.force_login(Usuario.objects.create_user(username="22.222.222-2", email="t@ejemplo.cl", rol="trabajador"))
        self.subir()
        self.assertFalse(Banner.objects.exists())
