"""Modelos del catálogo (HU34, HU35).

Parten de la tabla ARMAZON de la Evaluación 2. El stock pasa a ArmazonVariante
porque el cliente elige modelo, color y talla (HU09). Los tipos de cristal y
los tratamientos están en apps/pedidos (modelo OpcionLente).
"""

from django.core.validators import FileExtensionValidator
from django.db import models
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone

from .validadores import validar_tamano_documento, validar_tamano_foto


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


class Certificacion(models.Model):
    """Certificación (norma) que puede tener un armazón: ANSI Z87.1, ISO 12312-1...

    La carga la gerente en Catálogo > Certificaciones y se elige de una lista
    al crear o editar un armazón. El armazón copia el nombre (como el
    laboratorio en la orden de trabajo): si se cambia el nombre aquí, se
    cambia también en los armazones que la usan. Solo se puede eliminar si
    ningún armazón la usa; si no, se desactiva. Puede llevar el documento de
    la norma (PDF o imagen), opcional.
    """

    nombre = models.CharField(max_length=60, unique=True)
    detalle = models.CharField("qué certifica", max_length=200, blank=True)
    # El documento de la norma (PDF o imagen), opcional: la óptica lo descarga
    # de quien certifica y lo deja aquí para tenerlo a mano. db_default: el
    # script .sql de datos de muestra inserta certificaciones sin documento.
    archivo = models.FileField(
        "documento", upload_to="certificaciones/", blank=True, default="", db_default="",
        validators=[FileExtensionValidator(["pdf", "jpg", "jpeg", "png"]), validar_tamano_documento],
    )
    activa = models.BooleanField(default=True)

    class Meta:
        verbose_name = "certificación"
        verbose_name_plural = "certificaciones"
        ordering = ["-activa", "nombre"]

    def __str__(self):
        return self.nombre

    def armazones_que_la_usan(self):
        return Armazon.objects.filter(certificacion=self.nombre).count()



MAXIMO_BANNERS = 5           # para que el carrusel no sea eterno


class Banner(models.Model):
    """Imagen de publicidad de la óptica que ven los clientes (inicio y catálogo).

    La gerente la sube en Panel > Banners. Se muestran las activas cuyo
    período (desde / hasta, opcionales) incluye hoy, en el orden elegido.
    Al tocarla puede llevar al catálogo, a agendar una cita o a Contáctanos.
    Como máximo MAXIMO_BANNERS; cada uno con su posición (1, 2, ...) sin repetir.
    Se ven en un mosaico (uno grande y dos chicos que cambian cada 5 segundos):
    "ajuste" dice si la imagen se ve completa (con la misma imagen difuminada
    de fondo) o llena el recuadro recortando lo que sobra, y "enfoque" qué
    parte se deja al recortar (arriba, al centro o abajo).
    """

    AJUSTES = [("completa", "Mostrar la imagen completa (con fondo difuminado)"),
               ("llenar", "Llenar el recuadro (recorta lo que sobra)")]
    ENFOQUES = [("arriba", "Arriba"), ("centro", "Al centro"), ("abajo", "Abajo")]

    # A dónde lleva al tocarla: (valor, texto, nombre de la ruta)
    DESTINOS = [
        ("", "No lleva a ninguna parte", None),
        ("catalogo", "Catálogo de armazones", "catalogo:listado"),
        ("cita", "Agendar una cita", "pedidos:nueva_cita"),
        ("contacto", "Contáctanos", "contacto:contacto"),
    ]

    imagen = models.FileField(
        upload_to="banners/",
        validators=[FileExtensionValidator(["jpg", "jpeg", "png"]), validar_tamano_foto],
    )
    # Lo que dice la imagen: lo lee el lector de pantalla (alt) y lo ve la gerente en la lista
    texto = models.CharField("qué dice la imagen", max_length=120)
    destino = models.CharField("al tocarla lleva a", max_length=10, blank=True,
                               choices=[(valor, texto) for valor, texto, _ in DESTINOS])
    desde = models.DateField("se muestra desde", null=True, blank=True)
    hasta = models.DateField("se muestra hasta", null=True, blank=True)
    ajuste = models.CharField("cómo se ve la imagen", max_length=8, choices=AJUSTES,
                              default="completa", db_default="completa")
    enfoque = models.CharField("al recortar, mostrar", max_length=6, choices=ENFOQUES,
                               default="centro", db_default="centro")
    orden = models.PositiveSmallIntegerField("posición", default=1)
    activo = models.BooleanField(default=True)
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "banner"
        verbose_name_plural = "banners"
        ordering = ["orden", "-creado"]

    def __str__(self):
        return self.texto

    @classmethod
    def visibles(cls):
        """Los que ve hoy el cliente: activos y dentro de su período."""
        hoy = timezone.localdate()
        return cls.objects.filter(activo=True).filter(
            Q(desde__isnull=True) | Q(desde__lte=hoy), Q(hasta__isnull=True) | Q(hasta__gte=hoy))

    @property
    def enlace(self):
        ruta = next((nombre for valor, _, nombre in self.DESTINOS if valor == self.destino), None)
        return reverse(ruta) if ruta else ""

    @property
    def estado(self):
        """Para la lista de la gerente: (clase de insignia, texto)."""
        hoy = timezone.localdate()
        if not self.activo:
            return ("inactiva", "Desactivado")
        if self.desde and self.desde > hoy:
            return ("aviso", "Programado")
        if self.hasta and self.hasta < hoy:
            return ("inactiva", "Terminó")
        return ("activa", "Se muestra")
