"""Revisión de los archivos que suben los usuarios (PS-09 y PS-10).

contenido_valido: que el archivo sea de verdad lo que dice su extensión
(un ".pdf" que no empieza como PDF, por ejemplo un ejecutable renombrado,
se rechaza). Defecto D-02 del plan de pruebas.

sha256: la huella del archivo, para guardarla al subirlo y comprobar
después que no se alteró. Defecto D-03.
"""

import hashlib
import logging

from django.http import HttpResponse
from PIL import Image

registro = logging.getLogger(__name__)

FORMATOS_IMAGEN = {"jpg": "JPEG", "jpeg": "JPEG", "png": "PNG"}


def contenido_valido(archivo, extension):
    """True si un .pdf empieza como PDF y un .jpg/.jpeg/.png es una imagen de ese formato."""
    extension = extension.lower().lstrip(".")
    try:
        archivo.seek(0)
        if extension == "pdf":
            return archivo.read(5) == b"%PDF-"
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
