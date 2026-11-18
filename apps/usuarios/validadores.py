"""Validaciones del RUT chileno (dígito verificador con módulo 11)."""

from django.core.exceptions import ValidationError


def limpiar_rut(rut):
    """Quita puntos, guion y espacios, y deja la K en mayúscula. Ej: '15.234.678-k' -> '15234678K'."""
    return str(rut).replace(".", "").replace("-", "").replace(" ", "").upper()


def calcular_digito_verificador(cuerpo):
    """Calcula el dígito verificador de un RUT (solo los números, sin el dígito)."""
    suma = 0
    multiplicador = 2
    for digito in reversed(str(cuerpo)):
        suma += int(digito) * multiplicador
        multiplicador = 2 if multiplicador == 7 else multiplicador + 1
    resultado = 11 - (suma % 11)
    if resultado == 11:
        return "0"
    if resultado == 10:
        return "K"
    return str(resultado)


def formatear_rut(rut):
    """Devuelve el RUT con puntos y guion. Ej: '152346789' -> '15.234.678-9'."""
    rut_limpio = limpiar_rut(rut)
    cuerpo, digito = rut_limpio[:-1], rut_limpio[-1]
    cuerpo_con_puntos = f"{int(cuerpo):,}".replace(",", ".")
    return f"{cuerpo_con_puntos}-{digito}"


def validar_rut(rut):
    """Valida el formato y el dígito verificador. Lanza ValidationError si no es válido."""
    rut_limpio = limpiar_rut(rut)
    cuerpo, digito = rut_limpio[:-1], rut_limpio[-1:]
    if len(rut_limpio) < 2 or not cuerpo.isdigit():
        raise ValidationError("Ingresa un RUT válido, por ejemplo 15.234.678-9.")
    if calcular_digito_verificador(cuerpo) != digito:
        raise ValidationError("El dígito verificador del RUT no es correcto.")

def normalizar_rut(rut):
    """Comprueba el RUT y lo devuelve con puntos y guion."""
    validar_rut(rut)
    return formatear_rut(rut)