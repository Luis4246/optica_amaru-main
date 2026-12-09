from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from apps.pedidos.opciones import pesos


class Convenio(models.Model):
    """Convenio con una empresa. Todos sus trabajadores usan el mismo código (HU04)."""

    empresa = models.CharField(max_length=100)
    codigo = models.CharField("código", max_length=30, unique=True)
    vigente_hasta = models.DateField("vigente hasta")

    # Descuento del convenio (HU14, RF14). Cada sindicato tiene el suyo: la
    # empresa paga un porcentaje del total o un monto fijo, y el resto se
    # descuenta al trabajador por planilla en hasta "cuotas_maximo" cuotas.
    TIPOS_DESCUENTO = [
        ("porcentaje", "Porcentaje del total"),
        ("monto", "Monto fijo en pesos"),
    ]
    tipo_descuento = models.CharField("tipo de descuento", max_length=10, choices=TIPOS_DESCUENTO, default="porcentaje")
    valor_descuento = models.PositiveIntegerField(
        "valor del descuento", default=50,
        help_text="Si es porcentaje, de 0 a 100. Si es monto fijo, en pesos (ej.: 30000).")
    cuotas_maximo = models.PositiveSmallIntegerField(
        "máximo de cuotas", default=6, validators=[MinValueValidator(1), MaxValueValidator(12)],
        help_text="Cuotas en que se puede descontar lo que paga el trabajador (de 1 a 12).")

    # Formato de la autorización de descuento de su sindicato (HU37).
    # db_default: el script .sql de datos de muestra inserta convenios sin estas columnas.
    sindicato = models.CharField("nombre del sindicato", max_length=120, blank=True, default="", db_default="",
                                 help_text='Vacío: "Sindicato de Trabajadores" y el nombre de la empresa.')
    texto_autorizacion = models.TextField(
        "texto de la autorización", blank=True, default="", db_default="",
        help_text="El texto del formato del sindicato. Se reemplazan {nombre}, {rut}, {domicilio}, {empresa}, "
                  "{monto}, {cuotas}, {valor_cuota}, {mes_inicio}, {carga}, {boleta} y {folio}. "
                  "Vacío: se usa el texto de la óptica.")
    pide_huella = models.BooleanField("el sindicato pide la huella", default=False, db_default=False,
                                      help_text="La autorización se imprime, se completa y se adjunta escaneada.")

    def clean(self):
        self.codigo = self.codigo.strip().upper()
        if self.tipo_descuento == "porcentaje" and self.valor_descuento is not None and self.valor_descuento > 100:
            raise ValidationError({"valor_descuento": "El porcentaje no puede ser mayor que 100."})

    def cobertura(self, total):
        """Cuánto paga la empresa de un pedido de "total" pesos.
        Un monto fijo mayor que el pedido cubre solo el pedido: nunca más que el total."""
        if self.tipo_descuento == "monto":
            return min(self.valor_descuento, total)
        return total * self.valor_descuento // 100

    def descuento_texto(self):
        """"50 %" o "$30.000" (lo que muestran las pantallas)."""
        if self.tipo_descuento == "monto":
            return pesos(self.valor_descuento)
        return f"{self.valor_descuento} %"

    def esta_vigente(self):
        """True si el convenio todavía no vence."""
        return self.vigente_hasta >= timezone.localdate()

    def __str__(self):
        return f"{self.empresa} ({self.codigo})"


class AreaConvenio(models.Model):
    """Área de un sindicato con su propio descuento y cuotas (HU43, RF43).
    El trabajador elige la suya al pedir; se lee y guarda con apps/convenios/areas.py."""

    convenio = models.ForeignKey(Convenio, on_delete=models.CASCADE, related_name="areas")
    nombre = models.CharField(max_length=60)
    tipo_descuento = models.CharField("tipo de descuento", max_length=10, choices=Convenio.TIPOS_DESCUENTO, default="porcentaje")
    valor_descuento = models.PositiveIntegerField("valor del descuento")
    cuotas_maximo = models.PositiveSmallIntegerField(
        "máximo de cuotas", validators=[MinValueValidator(1), MaxValueValidator(12)])

    class Meta:
        ordering = ["id"]   # el orden en que la gerente las agregó
        constraints = [
            models.UniqueConstraint(fields=["convenio", "nombre"], name="area_unica_por_convenio"),
        ]

    def __str__(self):
        return f"{self.nombre} ({self.convenio.empresa})"
