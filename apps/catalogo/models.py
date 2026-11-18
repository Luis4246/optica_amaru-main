"""Modelos del catálogo (HU34, HU35).

Parten de la tabla ARMAZON de la Evaluación 2. El stock pasa a ArmazonVariante
porque el cliente elige modelo, color y talla (HU09).

PENDIENTE (backend): TipoCristal y Tratamiento, según el modelo de datos de la
Evaluación 2.
"""

from django.core.validators import FileExtensionValidator
from django.db import models

from .validadores import validar_tamano_foto


class Armazon(models.Model):
    """Producto del catálogo. Todos sus colores y tallas tienen el mismo precio."""

    # Opciones de tipo de uso: (valor que se guarda, texto que se muestra)
    TIPOS_USO = [
        ("seguridad", "Seguridad"),
        ("optico", "Óptico"),
    ]

    modelo = models.CharField(max_length=80, unique=True)
    tipo_uso = models.CharField("tipo de uso", max_length=10, choices=TIPOS_USO)
    certificacion = models.CharField("certificación", max_length=60, blank=True)
    precio = models.PositiveIntegerField("precio (CLP)")
    foto = models.ImageField(upload_to="armazones/", blank=True, validators=[FileExtensionValidator(["jpg", "jpeg", "png"]), validar_tamano_foto],)
    # Se desactiva en vez de borrarse, para conservar los pedidos antiguos (HU35).
    activo = models.BooleanField(default=True)

    class Meta:
        verbose_name = "armazón"
        verbose_name_plural = "armazones"
        ordering = ["modelo"]

    def tiene_stock(self):
        """True si queda al menos una unidad de algún color y talla."""
        # Con all() aprovecha el prefetch_related del listado.
        return any(variante.stock > 0 for variante in self.variantes.all())

    def precio_clp(self):
        """Precio con formato chileno. Ej: 25000 -> '$25.000'."""
        return f"${self.precio:,}".replace(",", ".")

    def __str__(self):
        return self.modelo


class ArmazonVariante(models.Model):
    """Color y talla de un armazón, con sus unidades disponibles."""

    armazon = models.ForeignKey(Armazon, on_delete=models.CASCADE, related_name="variantes")
    color = models.CharField(max_length=30)
    talla = models.CharField(max_length=10)
    stock = models.PositiveIntegerField(default=0)

    class Meta:
        verbose_name = "variante de armazón"
        verbose_name_plural = "variantes de armazón"
        constraints = [
            models.UniqueConstraint(fields=["armazon", "color", "talla"], name="variante_unica_por_armazon"),
        ]

    def __str__(self):
        return f"{self.armazon} ({self.color}, {self.talla})"
