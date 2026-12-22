"""Pedido de lentes y su historial (HU09, HU10, HU11, HU14, HU15, HU24).

Un pedido nace al firmar el presupuesto. Guarda una copia de los montos y
de las líneas del presupuesto tal como el cliente los aceptó: si después
cambia el precio del catálogo o el descuento del convenio, el pedido no cambia.

Además del pedido están aquí su orden de trabajo (OrdenTrabajo), la seña y
el saldo (Pago), el retiro (Retiro), el lote de autorización del convenio
(Lote), las garantías y el contador de números (ContadorPedido). Las
plantillas los reciben como diccionarios armados en presentar.py.
"""

from django.conf import settings
from django.db import models, transaction
from django.db.models import Q
from django.utils import timezone

from apps.nucleo.almacen import almacen_privado

from . import opciones


class TransicionNoPermitida(Exception):
    """Un cambio de estado del pedido que el diagrama de estados no permite."""


class Pedido(models.Model):
    """Solicitud de lentes de un cliente con cuenta o de un invitado."""

    # Estados de RF11. "rechazado" = la empresa no autorizó el descuento.
    ESTADOS = [
        ("recibido", "Recibido"),
        ("por_autorizar", "Por autorizar"),
        ("en_laboratorio", "En laboratorio"),
        ("listo", "Listo para retiro"),
        ("retirado", "Retirado"),
        ("rechazado", "No autorizado"),
        ("cancelado", "Cancelado"),
    ]
    METODOS_FIRMA = [
        ("dibujo", "Firma dibujada"),
        ("codigo", "Código por correo"),
        ("casilla", "Casilla de aceptación"),      # pedido grupal de una empresa sin convenio
    ]
    # Los mismos tipos que filtra el historial de la gerente (HU29)
    TIPOS_CLIENTE = [
        ("particular", "Particular"),
        ("convenio", "Convenio"),
        ("empresa", "Empresa sin convenio"),
        ("invitado", "Sin cuenta (invitado)"),
    ]

    # Quién pide: un cliente con cuenta o un invitado, uno de los dos.
    # PROTECT: el registro se conserva al menos un año (RNF9).
    cliente = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
                                related_name="pedidos")
    invitado = models.ForeignKey("recetas.ClienteInvitado", on_delete=models.PROTECT, null=True, blank=True,
                                 related_name="pedidos")
    # Se guarda al firmar: el tipo de la cuenta puede cambiar después
    tipo_cliente = models.CharField("tipo de cliente", max_length=10, choices=TIPOS_CLIENTE)
    # Vacío si los lentes son para el titular (HU08)
    beneficiario = models.ForeignKey("recetas.Beneficiario", on_delete=models.PROTECT, null=True, blank=True,
                                     related_name="pedidos")
    receta = models.ForeignKey("recetas.Receta", on_delete=models.PROTECT, null=True, blank=True,
                               related_name="pedidos")

    # Lo que eligió (HU09). Vacíos en el pedido grupal de una empresa sin convenio:
    # ahí cada trabajador es una línea del presupuesto.
    variante = models.ForeignKey("catalogo.ArmazonVariante", on_delete=models.PROTECT, null=True, blank=True,
                                 related_name="pedidos", verbose_name="armazón")
    cristal = models.CharField(max_length=20, blank=True, help_text="OpcionLente.valor del cristal.")
    plazo = models.CharField("plazo de entrega", max_length=30, help_text="Según el tipo de cristal (RF13).")

    # Montos en pesos al firmar (HU14, HU15)
    total = models.PositiveIntegerField("total (CLP)")
    convenio = models.ForeignKey("convenios.Convenio", on_delete=models.PROTECT, null=True, blank=True,
                                 related_name="pedidos")
    area = models.CharField("área del sindicato", max_length=60, blank=True)          # HU43
    descuento_texto = models.CharField("descuento", max_length=80, blank=True)       # "50 %" o "$30.000"
    cubre = models.PositiveIntegerField("cubre la empresa (CLP)", default=0)
    cuotas = models.PositiveSmallIntegerField(default=0, help_text="0 si no hay descuento por planilla.")
    mes_inicio = models.CharField("mes del primer descuento", max_length=20, blank=True)   # "Diciembre 2026"

    estado = models.CharField(max_length=15, choices=ESTADOS, default="recibido")

    # Aceptación del presupuesto (HU24): método, fecha, hora y usuario
    metodo_firma = models.CharField("método de firma", max_length=7, choices=METODOS_FIRMA)
    firma_archivo = models.CharField(max_length=40, blank=True, editable=False,
                                     help_text="PNG en privado/firmas/ (archivos_firma.py).")
    codigo_firma = models.ForeignKey("usuarios.CodigoVerificacion", on_delete=models.SET_NULL, null=True, blank=True,
                                     editable=False, related_name="+")
    presupuesto_huella = models.CharField(max_length=64, blank=True, editable=False)
    # Código al azar del formulario con que se envió el pedido. Un doble clic manda
    # el mismo código dos veces: la base no deja guardar otro pedido con él.
    envio = models.CharField(max_length=32, null=True, blank=True, unique=True, editable=False)
    aceptado_en = models.DateTimeField("aceptado el", auto_now_add=True)

    boleta = models.CharField(max_length=30, blank=True, help_text="N° de boleta, o de factura si es una empresa sin convenio.")
    # Empresa sin convenio: los datos de la factura tal como estaban al aceptar (HU41).
    # Se copian de DatosEmpresa: si la empresa los cambia después, este pedido no cambia.
    # db_default: el script .sql de datos de muestra inserta pedidos sin estas columnas.
    factura_rut = models.CharField("RUT de la factura", max_length=12, blank=True, default="", db_default="")
    factura_razon_social = models.CharField("razón social de la factura", max_length=150, blank=True, default="", db_default="")
    factura_giro = models.CharField("giro de la factura", max_length=150, blank=True, default="", db_default="")
    factura_direccion = models.CharField("dirección de la factura", max_length=150, blank=True, default="", db_default="")
    notas = models.TextField(blank=True)
    datos_anteriores = models.JSONField(default=dict, db_default={}, blank=True, editable=False,
        help_text="Copia íntegra del pedido anterior a la migración desde JSON.")

    # Convenio: lote de autorización en que va y respuesta de la empresa (HU28, HU37)
    RESPUESTAS = [("autorizado", "Autorizado"), ("rechazado", "No autorizado")]
    lote = models.ForeignKey("Lote", on_delete=models.SET_NULL, null=True, blank=True, related_name="pedidos")
    folio = models.CharField(max_length=12, blank=True, help_text="Folio de la autorización: L-0003/01.")
    respuesta_empresa = models.CharField("respuesta de la empresa", max_length=10, choices=RESPUESTAS, blank=True)
    # La autorización firmada (y con huella, si el sindicato la pide) escaneada (HU37)
    autorizacion_escaneada = models.FileField(upload_to="autorizaciones/", storage=almacen_privado, blank=True, default="", db_default="")

    class Meta:
        ordering = ["-id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(cliente__isnull=False, invitado__isnull=True) | Q(cliente__isnull=True, invitado__isnull=False),
                name="pedido_de_cliente_o_invitado",
            ),
            models.CheckConstraint(condition=Q(cubre__lte=models.F("total")), name="pedido_cubre_hasta_el_total"),
        ]

    @property
    def numero(self):
        """OA-0009 para el pedido 9."""
        return f"OA-{self.pk:04d}"

    @property
    def paga(self):
        """Lo que paga el cliente: el total menos lo que cubre la empresa."""
        return self.total - self.cubre

    @property
    def valor_cuota(self):
        """Valor de cada cuota, redondeado hacia arriba (0 si no hay cuotas)."""
        return -(-self.paga // self.cuotas) if self.cuotas else 0

    def comprador(self):
        """El Usuario o el ClienteInvitado que hizo el pedido."""
        return self.cliente or self.invitado

    def registrar(self, texto, responsable, estado=""):
        """Agrega una línea al historial: qué pasó, cuándo y quién (RF11)."""
        return self.historial.create(texto=texto, responsable=responsable, estado=estado)

    # Qué estado puede seguir a cuál (diagrama de estados del pedido, Evaluación 4).
    # Todas las vistas (personal, cliente y lotes) pasan por cambiar_estado.
    TRANSICIONES = {
        "recibido": {"en_laboratorio", "cancelado"},
        "por_autorizar": {"recibido", "rechazado", "cancelado"},
        "rechazado": {"recibido", "cancelado"},
        "en_laboratorio": {"listo"},
        "listo": {"retirado"},
    }

    def validar_transicion(self, estado):
        """Lanza TransicionNoPermitida si el diagrama no permite pasar a ese estado."""
        if estado not in self.TRANSICIONES.get(self.estado, set()):
            raise TransicionNoPermitida(f"{self.numero}: {self.estado} -> {estado}")

    @transaction.atomic
    def cambiar_estado(self, estado, texto, responsable, etapa=None):
        """Cambia el estado y lo deja en el historial (HU11). etapa: lo que
        queda en el historial si no es el estado (ej. "autorizado")."""
        self.validar_transicion(estado)
        self.estado = estado
        self.save(update_fields=["estado"])
        return self.registrar(texto, responsable, etapa or estado)

    def __str__(self):
        return f"{self.numero if self.pk else 'Pedido nuevo'} · {self.comprador()}"


class LineaPedido(models.Model):
    """Una línea del presupuesto aceptado: armazón, cristal, tratamiento o,
    en el pedido grupal, los lentes de un trabajador."""

    pedido = models.ForeignKey(Pedido, on_delete=models.CASCADE, related_name="lineas")
    descripcion = models.CharField("descripción", max_length=200)
    monto = models.PositiveIntegerField("monto (CLP)")
    # Solo en el pedido grupal de una empresa sin convenio: de quién son los lentes
    trabajador_nombre = models.CharField("trabajador", max_length=150, blank=True)
    trabajador_rut = models.CharField("RUT del trabajador", max_length=12, blank=True)
    receta = models.ForeignKey("recetas.Receta", on_delete=models.PROTECT, null=True, blank=True, related_name="+")

    class Meta:
        ordering = ["id"]
        verbose_name = "línea del pedido"
        verbose_name_plural = "líneas del pedido"

    def __str__(self):
        return f"{self.descripcion}: {opciones.pesos(self.monto)}"


class HistorialPedido(models.Model):
    """Cada cambio del pedido con fecha, hora y responsable (HU10, HU11)."""

    pedido = models.ForeignKey(Pedido, on_delete=models.CASCADE, related_name="historial")
    # Estado al que pasó, o un hito sin cambio de estado ("firmado", "lote"); vacío si es solo una nota
    estado = models.CharField(max_length=20, blank=True)       # "pago_comprobante" tiene 16 letras
    texto = models.CharField(max_length=200)
    fecha = models.DateTimeField(auto_now_add=True)
    # Nombre y no ForeignKey: puede ser un invitado o "Sistema", y debe seguir
    # leyéndose aunque la cuenta se borre.
    responsable = models.CharField(max_length=150)

    class Meta:
        ordering = ["fecha", "id"]
        verbose_name = "historial del pedido"
        verbose_name_plural = "historial de los pedidos"

    def __str__(self):
        return f"{self.pedido.numero} · {self.texto}"

class ContadorPedido(models.Model):
    """Coordina la asignación consecutiva de números de pedido."""

    ultimo_numero = models.PositiveIntegerField(default=0)

    def __str__(self):
        return f"Último número de pedido: {self.ultimo_numero}"


class ImportacionTemporal(models.Model):
    """Respaldo y marcador idempotente de la importación del archivo anterior."""

    huella = models.CharField(max_length=64, unique=True)
    datos = models.JSONField()
    creada = models.DateTimeField(auto_now_add=True)

# Cómo da su conformidad quien recibe los lentes (retiro y entrega de una garantía)
METODOS_CONFORMIDAD = [("dibujo", "firma dibujada"), ("codigo", "código por correo"), ("qr", "QR de la cédula")]


class Garantia(models.Model):
    """Reclamo de garantía de un pedido ya retirado (HU17, HU38).

    Su número es G-0001, G-0002... (sale del id). "activa" en False la oculta
    sin borrarla. Lo que pasa con ella queda en HistorialGarantia.
    """

    TIPOS = [
        ("garantia", "Garantía"),
        ("reclamo", "Reclamo"),
    ]

    # HU38: "resuelta" = ya se sabe qué se hizo y los lentes esperan al cliente;
    # "entregada" = el cliente los recibió con su conformidad.
    ESTADOS = [
        ("recibida", "Recibida"),
        ("en_revision", "En revisión"),
        ("en_laboratorio", "Enviada a laboratorio"),
        ("recibida_laboratorio", "Recibida del laboratorio"),
        ("resuelta", "Lista para entregar"),
        ("entregada", "Entregada"),
        ("rechazada", "Sin garantía"),
    ]

    pedido = models.ForeignKey(
        Pedido,
        on_delete=models.PROTECT,
        related_name="garantias",
    )
    tipo = models.CharField(max_length=15, choices=TIPOS, default="garantia")
    motivo = models.CharField(max_length=60)
    detalle = models.TextField()
    estado = models.CharField(
        max_length=20,
        choices=ESTADOS,
        default="recibida",
    )
    laboratorio = models.CharField(max_length=100, blank=True)
    accion = models.CharField(max_length=80, blank=True)
    respuesta = models.TextField(blank=True)
    creada = models.DateTimeField(auto_now_add=True)          # fecha de recepción del reclamo
    activa = models.BooleanField(default=True)

    # Seguimiento con el laboratorio (HU38). db_default: el script .sql de
    # datos de muestra inserta garantías sin estas columnas.
    folio_laboratorio = models.CharField("folio del laboratorio", max_length=30, blank=True, default="", db_default="")
    enviada_laboratorio = models.DateTimeField("enviada al laboratorio el", null=True, blank=True)
    recibida_laboratorio = models.DateTimeField("recibida del laboratorio el", null=True, blank=True)

    # Entrega al cliente con su conformidad (HU38): firma, código o QR de la cédula
    entrega_metodo = models.CharField("conformidad de la entrega", max_length=6, choices=METODOS_CONFORMIDAD,
                                      blank=True, default="", db_default="")
    entrega_firma = models.CharField(max_length=40, blank=True, default="", db_default="", editable=False,
                                     help_text="PNG en privado/firmas/ (archivos_firma.py).")
    entrega_serie_cedula = models.CharField(max_length=20, blank=True, default="", db_default="")
    entregada = models.DateTimeField("entregada el", null=True, blank=True)
    entregada_por = models.CharField(max_length=150, blank=True, default="", db_default="")

    @property
    def numero(self):
        return f"G-{self.pk:04d}" if self.pk else "Garantía nueva"

    def __str__(self):
        return f"{self.numero} · {self.pedido.numero}"


class HistorialGarantia(models.Model):
    """Cada paso de la garantía: estado, texto, fecha y quién lo hizo."""

    garantia = models.ForeignKey(
        Garantia,
        on_delete=models.PROTECT,
        related_name="historial",
    )
    estado = models.CharField(max_length=20, blank=True)
    texto = models.CharField(max_length=200)
    fecha = models.DateTimeField(auto_now_add=True)
    responsable = models.CharField(max_length=150)

    class Meta:
        ordering = ["fecha", "id"]

    def __str__(self):
        return f"{self.garantia.numero} · {self.texto}"


class ArchivoGarantia(models.Model):
    """Foto que sube el cliente con su reclamo (JPG o PNG, en multimedia/garantias/)."""

    garantia = models.ForeignKey(
        Garantia,
        on_delete=models.PROTECT,
        related_name="archivos",
    )
    archivo = models.FileField(upload_to="garantias/", storage=almacen_privado)
    tipo_archivo = models.CharField(max_length=20)
    tamano = models.PositiveIntegerField()
    fecha_carga = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Archivo de {self.garantia.numero}"

class OrdenTrabajo(models.Model):
    """Orden de trabajo del laboratorio (HU12): cualquier trabajador la sigue.

    Su número es OT-0001, OT-0002... (sale del id). Lo que pasa con ella
    (creada, reasignada, recibida) queda en HistorialPedido con estado "orden".
    """

    pedido = models.OneToOneField(Pedido, on_delete=models.PROTECT, related_name="orden")
    laboratorio = models.CharField(max_length=100)
    responsable = models.CharField(max_length=150)
    observaciones = models.TextField(blank=True)
    creada = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "orden de trabajo"
        verbose_name_plural = "órdenes de trabajo"

    @property
    def numero(self):
        return f"OT-{self.pk:04d}" if self.pk else "Orden nueva"

    def __str__(self):
        return f"{self.numero} · {self.pedido.numero}"


class Pago(models.Model):
    """Seña del 50 % o saldo al retirar (particular y empresa sin convenio).

    recibido=False: el cliente avisó cómo pagará la seña (en la óptica, o
    subió el comprobante de la transferencia) y falta que el personal la
    registre. Al registrarla pasa a recibido=True con el medio, la fecha y
    quién la registró.
    """

    TIPOS = [("sena", "Seña"), ("saldo", "Saldo")]

    pedido = models.ForeignKey(Pedido, on_delete=models.PROTECT, related_name="pagos")
    tipo = models.CharField(max_length=5, choices=TIPOS)
    monto = models.PositiveIntegerField("monto (CLP)")
    medio = models.CharField("medio de pago", max_length=15, blank=True)          # opciones.MEDIOS_PAGO
    comprobante = models.FileField(upload_to="comprobantes/", storage=almacen_privado, blank=True)
    recibido = models.BooleanField(default=True)
    fecha = models.DateTimeField(default=timezone.now)
    registrado_por = models.CharField(max_length=150)

    class Meta:
        ordering = ["fecha", "id"]
        constraints = [models.UniqueConstraint(fields=["pedido", "tipo"], name="un_pago_de_cada_tipo")]

    def __str__(self):
        return f"{self.get_tipo_display()} de {self.pedido.numero}: {opciones.pesos(self.monto)}"


class Retiro(models.Model):
    """Retiro de los lentes con la conformidad de quien retira (HU16, HU25, HU26, HU30)."""

    QUIEN = [("titular", "Titular"), ("tercero", "Otra persona")]
    METODOS = METODOS_CONFORMIDAD

    pedido = models.OneToOneField(Pedido, on_delete=models.PROTECT, related_name="retiro")
    quien = models.CharField(max_length=7, choices=QUIEN)
    nombre = models.CharField(max_length=150)
    rut = models.CharField("RUT", max_length=12)
    relacion = models.CharField("relación con el titular", max_length=30, blank=True)
    metodo = models.CharField("método de conformidad", max_length=6, choices=METODOS)
    firma_archivo = models.CharField(max_length=40, blank=True, editable=False,
                                     help_text="PNG en privado/firmas/ (archivos_firma.py).")
    # HU30: N° de serie de la cédula leído del QR (no se guarda ninguna imagen de la cédula).
    # db_default: el script .sql de datos de muestra inserta retiros sin esta columna.
    serie_cedula = models.CharField("N° de serie de la cédula", max_length=20, blank=True, default="", db_default="")
    fecha = models.DateTimeField(auto_now_add=True)
    responsable = models.CharField(max_length=150)

    def __str__(self):
        return f"Retiro de {self.pedido.numero} · {self.nombre}"


class Lote(models.Model):
    """Lote de autorización de descuento por planilla para una empresa (HU28, HU37).

    Flujo: por_revisar (lo arma el trabajador) -> enviado (la gerente lo
    envía) -> respondido (todos sus pedidos tienen respuesta_empresa).
    """

    ESTADOS = [
        ("por_revisar", "Por revisar"),
        ("enviado", "Enviado a la empresa"),
        ("respondido", "Respondido"),
    ]

    convenio = models.ForeignKey("convenios.Convenio", on_delete=models.PROTECT, related_name="lotes")
    estado = models.CharField(max_length=11, choices=ESTADOS, default="por_revisar")
    creado = models.DateTimeField(auto_now_add=True)
    creado_por = models.CharField(max_length=150)
    enviado = models.DateTimeField(null=True, blank=True)
    enviado_por = models.CharField(max_length=150, blank=True)
    respondido = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-id"]

    @property
    def numero(self):
        return f"L-{self.pk:04d}" if self.pk else "Lote nuevo"

    def __str__(self):
        return f"{self.numero} · {self.convenio.empresa}"


class OpcionLente(models.Model):
    """Cristal o tratamiento que se ofrece al pedir lentes; lo edita la gerente.

    El pedido guarda el "valor" (y copia nombre y precio en sus líneas), así
    que no se borra: se desactiva y deja de ofrecerse.
    """

    TIPOS = [("cristal", "Cristal"), ("tratamiento", "Tratamiento")]

    tipo = models.CharField(max_length=11, choices=TIPOS)
    valor = models.SlugField(max_length=20, unique=True, editable=False, help_text="Lo que guarda el pedido.")
    nombre = models.CharField(max_length=40)
    detalle = models.CharField(max_length=80, blank=True)
    precio = models.PositiveIntegerField("precio (CLP)")
    plazo = models.CharField("plazo de entrega", max_length=30, blank=True, help_text="Solo cristales. Ej.: 3 días hábiles")
    dias_plazo = models.PositiveSmallIntegerField("máximo de días hábiles", default=0,
                                                  help_text="Solo cristales: el pedido grupal toma el plazo mayor.")
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ["tipo", "id"]
        verbose_name = "cristal o tratamiento"
        verbose_name_plural = "cristales y tratamientos"

    def precio_clp(self):
        return opciones.pesos(self.precio)

    def __str__(self):
        return f"{self.get_tipo_display()} {self.nombre}"


class Laboratorio(models.Model):
    """Laboratorio al que se envían las órdenes de trabajo y las garantías.

    La orden copia el nombre, así que no se borra: se desactiva.
    """

    nombre = models.CharField(max_length=100, unique=True)
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return self.nombre


class PoliticaGarantia(models.Model):
    """Garantía que ofrece la óptica (qué cubre y por cuántos meses desde el retiro).

    La define la gerente y el cliente la ve en "Garantía". Se puede reclamar
    hasta el plazo más largo de las activas; la óptica revisa cada caso.
    """

    nombre = models.CharField(max_length=60)
    cobertura = models.TextField("qué cubre y qué no")
    meses = models.PositiveSmallIntegerField("meses desde el retiro")
    activa = models.BooleanField(default=True)

    class Meta:
        ordering = ["id"]
        verbose_name = "garantía de la óptica"
        verbose_name_plural = "garantías de la óptica"

    def __str__(self):
        return f"{self.nombre} ({self.meses} meses)"
