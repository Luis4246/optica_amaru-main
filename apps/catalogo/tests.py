"""Pruebas del módulo catalogo."""

import tempfile
from io import BytesIO

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.forms import inlineformset_factory, modelform_factory
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from apps.usuarios.models import Usuario

from .forms import ArmazonVarianteForm
from .models import Armazon, ArmazonVariante
from .validadores import TAMANO_MAXIMO_MB, validar_tamano_foto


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
