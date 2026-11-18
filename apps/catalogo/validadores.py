"""Validaciones de las fotos del catálogo (HU35)."""

from django.core.exceptions import ValidationError

TAMANO_MAXIMO_MB = 5


def validar_tamano_foto(foto):
    """Rechaza las fotos que pesan más que el máximo permitido."""
    if foto.size > TAMANO_MAXIMO_MB * 1024 * 1024:
        raise ValidationError(f"La foto no puede pesar más de {TAMANO_MAXIMO_MB} MB.")
