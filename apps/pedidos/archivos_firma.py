"""Almacenamiento privado de las imágenes de firma.

Cada firma se guarda con el SHA-256 de su contenido en el nombre
("sha256-<28 caracteres>.png", que también queda en la base de datos):
firma_integra() vuelve a calcularlo y detecta si la imagen se alteró (PS-10).
Las firmas guardadas antes llevan un nombre al azar (32 caracteres) y no se comprueban.
"""

import base64
import hashlib
from pathlib import Path

from django.conf import settings

# Nombres válidos: los nuevos (con hash) y los anteriores (al azar)
NOMBRE_FIRMA = r"sha256-[0-9a-f]{28}\.png|[0-9a-f]{32}\.png"
LARGO_HASH = 28          # cabe en firma_archivo (max_length=40) con "sha256-" y ".png"


def carpeta_firmas():
    # Fuera de MEDIA_ROOT: no se publica mediante MEDIA_URL (settings.CARPETA_FIRMAS).
    return Path(settings.CARPETA_FIRMAS)


def nombre_con_hash(contenido):
    return f"sha256-{hashlib.sha256(contenido).hexdigest()[:LARGO_HASH]}.png"


def guardar_imagen_firma(imagen_validada):
    """Recibe el PNG normalizado por validar_firma_dibujada y devuelve el nombre con que quedó."""
    prefijo = "data:image/png;base64,"

    if not imagen_validada.startswith(prefijo):
        raise ValueError("La firma no tiene formato PNG.")

    contenido = base64.b64decode(
        imagen_validada[len(prefijo):],
        validate=True,
    )

    carpeta = carpeta_firmas()
    carpeta.mkdir(parents=True, exist_ok=True)

    nombre = nombre_con_hash(contenido)
    ruta = carpeta / nombre

    # Dos firmas idénticas tienen el mismo nombre: la que ya está sirve
    if not ruta.exists():
        with ruta.open("xb") as archivo:
            archivo.write(contenido)

    return nombre


def firma_integra(nombre):
    """True si la imagen guardada todavía tiene el hash de su nombre (o si es una firma anterior, sin hash)."""
    if not nombre.startswith("sha256-"):
        return True
    return nombre_con_hash((carpeta_firmas() / nombre).read_bytes()) == nombre
