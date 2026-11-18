"""Almacenamiento privado de las imágenes de firma."""

import base64
from pathlib import Path
from uuid import uuid4

from django.conf import settings


def carpeta_firmas():
    # Fuera de MEDIA_ROOT: no se publica mediante MEDIA_URL.
    return Path(settings.BASE_DIR) / "privado" / "firmas"


def guardar_imagen_firma(imagen_validada):
    """Recibe el PNG normalizado por validar_firma_dibujada."""
    prefijo = "data:image/png;base64,"

    if not imagen_validada.startswith(prefijo):
        raise ValueError("La firma no tiene formato PNG.")

    contenido = base64.b64decode(
        imagen_validada[len(prefijo):],
        validate=True,
    )

    carpeta = carpeta_firmas()
    carpeta.mkdir(parents=True, exist_ok=True)

    nombre = f"{uuid4().hex}.png"
    ruta = carpeta / nombre

    with ruta.open("xb") as archivo:
        archivo.write(contenido)

    return nombre