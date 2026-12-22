"""Prueba de sistema del módulo de recetas con Playwright (Evaluación 4).

RF (HU05 + HU06): el cliente sube su receta desde el celular, un trabajador
la abre, copia la graduación y la marca revisada, y el cliente ve el cambio.
En cada página se revisan además cuatro aspectos no funcionales:
    RNF1 carga en menos de 2 s          RNF3 todos los campos tienen etiqueta
    RNF2 sin desplazamiento horizontal  RNF4 cookie de sesión HttpOnly y SameSite
         en un celular de 390 px

    $env:CLAVE_PRUEBAS = '<contraseña de las cuentas de muestra>'
    python apps\\recetas\\evaluacion4\\sistema.py capturas
"""

import os
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))   # carpeta del proyecto
from apps.nucleo.archivos_prueba import PDF_PRUEBA  # noqa: E402

SERVIDOR = os.getenv("SERVIDOR", "http://127.0.0.1:8000")
CLAVE = os.getenv("CLAVE_PRUEBAS", "")
CAPTURAS = Path(__file__).parent / "capturas" if "capturas" in sys.argv else None
CELULAR = {"width": 390, "height": 844}
ARCHIVO = "receta_oftalmologo_2026.pdf"
PDF = PDF_PRUEBA                       # un PDF de verdad: la app abre el PDF completo antes de aceptarlo
resultados = []


def verificar(nombre, cumple, detalle=""):
    resultados.append(cumple)
    print(f"[{'OK' if cumple else 'FALLA'}] {nombre}" + (f" · {detalle}" if detalle else ""))


def ingresar(navegador, rut, ruta, tipo=None):
    contexto = navegador.new_context(viewport=CELULAR, device_scale_factor=2)
    pagina = contexto.new_page()
    pagina.goto(SERVIDOR + ruta)
    if tipo:                                   # el ingreso de clientes pide el tipo de cliente
        pagina.select_option("#campo-tipo-cliente", tipo)
    pagina.fill("#campo-rut", rut)
    pagina.fill("#campo-contrasena", CLAVE)
    pagina.click("button[type=submit]")
    pagina.wait_for_load_state()
    return contexto, pagina


def no_funcionales(pagina, nombre):
    """RNF1 a RNF4 sobre la página abierta."""
    inicio = time.perf_counter()
    pagina.reload()
    pagina.wait_for_load_state("load")
    segundos = time.perf_counter() - inicio
    ancho = pagina.evaluate("[document.documentElement.scrollWidth, window.innerWidth]")
    sin_etiqueta = pagina.evaluate("""() => [...document.querySelectorAll('input:not([type=hidden]), select, textarea')]
        .filter(c => !(c.labels && c.labels.length) && !c.getAttribute('aria-label') && !c.getAttribute('aria-labelledby'))
        .map(c => c.name)""")
    sesion = next(c for c in pagina.context.cookies() if c["name"] == "sessionid")
    verificar(f"RNF1 {nombre}: carga en menos de 2 s", segundos < 2, f"{segundos:.2f} s")
    verificar(f"RNF2 {nombre}: sin desplazamiento horizontal", ancho[0] <= ancho[1], f"{ancho[0]} de {ancho[1]} px")
    verificar(f"RNF3 {nombre}: campos con etiqueta", not sin_etiqueta, ", ".join(sin_etiqueta) or "todos")
    verificar(f"RNF4 {nombre}: cookie HttpOnly y SameSite", sesion["httpOnly"] and sesion["sameSite"] in ("Lax", "Strict"),
              f"HttpOnly={sesion['httpOnly']}, SameSite={sesion['sameSite']}")


def capturar(pagina, nombre):
    if CAPTURAS:
        CAPTURAS.mkdir(exist_ok=True)
        pagina.screenshot(path=CAPTURAS / f"{nombre}.png", full_page=True)


def main():
    if not CLAVE:
        sys.exit("Falta la contraseña de las cuentas de muestra en CLAVE_PRUEBAS.")
    with sync_playwright() as p:
        try:
            navegador = p.chromium.launch(channel="msedge")         # Microsoft Edge, si está instalado
        except Exception:
            navegador = p.chromium.launch()
        print(f"Navegador: {navegador.browser_type.name} {navegador.version} · servidor {SERVIDOR}")

        # 1. El cliente sube su receta desde el celular (HU05)
        cliente, pagina = ingresar(navegador, "33.333.333-3", "/", "particular")
        verificar("RF cliente ingresa con su RUT", "/cliente/inicio/" in pagina.url)
        pagina.goto(SERVIDOR + "/receta/")
        pagina.set_input_files("#campo-archivo-receta", {"name": ARCHIVO, "mimeType": "application/pdf", "buffer": PDF})
        pagina.fill("#campo-fecha-emision", "2026-11-25")
        pagina.click("form.subir-receta button[type=submit]")
        pagina.wait_for_load_state()
        verificar("RF el cliente sube la receta", pagina.get_by_text("Recibimos tu receta").is_visible())
        verificar("RF Mi receta la muestra por revisar",
                  pagina.locator(".tarjeta-receta").filter(has_text=ARCHIVO).get_by_text("Por revisar").count() > 0)
        capturar(pagina, "1_cliente_sube")
        no_funcionales(pagina, "Mi receta")

        # 2. Un trabajador la revisa (HU06)
        personal, pagina = ingresar(navegador, "22.222.222-2", "/ingresar/personal/")
        pagina.goto(SERVIDOR + "/receta/por-revisar/")
        fila = pagina.locator(".fila-receta").filter(has_text=ARCHIVO).first
        verificar("RF la receta aparece en Recetas por revisar", fila.count() == 1)
        enlace = fila.get_by_role("link", name=ARCHIVO).get_attribute("href")
        archivo = pagina.request.get(SERVIDOR + enlace)                  # con la sesión del trabajador
        verificar("RF el trabajador abre el archivo", archivo.status == 200 and archivo.body() == PDF,
                  f"{enlace} · {archivo.headers['content-type']}")
        fila.locator("summary").click()
        for campo, valor in (("od_esfera", "-1.75"), ("od_cilindro", "-0.50"), ("od_eje", "90"),
                             ("oi_esfera", "-1.25"), ("distancia_pupilar", "62")):
            fila.locator(f"input[name={campo}]").fill(valor)
        capturar(pagina, "2_trabajador_graduacion")
        fila.get_by_role("button", name="Guardar graduación").click()
        pagina.wait_for_load_state()
        verificar("RF se guarda la graduación", pagina.get_by_text("Guardamos la graduación").is_visible())
        pagina.locator(".fila-receta").filter(has_text=ARCHIVO).first.get_by_role("button", name="Marcar revisada").click()
        pagina.wait_for_load_state()
        verificar("RF la receta queda revisada", pagina.get_by_text("quedó revisada").is_visible())
        no_funcionales(pagina, "Recetas por revisar")

        # 3. El cliente ve el cambio
        pagina = cliente.new_page()
        pagina.goto(SERVIDOR + "/receta/")
        verificar("RF el cliente ve su receta revisada",
                  pagina.locator(".tarjeta-receta").filter(has_text=ARCHIVO).get_by_text("Revisada").count() > 0)
        capturar(pagina, "3_cliente_revisada")
        navegador.close()
    print(f"Verificaciones cumplidas: {sum(resultados)} de {len(resultados)}")


if __name__ == "__main__":
    main()
