"""Gestión de usuarios: las pruebas que el informe de la Evaluación 4 dejó pendientes.

- El código de verificación del correo, usado 20 veces al mismo tiempo, sirve
  una sola vez (y con un código equivocado, los intentos no se pierden).
- El bloqueo tras 5 contraseñas incorrectas: con el sexto intento, aunque sea
  la contraseña correcta, no entra; y 20 intentos a la vez también bloquean.
- El listado de cuentas del personal de a 25.
"""

import threading
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.db import connection
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from apps.nucleo.pruebas import ConcurrenciaTestCase

from .forms import MAX_INTENTOS_INGRESO
from .models import CodigoVerificacion
from .servicios import PROPOSITO_VERIFICAR, comprobar_codigo_verificacion

CLAVE = "ClaveCorrecta2026!"


def cliente_nuevo(verificado=True):
    usuario = get_user_model().objects.create_user(username="12.345.678-5", password=CLAVE, email="ana@correo.cl",
                                                   rol="cliente", tipo_cliente="particular",
                                                   first_name="Ana", last_name="Soto")
    if verificado:
        usuario.correo_verificado_en = timezone.now()
        usuario.datos_personales_leidos_en = timezone.now()
        usuario.save()
    return usuario


def a_la_vez(cantidad, tarea):
    """Corre la tarea en `cantidad` hilos que parten al mismo tiempo; devuelve sus resultados."""
    partida = threading.Barrier(cantidad)
    resultados = []

    def correr():
        try:
            partida.wait()
            resultados.append(tarea())
        finally:
            connection.close()

    hilos = [threading.Thread(target=correr) for _ in range(cantidad)]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join()
    return resultados


def ingresar(navegador, clave):
    return navegador.post(reverse("usuarios:ingresar"),
                          {"tipo_cliente": "particular", "username": "12.345.678-5", "password": clave})


class BloqueoDelIngreso(TestCase):
    def test_tras_cinco_intentos_ni_la_clave_correcta_entra(self):
        cliente_nuevo()
        for _ in range(MAX_INTENTOS_INGRESO):
            ingresar(self.client, "ClaveEquivocada1!")
        respuesta = ingresar(self.client, CLAVE)
        self.assertContains(respuesta, "Hiciste demasiados intentos")
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertIsNotNone(get_user_model().objects.get().bloqueado_hasta)

    def test_con_cuatro_intentos_todavia_entra(self):
        cliente_nuevo()
        for _ in range(MAX_INTENTOS_INGRESO - 1):
            ingresar(self.client, "ClaveEquivocada1!")
        respuesta = ingresar(self.client, CLAVE)
        self.assertEqual(respuesta.status_code, 302)
        self.assertIn("_auth_user_id", self.client.session)


class ListadoDeCuentasPaginado(TestCase):
    def test_de_a_25(self):
        Usuario = get_user_model()
        for numero in range(30):
            Usuario.objects.create_user(username=f"1{numero:07d}-{numero % 10}"[:12], password="x", rol="trabajador",
                                        email=f"t{numero}@optica.cl", first_name=f"Trabajador {numero:02d}")
        gerente = Usuario.objects.create_user(username="11.111.111-1", password="x", rol="gerente", email="g@o.cl")
        self.client.force_login(gerente)
        pagina = self.client.get(reverse("personal:listado"))
        self.assertEqual(len(pagina.context["cuentas"]), 25)
        self.assertContains(pagina, "Página 1 de 2")


class TrabajadorNoCambiaOtraCuentaDelPersonal(TestCase):
    """El informe lo probó contra una cuenta de cliente; aquí contra otra del personal."""

    def test_no_desactiva_a_una_companera(self):
        Usuario = get_user_model()
        trabajador = Usuario.objects.create_user(username="22.222.222-2", password="x", rol="trabajador", email="t@o.cl")
        companera = Usuario.objects.create_user(username="88.888.888-8", password="x", rol="trabajador", email="c@o.cl")
        self.client.force_login(trabajador)
        respuesta = self.client.post(reverse("personal:estado", args=[companera.pk]))
        self.assertIn(respuesta.status_code, (302, 403))
        companera.refresh_from_db()
        self.assertTrue(companera.is_active)
        self.assertEqual(companera.rol, "trabajador")


class CodigoDeVerificacionAlMismoTiempo(ConcurrenciaTestCase):
    def codigo(self, usuario, texto="123456"):
        return CodigoVerificacion.objects.create(
            usuario=usuario, proposito=PROPOSITO_VERIFICAR, correo_destino=usuario.email,
            codigo_hash=make_password(texto), expira_en=timezone.now() + timedelta(minutes=10))

    def test_el_codigo_correcto_sirve_una_sola_vez(self):
        usuario = cliente_nuevo(verificado=False)
        registro = self.codigo(usuario)
        resultados = a_la_vez(20, lambda: comprobar_codigo_verificacion(usuario.pk, "123456")[0])
        self.assertEqual(sorted(resultados), [False] * 19 + [True])
        registro.refresh_from_db()
        usuario.refresh_from_db()
        self.assertIsNotNone(registro.usado_en)
        self.assertIsNotNone(usuario.correo_verificado_en)

    def test_veinte_codigos_equivocados_no_pasan_de_tres_intentos(self):
        usuario = cliente_nuevo(verificado=False)
        registro = self.codigo(usuario)
        a_la_vez(20, lambda: comprobar_codigo_verificacion(usuario.pk, "000000")[0])
        registro.refresh_from_db()
        self.assertEqual(registro.intentos_fallidos, 3)
        self.assertIsNotNone(registro.invalidado_en)
        # Después, ni el código correcto sirve: hay que pedir otro
        self.assertFalse(comprobar_codigo_verificacion(usuario.pk, "123456")[0])


class IngresoEnParalelo(ConcurrenciaTestCase):
    """Un ataque que prueba 20 contraseñas al mismo tiempo también queda bloqueado."""

    def test_veinte_claves_equivocadas_a_la_vez_bloquean(self):
        cliente_nuevo()

        def probar():
            return ingresar(Client(), "ClaveEquivocada1!").status_code

        a_la_vez(20, probar)
        cuenta = get_user_model().objects.get()
        self.assertIsNotNone(cuenta.bloqueado_hasta, "20 intentos a la vez no bloquearon la cuenta")
        self.assertContains(ingresar(Client(), CLAVE), "Hiciste demasiados intentos")
