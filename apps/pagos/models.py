"""Cuenta bancaria de la óptica para la seña del 50 % (particular y empresa sin convenio).

Entrevista con la clienta, 12-11-2026: el cliente paga la mitad por
adelantado (seña) y la otra mitad al retirar. Si paga por transferencia,
ve una tarjeta por cada cuenta activa. Las administra la gerente
(pagos:cuentas): puede tener varias y desactivar una si hay problemas con
ese banco (no se borran).
"""

from django.db import models

from apps.usuarios.validadores import formatear_rut, validar_rut


class DatosTransferencia(models.Model):
    """Una cuenta de la óptica para transferencias (puede haber varias).

    Los valores por defecto son FICTICIOS: la gerente debe poner los reales.
    """

    TIPOS_CUENTA = [
        ("Cuenta corriente", "Cuenta corriente"),
        ("Cuenta vista", "Cuenta vista / CuentaRUT"),
        ("Cuenta de ahorro", "Cuenta de ahorro"),
    ]

    titular = models.CharField("nombre del titular", max_length=100, default="Óptica Amaru")
    rut = models.CharField("RUT del titular", max_length=12, default="77.777.777-7", validators=[validar_rut])
    banco = models.CharField(max_length=60, default="Banco de ejemplo")
    tipo_cuenta = models.CharField("tipo de cuenta", max_length=20, choices=TIPOS_CUENTA, default="Cuenta corriente")
    numero_cuenta = models.CharField("número de cuenta", max_length=30, default="00000000")
    correo = models.EmailField("correo para avisar la transferencia", default="pagos@opticaamaru.cl")
    # Desactivada: el cliente ya no la ve (por ejemplo, si hay problemas con ese banco)
    activa = models.BooleanField(default=True)

    actualizado_en = models.DateTimeField("última actualización", auto_now=True)

    class Meta:
        verbose_name = "cuenta para transferencias"
        verbose_name_plural = "cuentas para transferencias"
        ordering = ["-activa", "pk"]         # las activas primero, en el orden en que se crearon

    def __str__(self):
        return f"{self.banco} · {self.tipo_cuenta} N° {self.numero_cuenta}"

    @classmethod
    def activas(cls):
        """Las cuentas que ve el cliente. La primera vez crea una de ejemplo."""
        if not cls.objects.exists():
            cls.objects.create()
        return cls.objects.filter(activa=True)

    def save(self, *args, **kwargs):
        self.rut = formatear_rut(self.rut)
        super().save(*args, **kwargs)
