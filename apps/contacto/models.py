"""Datos de contacto de la óptica (HU33).

La gerente los edita desde su panel (contacto:editar) y la página
Contáctanos los muestra. Hay un solo registro (pk=1): se crea solo la
primera vez con los valores por defecto de cada campo.
"""

import re

from django.core.exceptions import ValidationError
from django.db import models

# =============================================================================
# VALIDADORES
# =============================================================================


def validar_celular(valor):
    """Celular chileno: 9 dígitos que empiezan con 9 (el +56 es opcional)."""
    digitos = re.sub(r"\D", "", valor)
    if digitos.startswith("56"):
        digitos = digitos[2:]
    if len(digitos) != 9 or not digitos.startswith("9"):
        raise ValidationError("Escribe un celular chileno, por ejemplo +56 9 9876 1823.")


def validar_telefono(valor):
    """Teléfono chileno de 9 dígitos (celular o fijo con su código de área)."""
    digitos = re.sub(r"\D", "", valor)
    if digitos.startswith("56"):
        digitos = digitos[2:]
    if len(digitos) != 9:
        raise ValidationError("Escribe un teléfono de 9 dígitos, por ejemplo +56 55 212 3456.")


def validar_usuario_instagram(valor):
    """Usuario de Instagram: letras, números, punto y guion bajo (máx. 30)."""
    if not re.fullmatch(r"[A-Za-z0-9._]{1,30}", valor):
        raise ValidationError("Escribe solo el usuario, por ejemplo opticaamaru.")


def formatear_telefono(valor):
    """Deja el número como +56 9 9876 1823 (celular) o +56 55 212 3456 (fijo)."""
    digitos = re.sub(r"\D", "", valor)
    if digitos.startswith("56"):
        digitos = digitos[2:]
    if len(digitos) != 9:
        return valor.strip()                 # el validador ya avisa el error
    if digitos.startswith("9"):
        return f"+56 9 {digitos[1:5]} {digitos[5:]}"
    return f"+56 {digitos[:2]} {digitos[2:5]} {digitos[5:]}"


# =============================================================================
# MODELO
# =============================================================================


class DatosContacto(models.Model):
    """WhatsApp, redes, teléfonos, dirección y horario. Un solo registro."""

    # ----- WhatsApp y teléfonos -----
    whatsapp = models.CharField(
        "WhatsApp", max_length=20, default="+56 9 9876 1823", validators=[validar_celular],
    )
    telefono = models.CharField(
        "teléfono", max_length=20, default="+56 9 9876 1823", validators=[validar_telefono],
    )
    telefono_2 = models.CharField(
        "otro teléfono", max_length=20, blank=True, validators=[validar_telefono],
    )

    # ----- Redes sociales -----
    instagram_usuario = models.CharField(
        "usuario de Instagram", max_length=30, default="opticaamaru",
        validators=[validar_usuario_instagram],
    )
    facebook_nombre = models.CharField("nombre en Facebook", max_length=60, default="Óptica Amaru")
    facebook_enlace = models.URLField(
        "enlace de Facebook", default="https://www.facebook.com/share/19gta8rFZ4/",
    )
    linktree_enlace = models.URLField(
        "enlace de Linktree", blank=True, default="https://linktr.ee/amaruoptica",
    )

    # ----- Dirección y horario -----
    direccion = models.CharField(
        "dirección", max_length=150, default="Calama, Región de Antofagasta",
    )
    horario_semana = models.CharField("lunes a viernes", max_length=40, default="10:00 a 19:00")
    horario_sabado = models.CharField("sábado", max_length=40, default="10:00 a 14:00")
    horario_domingo = models.CharField("domingo y festivos", max_length=40, default="Cerrado")

    actualizado_en = models.DateTimeField("última actualización", auto_now=True)

    class Meta:
        verbose_name = "datos de contacto"
        verbose_name_plural = "datos de contacto"

    def __str__(self):
        return "Datos de contacto de la óptica"

    # ----- Un solo registro -----
    @classmethod
    def obtener(cls):
        """Devuelve el registro único; si no existe, lo crea con los valores por defecto."""
        datos, _ = cls.objects.get_or_create(pk=1)
        return datos

    def save(self, *args, **kwargs):
        self.pk = 1                          # siempre el mismo registro
        self.whatsapp = formatear_telefono(self.whatsapp)
        self.telefono = formatear_telefono(self.telefono)
        if self.telefono_2:
            self.telefono_2 = formatear_telefono(self.telefono_2)
        super().save(*args, **kwargs)

    # ----- Lo que usa la plantilla contacto.html -----
    @property
    def whatsapp_enlace(self):
        """wa.me usa el número sin "+", espacios ni guiones."""
        return "https://wa.me/" + re.sub(r"\D", "", self.whatsapp)

    @property
    def instagram(self):
        return "@" + self.instagram_usuario

    @property
    def instagram_enlace(self):
        return f"https://www.instagram.com/{self.instagram_usuario}/"

    @property
    def facebook(self):
        return self.facebook_nombre

    @property
    def telefonos(self):
        return [t for t in (self.telefono, self.telefono_2) if t]

    @property
    def horario(self):
        return [
            ("Lunes a viernes", self.horario_semana),
            ("Sábado", self.horario_sabado),
            ("Domingo y festivos", self.horario_domingo),
        ]
