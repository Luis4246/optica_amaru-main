"""Pruebas del módulo convenios."""

from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.usuarios.models import Usuario

from .models import Convenio


def crear_usuario(rol, rut, **campos):
    return Usuario.objects.create_user(username=rut, email=f"{rut}@ejemplo.cl", rol=rol, **campos)


class PermisosPruebas(TestCase):
    """Solo la gerente administra los convenios."""

    def setUp(self):
        convenio = Convenio.objects.create(empresa="Minera Sur", codigo="MINERA-2026", vigente_hasta=timezone.localdate())
        self.rutas = [
            reverse("convenios:listado"),
            reverse("convenios:nuevo"),
            reverse("convenios:editar", args=[convenio.pk]),
        ]

    def test_sin_sesion_no_entra(self):
        for url in self.rutas:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 302)

    def test_solo_la_gerente_entra(self):
        for rol, rut, esperado in [("trabajador", "22.222.222-2", 302), ("cliente", "33.333.333-3", 302), ("gerente", "11.111.111-1", 200)]:
            self.client.force_login(crear_usuario(rol, rut))
            for url in self.rutas:
                with self.subTest(rol=rol, url=url):
                    self.assertEqual(self.client.get(url).status_code, esperado)

    def test_trabajador_no_crea_convenios(self):
        self.client.force_login(crear_usuario("trabajador", "22.222.222-2"))
        datos = {"empresa": "Otra", "codigo": "OTRA", "vigente_hasta": "2030-01-01"}
        self.client.post(reverse("convenios:nuevo"), datos)
        self.assertEqual(Convenio.objects.count(), 1)


class GerenteTestCase(TestCase):
    """Sesión iniciada como gerente."""

    def setUp(self):
        self.gerente = crear_usuario("gerente", "11.111.111-1")
        self.client.force_login(self.gerente)
        self.hoy = timezone.localdate()


class ListadoPruebas(GerenteTestCase):
    """Listado y filtros."""

    def setUp(self):
        super().setUp()
        self.minera = Convenio.objects.create(empresa="Minera Sur", codigo="MINERA-2026", vigente_hasta=self.hoy)
        self.sindicato = Convenio.objects.create(empresa="Sindicato Norte", codigo="NORTE-1", vigente_hasta=self.hoy - timedelta(days=1))

    def empresas(self, **filtros):
        """Empresas que quedan en el listado con esos filtros GET."""
        respuesta = self.client.get(reverse("convenios:listado"), filtros)
        return [convenio.empresa for convenio in respuesta.context["convenios"]]

    def test_filtros(self):
        casos = [
            ({}, ["Minera Sur", "Sindicato Norte"]),
            ({"estado": "vigente"}, ["Minera Sur"]),    # vence hoy: sigue vigente
            ({"estado": "vencido"}, ["Sindicato Norte"]),
            ({"estado": "otro"}, ["Minera Sur", "Sindicato Norte"]),
            ({"q": "sindicato"}, ["Sindicato Norte"]),  # por empresa
            ({"q": "minera-20"}, ["Minera Sur"]),       # por código
            ({"q": "  NORTE "}, ["Sindicato Norte"]),
            ({"q": "no existe"}, []),
            ({"q": "sur", "estado": "vencido"}, []),
        ]
        for filtros, esperado in casos:
            with self.subTest(filtros=filtros):
                self.assertEqual(self.empresas(**filtros), esperado)

    def test_num_clientes(self):
        crear_usuario("cliente", "33.333.333-3", convenio=self.minera)
        crear_usuario("cliente", "44.444.444-4", convenio=self.minera)
        convenios = self.client.get(reverse("convenios:listado")).context["convenios"]
        self.assertEqual(convenios.get(pk=self.minera.pk).num_clientes, 2)
        self.assertEqual(convenios.get(pk=self.sindicato.pk).num_clientes, 0)

    def test_la_pagina_muestra_estado_y_filtros_elegidos(self):
        respuesta = self.client.get(reverse("convenios:listado"), {"q": "minera", "estado": "vigente"})
        self.assertContains(respuesta, 'value="minera"')
        self.assertContains(respuesta, '<option value="vigente" selected>')
        self.assertContains(respuesta, "MINERA-2026")
        self.assertContains(respuesta, "Quitar filtros")

    def test_mensaje_sin_resultados_y_sin_convenios(self):
        respuesta = self.client.get(reverse("convenios:listado"), {"q": "no existe"})
        self.assertContains(respuesta, "No hay convenios con esos filtros")
        Convenio.objects.all().delete()
        self.assertContains(self.client.get(reverse("convenios:listado")), "Aún no hay convenios")


