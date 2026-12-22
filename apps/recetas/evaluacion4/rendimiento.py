"""Pruebas de carga y de estrés del módulo de recetas (Evaluación 4).

Con el servidor encendido sobre la base de pruebas (BD_NOMBRE=optica_amaru_ev4):

    $env:CLAVE_PRUEBAS = '<contraseña de las cuentas de muestra>'
    python -m apps.recetas.evaluacion4.rendimiento carga 20    # 20 solicitudes por nivel de usuarios
    python -m apps.recetas.evaluacion4.rendimiento estres      # 20 "Marcar vencida" a la vez

Solo usa la biblioteca estándar (urllib y concurrent.futures). Django se usa
únicamente para dejar la receta 5 por revisar antes del estrés y leerla después.
"""

import http.cookiejar
import os
import re
import statistics
import sys
import threading
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

SERVIDOR = os.getenv("SERVIDOR", "http://127.0.0.1:8000")
CLAVE = os.getenv("CLAVE_PRUEBAS", "")
ESPERA = 30                                    # segundos; más que esto cuenta como error
PERSONAL = ["22.222.222-2", "88.888.888-8"]


class Navegador:
    """Una sesión de un trabajador, con sus propias cookies."""

    def __init__(self, rut):
        self.abridor = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        pagina = self.get("/ingresar/personal/")
        self.post("/ingresar/personal/", {"username": rut, "password": CLAVE}, pagina)

    def get(self, ruta):
        with self.abridor.open(SERVIDOR + ruta, timeout=ESPERA) as respuesta:
            return respuesta.read().decode("utf-8")

    def post(self, ruta, datos, pagina_con_token):
        token = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', pagina_con_token).group(1)
        cuerpo = urllib.parse.urlencode({**datos, "csrfmiddlewaretoken": token}).encode()
        pedido = urllib.request.Request(SERVIDOR + ruta, cuerpo, headers={"Referer": SERVIDOR + ruta})
        with self.abridor.open(pedido, timeout=ESPERA) as respuesta:
            return respuesta.read().decode("utf-8")


def medir(navegador, ruta):
    inicio = time.perf_counter()
    try:
        navegador.get(ruta)
        return time.perf_counter() - inicio, False
    except Exception:
        return time.perf_counter() - inicio, True


def carga(solicitudes):
    navegadores = [Navegador(PERSONAL[i % 2]) for i in range(25)]
    print(f"Recetas en la base: {total_recetas()} · {solicitudes} solicitudes por nivel · espera máxima {ESPERA} s")
    print(f"{'Página':<24}{'Usuarios':>9}{'Promedio':>10}{'P95':>8}{'Máximo':>9}{'Errores':>9}{'Sol./s':>8}")
    for nombre, ruta in (("Archivo de la receta 1", "/receta/1/archivo/"), ("Recetas por revisar", "/receta/por-revisar/")):
        for usuarios in (1, 5, 10, 25):
            inicio = time.perf_counter()
            with ThreadPoolExecutor(usuarios) as grupo:
                resultados = list(grupo.map(lambda i: medir(navegadores[i % usuarios], ruta), range(solicitudes)))
            duracion = time.perf_counter() - inicio
            tiempos = sorted(t for t, _ in resultados)
            errores = sum(e for _, e in resultados)
            p95 = tiempos[int(len(tiempos) * 0.95) - 1]
            print(f"{nombre:<24}{usuarios:>9}{statistics.mean(tiempos):>9.2f}s{p95:>7.2f}s{tiempos[-1]:>8.2f}s"
                  f"{errores:>9}{solicitudes / duracion:>8.1f}")


def estres(trabajadores=20, pk=5, rondas=5):
    """20 trabajadores pulsan "Marcar vencida" a la vez en la receta 5: debería salir un solo correo por ronda."""
    navegadores = [Navegador(PERSONAL[i % 2]) for i in range(trabajadores)]
    print(f"Receta {pk} · {trabajadores} trabajadores pulsan Marcar vencida al mismo tiempo · {rondas} rondas")
    print(f"{'Ronda':<7}{'Correctas':>10}{'Errores':>9}{'Estado final':>14}{'Correos':>9}")
    for ronda in range(1, rondas + 1):
        receta = preparar_receta(pk)           # vuelve a por revisar, como viene en el script
        paginas = [n.get("/receta/por-revisar/") for n in navegadores]
        partida = threading.Barrier(trabajadores)

        def marcar(i):
            partida.wait()                     # todos salen al mismo tiempo
            try:
                return navegadores[i].post(f"/receta/por-revisar/{pk}/", {"estado": "vencida"}, paginas[i])
            except Exception as error:
                return f"ERROR {error}"

        with ThreadPoolExecutor(trabajadores) as grupo:
            respuestas = list(grupo.map(marcar, range(trabajadores)))
        errores = sum(r.startswith("ERROR") for r in respuestas)
        correos = sum("le avisamos por correo" in r for r in respuestas)   # mensaje que ve cada trabajador
        receta.refresh_from_db()
        print(f"{ronda:<7}{trabajadores - errores:>10}{errores:>9}{receta.estado:>14}{correos:>9}")
    print("Se espera 1 correo por ronda: el cliente debe recibir un solo aviso de receta vencida.")


def recetas():
    """El modelo Receta (solo para preparar y revisar la base; las mediciones van por HTTP)."""
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "configuracion.settings")
    import django
    django.setup()
    from apps.recetas.models import Receta
    return Receta


def preparar_receta(pk):
    """Deja la receta por revisar, como viene en el script de datos."""
    Receta = recetas()
    Receta.objects.filter(pk=pk).update(estado="por_revisar", revisada_por=None, revisada_en=None)
    return Receta.objects.get(pk=pk)


def total_recetas():
    return f"{recetas().objects.count():,}".replace(",", ".")


if __name__ == "__main__":
    if not CLAVE:
        sys.exit("Falta la contraseña de las cuentas de muestra en CLAVE_PRUEBAS.")
    if sys.argv[1] == "carga":
        carga(int(sys.argv[2]) if len(sys.argv) > 2 else 20)
    else:
        estres()
