"""Revisión de los archivos que suben los usuarios (PS-09 y PS-10).

contenido_valido: que el archivo sea de verdad lo que dice su extensión
(un ".pdf" que no se puede abrir como PDF, por ejemplo un ejecutable
renombrado, se rechaza). Defecto D-02 del plan de pruebas; desde la
Evaluación 4 el PDF se abre completo con pypdf (pdf_valido).

sha256: la huella del archivo, para guardarla al subirlo y comprobar
después que no se alteró. Defecto D-03.
"""

import hashlib
import logging
from io import BytesIO

from django.http import HttpResponse
from PIL import Image

registro = logging.getLogger(__name__)

FORMATOS_IMAGEN = {"jpg": "JPEG", "jpeg": "JPEG", "png": "PNG"}


# Lo que un PDF de receta o comprobante nunca necesita: código que se ejecuta
# al abrirlo, programas que lanza o archivos escondidos adentro.
PELIGROS_PDF = (b"/JavaScript", b"/JS", b"/Launch", b"/EmbeddedFile")


def pdf_valido(archivo):
    """
    True si el archivo es un PDF que se puede abrir, con al menos una página y
    sin JavaScript, acciones que lanzan programas ni archivos incrustados.

    Evaluación 4 (OWASP A08, ISO/IEC 27002 8.7): antes bastaba que empezara con
    %PDF-, y un ejecutable con esos cinco caracteres delante se aceptaba.
    Si pypdf no está instalado (pip install -r requisitos.txt), se revisa
    solo el comienzo, como antes, y queda un aviso en el registro.
    """
    archivo.seek(0)
    if archivo.read(5) != b"%PDF-":
        return False
    try:
        from pypdf import PdfReader
        from pypdf.errors import PyPdfError
    except ImportError:
        registro.warning("pypdf no está instalado: el PDF se revisa solo por su comienzo")
        return True
    archivo.seek(0)
    contenido = archivo.read()
    if any(peligro in contenido for peligro in PELIGROS_PDF):
        return False
    try:
        pdf = PdfReader(BytesIO(contenido))
        raiz = pdf.trailer["/Root"]
        # Lo mismo, aunque venga comprimido: JavaScript en los nombres o acciones al abrir
        nombres = raiz.get("/Names") or {}
        if "/JavaScript" in nombres or "/EmbeddedFiles" in nombres or "/AA" in raiz:
            return False
        return len(pdf.pages) > 0
    except (PyPdfError, ValueError, KeyError, TypeError, AttributeError):
        return False


def contenido_valido(archivo, extension):
    """True si un .pdf es un PDF que se puede abrir (pdf_valido) y un .jpg/.jpeg/.png es una imagen de ese formato."""
    extension = extension.lower().lstrip(".")
    try:
        archivo.seek(0)
        if extension == "pdf":
            return pdf_valido(archivo)
        if extension in FORMATOS_IMAGEN:
            imagen = Image.open(archivo)
            formato = imagen.format
            imagen.verify()
            return formato == FORMATOS_IMAGEN[extension]
        return False
    except Exception:  # Pillow lanza varios tipos de error con archivos que no son imágenes
        return False
    finally:
        archivo.seek(0)


def sha256(archivo):
    """SHA-256 (texto hexadecimal) de un archivo subido o guardado."""
    huella = hashlib.sha256()
    archivo.seek(0)
    for parte in archivo.chunks():
        huella.update(parte)
    archivo.seek(0)
    return huella.hexdigest()


def archivo_alterado(que):
    """Respuesta cuando el SHA-256 de un archivo ya no coincide con el guardado: no se entrega y queda en el log."""
    registro.warning("Archivo alterado: %s (su SHA-256 no coincide con el guardado)", que)
    return HttpResponse("Este archivo fue modificado después de guardarse y no se puede mostrar. "
                        "Avisa a la gerencia para restaurarlo desde el respaldo.", status=409,
                        content_type="text/plain; charset=utf-8")