class FormularioPruebas(GerenteTestCase):
    """Crear y editar."""

    def setUp(self):
        super().setUp()
        self.fecha = self.hoy + timedelta(days=30)

    def datos(self, **cambios):
        return {"empresa": "Minera Sur", "codigo": "MINERA-2026", "vigente_hasta": self.fecha.isoformat(),
                "tipo_descuento": "porcentaje", "valor_descuento": "50", "cuotas_maximo": "6", **cambios}

    def test_crear_deja_el_codigo_en_mayusculas(self):
        respuesta = self.client.post(reverse("convenios:nuevo"), self.datos(codigo="  minera-2026 "))
        self.assertRedirects(respuesta, reverse("convenios:listado"))
        convenio = Convenio.objects.get()
        self.assertEqual(convenio.codigo, "MINERA-2026")
        self.assertEqual(convenio.vigente_hasta, self.fecha)

    def test_codigo_repetido_sin_importar_mayusculas(self):
        Convenio.objects.create(empresa="Otra", codigo="MINERA-2026", vigente_hasta=self.fecha)
        respuesta = self.client.post(reverse("convenios:nuevo"), self.datos(codigo="minera-2026"))
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "Ya existe un convenio con este código.")
        self.assertEqual(Convenio.objects.count(), 1)

    def test_campos_obligatorios_y_fecha_invalida(self):
        for campo, valor in [("empresa", ""), ("codigo", "   "), ("vigente_hasta", ""), ("vigente_hasta", "no-es-fecha")]:
            with self.subTest(campo=campo, valor=valor):
                respuesta = self.client.post(reverse("convenios:nuevo"), self.datos(**{campo: valor}))
                self.assertEqual(respuesta.status_code, 200)
                self.assertIn(campo, respuesta.context["form"].errors)
        self.assertFalse(Convenio.objects.exists())

    def test_editar_muestra_la_fecha_en_el_formato_de_type_date(self):
        convenio = Convenio.objects.create(empresa="Minera Sur", codigo="MINERA-2026", vigente_hasta=self.fecha)
        respuesta = self.client.get(reverse("convenios:editar", args=[convenio.pk]))
        self.assertContains(respuesta, f'value="{self.fecha.isoformat()}"')
        self.assertContains(respuesta, "Editar convenio")

    def test_editar_conserva_el_codigo_propio_y_sus_clientes(self):
        convenio = Convenio.objects.create(empresa="Minera Sur", codigo="MINERA-2026", vigente_hasta=self.fecha)
        cliente = crear_usuario("cliente", "33.333.333-3", convenio=convenio)
        url = reverse("convenios:editar", args=[convenio.pk])
        self.assertRedirects(self.client.post(url, self.datos(empresa="Minera Sur SpA")), reverse("convenios:listado"))
        convenio.refresh_from_db()
        cliente.refresh_from_db()
        self.assertEqual(convenio.empresa, "Minera Sur SpA")
        self.assertEqual(cliente.convenio, convenio)

    def test_guarda_el_descuento_porcentual(self):
        self.client.post(reverse("convenios:nuevo"), self.datos(valor_descuento="35", cuotas_maximo="10"))
        convenio = Convenio.objects.get()
        self.assertEqual((convenio.tipo_descuento, convenio.valor_descuento, convenio.cuotas_maximo), ("porcentaje", 35, 10))

    def test_guarda_el_descuento_de_monto_fijo(self):
        r = self.client.post(reverse("convenios:nuevo"), self.datos(tipo_descuento="monto", valor_descuento="30000"))
        self.assertRedirects(r, reverse("convenios:listado"))
        convenio = Convenio.objects.get()
        self.assertEqual((convenio.tipo_descuento, convenio.valor_descuento), ("monto", 30000))
        self.assertContains(self.client.get(reverse("convenios:listado")), "Cubre $30.000")

    def test_editar_cambia_de_porcentaje_a_monto_fijo(self):
        convenio = Convenio.objects.create(empresa="Minera Sur", codigo="MINERA-2026", vigente_hasta=self.fecha)
        self.client.post(reverse("convenios:editar", args=[convenio.pk]),
                         self.datos(tipo_descuento="monto", valor_descuento="25000", cuotas_maximo="3"))
        convenio.refresh_from_db()
        self.assertEqual(convenio.descuento_texto(), "$25.000")
        self.assertEqual(convenio.cuotas_maximo, 3)

    def test_descuento_fuera_de_rango(self):
        for campo, valor in [("valor_descuento", "101"), ("valor_descuento", "-1"), ("cuotas_maximo", "0"), ("cuotas_maximo", "13")]:
            with self.subTest(campo=campo, valor=valor):
                respuesta = self.client.post(reverse("convenios:nuevo"), self.datos(**{campo: valor}))
                self.assertIn(campo, respuesta.context["form"].errors)
        self.assertFalse(Convenio.objects.exists())

    def test_editar_uno_que_no_existe(self):
        self.assertEqual(self.client.get(reverse("convenios:editar", args=[999])).status_code, 404)


class PanelPruebas(GerenteTestCase):
    """Los accesos del panel de gerencia quedan activos."""

    def test_panel_y_menu_llevan_a_convenios(self):
        respuesta = self.client.get(reverse("usuarios:inicio_gerencia"))
        # El frente y el reverso de la tarjeta del panel, y el menú lateral.
        self.assertContains(respuesta, f'href="{reverse("convenios:listado")}"', count=3)

    def test_panel_ordenado_en_categorias_con_buscador(self):
        respuesta = self.client.get(reverse("usuarios:inicio_gerencia"))
        for categoria in ("Atención diaria", "Citas", "Ventas", "Cuentas", "Óptica e informes"):
            self.assertContains(respuesta, categoria)
        self.assertContains(respuesta, 'id="buscar-panel"')
        self.assertContains(respuesta, "js/buscar_panel.js")
        # Se dan vuelta los 3 pendientes de Atención diaria, Agenda y Operativos
        # (Citas), Catálogo, Convenios, Datos bancarios, Cuentas del personal y
        # Datos de contacto
        self.assertContains(respuesta, "data-giro", count=11)
        for pagina in ("pedidos:agenda", "pedidos:horario_citas", "pedidos:operativos_citas"):
            self.assertContains(respuesta, f'href="{reverse(pagina)}"')
        self.assertContains(respuesta, "Datos bancarios")
        self.assertContains(respuesta, "redes")           # Instagram, Facebook y Linktree
        self.assertContains(respuesta, "modulo-giro--pendiente", count=4)
        self.assertContains(respuesta, "Al día")          # sin lotes por revisar
        # El detalle está dentro de cada sección
        self.assertContains(self.client.get(reverse("catalogo:administrar")), "Sin stock")
        self.assertContains(self.client.get(reverse("personal:listado")), "Trabajadores")

    def test_servicios_con_tarjetas_que_se_dan_vuelta(self):
        respuesta = self.client.get(reverse("pedidos:opciones"))
        self.assertContains(respuesta, "data-giro", count=3)
        self.assertNotContains(respuesta, 'class="modulo__contador"')
        self.assertContains(respuesta, "js/buscar_panel.js")

    def test_panel_del_trabajador_con_pendientes_que_se_dan_vuelta(self):
        self.client.force_login(crear_usuario("trabajador", "22.222.222-2"))
        respuesta = self.client.get(reverse("usuarios:inicio_trabajador"))
        self.assertContains(respuesta, "modulo-giro--pendiente", count=6)
        self.assertContains(respuesta, "Sin citas hoy")
        self.assertContains(respuesta, "js/buscar_panel.js")

    def test_el_menu_del_trabajador_no_lleva_a_convenios(self):
        self.client.force_login(crear_usuario("trabajador", "22.222.222-2"))
        respuesta = self.client.get(reverse("usuarios:inicio_trabajador"))
        self.assertNotContains(respuesta, reverse("convenios:listado"))


class CoberturaPruebas(TestCase):
    """Cuánto paga la empresa según el tipo de descuento (HU14)."""

    def convenio(self, tipo, valor):
        return Convenio(empresa="Minera", codigo="M", vigente_hasta="2030-12-31", tipo_descuento=tipo, valor_descuento=valor)

    def test_porcentaje(self):
        self.assertEqual(self.convenio("porcentaje", 50).cobertura(60000), 30000)
        self.assertEqual(self.convenio("porcentaje", 0).cobertura(60000), 0)
        self.assertEqual(self.convenio("porcentaje", 100).cobertura(60000), 60000)

    def test_monto_fijo(self):
        self.assertEqual(self.convenio("monto", 20000).cobertura(60000), 20000)

    def test_monto_fijo_nunca_cubre_mas_que_el_total(self):
        self.assertEqual(self.convenio("monto", 40000).cobertura(35000), 35000)

    def test_texto_del_descuento(self):
        self.assertEqual(self.convenio("porcentaje", 35).descuento_texto(), "35 %")
        self.assertEqual(self.convenio("monto", 30000).descuento_texto(), "$30.000")
