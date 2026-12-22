from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator, MaxValueValidator, MinValueValidator
from django.db import models
from django.urls import reverse
from django.utils import timezone

from apps.nucleo.almacen import almacen_privado
from apps.nucleo.archivos import sha256
from apps.pedidos.opciones import PARENTESCOS
from apps.usuarios.validadores import formatear_rut, validar_rut


class Beneficiario(models.Model):
    """Persona que usará los lentes cuando no es el titular (HU08, RF08).

    Si el pedido es para el titular no se crea un beneficiario: el titular
    es el mismo Usuario.
    """

    titular = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="beneficiarios")
    nombre = models.CharField("nombre completo", max_length=150)
    rut = models.CharField("RUT", max_length=12, validators=[validar_rut])
    parentesco = models.CharField(max_length=10, choices=PARENTESCOS)

    class Meta:
        # Un titular no registra dos veces a la misma persona
        constraints = [models.UniqueConstraint(fields=["titular", "rut"], name="beneficiario_unico_por_titular")]

    def save(self, *args, **kwargs):
        # Mismo formato que el RUT del titular: 15.234.678-9
        self.rut = formatear_rut(self.rut)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.nombre} ({self.get_parentesco_display()} de {self.titular.get_full_name()})"


class ClienteInvitado(models.Model):
    """Persona que pide sin crear una cuenta (modo invitado, HU32).

    Se crea al firmar el presupuesto, uno por pedido: el RUT lo escribe el
    invitado y nadie lo comprueba, así que no se reutiliza ni se mezcla con
    los datos de otro pedido. Está aquí, junto a Beneficiario, porque es el
    dueño de la receta que sube. Su pedido lo apunta con Pedido.invitado.
    """

    nombres = models.CharField(max_length=60)
    apellidos = models.CharField(max_length=60)
    rut = models.CharField("RUT", max_length=12, validators=[validar_rut])
    correo = models.EmailField()
    telefono = models.CharField("teléfono", max_length=15)
    correo_verificado_en = models.DateTimeField("fecha de verificación del correo")
    # Ley N° 21.719: qué versión del aviso de datos personales leyó y cuándo
    datos_personales_version = models.CharField("versión del aviso leído", max_length=30)
    datos_personales_leidos_en = models.DateTimeField("fecha de toma de conocimiento")
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "cliente invitado"
        verbose_name_plural = "clientes invitados"

    def save(self, *args, **kwargs):
        self.rut = formatear_rut(self.rut)
        super().save(*args, **kwargs)

    def get_full_name(self):
        return f"{self.nombres} {self.apellidos}"

    @classmethod
    def pasar_a_cuenta(cls, usuario):
        """HU32: pasa a la cuenta nueva los pedidos y recetas que hizo como invitado.

        Pide el mismo RUT y el mismo correo (ya verificado en los dos): el RUT
        del invitado nadie lo comprueba, así que solo con el RUT cualquiera
        podría quedarse con pedidos y recetas ajenos. Devuelve cuántos pedidos pasó.
        """
        pedidos = 0
        for invitado in cls.objects.filter(rut=usuario.username, correo__iexact=usuario.email):
            pedidos += invitado.pedidos.update(cliente=usuario, invitado=None)
            invitado.recetas.update(titular=usuario, invitado=None)
        return pedidos

    def __str__(self):
        return f"{self.get_full_name()} ({self.rut}, sin cuenta)"


def un_anio_despues(fecha):
    """Fecha en que vence la receta (un año después de la emisión)."""
    try:
        return fecha.replace(year=fecha.year + 1)
    except ValueError:                     # 29 de febrero
        return fecha.replace(year=fecha.year + 1, day=28)


def meses_entre(desde, hasta):
    """Meses completos entre dos fechas, como los cuenta el calendario
    (del 9 de octubre al 8 de diciembre es 1 mes, no 2)."""
    meses = (hasta.year - desde.year) * 12 + hasta.month - desde.month
    return meses - (hasta.day < desde.day)


class TransicionNoPermitida(Exception):
    """Un cambio de estado de la receta que el diagrama de estados no permite."""


def ruta_receta(receta, nombre):
    """Guarda el archivo con un nombre al azar: una receta es un dato de salud
    y su URL no debe poder adivinarse. Ej: recetas/3f9c...e1.pdf"""
    return f"recetas/{uuid4().hex}{Path(nombre).suffix.lower()}"


def validar_cuarto(valor):
    """Las dioptrías van de 0,25 en 0,25 (ej.: -1,75)."""
    if valor % Decimal("0.25"):
        raise ValidationError("Las dioptrías van de 0,25 en 0,25 (por ejemplo -1,75).")


def dioptrias(nombre, minimo, maximo):
    """Campo opcional en dioptrías (esfera, cilindro o adición)."""
    return models.DecimalField(nombre, max_digits=4, decimal_places=2, null=True, blank=True,
                               validators=[MinValueValidator(minimo), MaxValueValidator(maximo), validar_cuarto])


def eje(nombre):
    """Campo opcional con el eje del cilindro, en grados (0 a 180)."""
    return models.PositiveSmallIntegerField(nombre, null=True, blank=True, validators=[MaxValueValidator(180)])


class Receta(models.Model):
    """Receta que sube el cliente: propia o de otro profesional (HU05, RF05).

    La óptica solo revisa que no tenga más de un año (HU06).
    """

    ESTADOS = [
        ("por_revisar", "Por revisar"),
        ("revisada", "Revisada"),
        ("vencida", "Vencida"),
    ]

    # El dueño es el titular (cliente con cuenta) o un invitado: uno de los dos, nunca ambos
    titular = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, blank=True, related_name="recetas")
    invitado = models.ForeignKey(ClienteInvitado, on_delete=models.CASCADE, null=True, blank=True, related_name="recetas")
    # Vacío si la receta es del titular
    beneficiario = models.ForeignKey(Beneficiario, on_delete=models.CASCADE, null=True, blank=True, related_name="recetas")
    # En privado/archivos/recetas/: sin URL pública, solo por ver_receta (apps/nucleo/almacen.py)
    archivo = models.FileField(upload_to=ruta_receta, storage=almacen_privado,
                               validators=[FileExtensionValidator(["jpg", "jpeg", "png", "pdf"])])
    # El archivo se guarda con un nombre al azar; este es el que tenía al subirlo (para mostrarlo)
    nombre_original = models.CharField("nombre del archivo", max_length=255, blank=True, editable=False)
    # SHA-256 del archivo al subirlo (PS-10): al abrirlo se comprueba que no se alteró.
    # Vacío en las recetas anteriores a este campo (y en las del script de datos), que no se comprueban.
    sha256 = models.CharField("SHA-256 del archivo", max_length=64, blank=True, default="", db_default="", editable=False)
    fecha_emision = models.DateField("fecha de emisión")
    subida_en = models.DateTimeField("subida el", auto_now_add=True)
    estado = models.CharField(max_length=12, choices=ESTADOS, default="por_revisar")
    # Quién y cuándo la revisó (HU06)
    revisada_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                     related_name="recetas_revisadas")
    revisada_en = models.DateTimeField(null=True, blank=True)

    # Graduación: la copia el personal desde el archivo de la receta para la
    # orden de trabajo (HU12). Todo es opcional: vacío = se llena a mano.
    # od = ojo derecho, oi = ojo izquierdo.
    od_esfera = dioptrias("esfera ojo derecho", -20, 20)
    od_cilindro = dioptrias("cilindro ojo derecho", -10, 10)
    od_eje = eje("eje ojo derecho")
    od_adicion = dioptrias("adición ojo derecho", 0, 4)
    oi_esfera = dioptrias("esfera ojo izquierdo", -20, 20)
    oi_cilindro = dioptrias("cilindro ojo izquierdo", -10, 10)
    oi_eje = eje("eje ojo izquierdo")
    oi_adicion = dioptrias("adición ojo izquierdo", 0, 4)
    distancia_pupilar = models.DecimalField("distancia pupilar (mm)", max_digits=3, decimal_places=1, null=True, blank=True,
                                            validators=[MinValueValidator(40), MaxValueValidator(80)])

    class Meta:
        ordering = ["-subida_en"]          # la más reciente primero
        constraints = [models.CheckConstraint(
            condition=models.Q(titular__isnull=False, invitado__isnull=True) | models.Q(titular__isnull=True, invitado__isnull=False),
            name="receta_de_titular_o_invitado",
        )]

    # Qué estado puede seguir a cuál (diagrama de estados de la receta, Evaluación 4).
    # De vencida a revisada solo si se marcó por error y aún no cumple un año.
    TRANSICIONES = {
        "por_revisar": {"revisada", "vencida"},
        "revisada": {"vencida"},
        "vencida": {"revisada"},
    }

    @property
    def numero(self):
        """R-0005 para la receta 5 (así sale en el registro de actividad)."""
        return f"R-{self.pk:04d}"

    def marcar(self, estado, responsable):
        """
        Cambia el estado según TRANSICIONES y anota quién y cuándo.
        Devuelve True si la receta recién quedó vencida (hay que avisar al
        cliente). Un cambio que el diagrama no permite lanza TransicionNoPermitida.
        """
        if estado not in self.TRANSICIONES.get(self.estado, set()):
            raise TransicionNoPermitida(f"{self.estado} -> {estado}")
        if estado == "revisada" and self.esta_vencida():
            raise TransicionNoPermitida("la receta tiene más de un año")
        self.estado, self.revisada_por, self.revisada_en = estado, responsable, timezone.now()
        self.save(update_fields=["estado", "revisada_por", "revisada_en"])
        return estado == "vencida"

    def duenio(self):
        """Quien subió la receta: el Usuario titular o el ClienteInvitado."""
        return self.titular or self.invitado

    def vence(self):
        return un_anio_despues(self.fecha_emision)

    def esta_vencida(self):
        return self.vence() < timezone.localdate()

    def clean(self):
        # Solo se puede asociar a un beneficiario del mismo titular
        if self.beneficiario and self.beneficiario.titular_id != self.titular_id:
            raise ValidationError({"beneficiario": "Ese beneficiario no pertenece al titular."})
        if self.fecha_emision and self.fecha_emision > timezone.localdate():
            raise ValidationError({"fecha_emision": "La fecha de emisión no puede ser futura."})

    def save(self, *args, **kwargs):
        # Al subirla con más de un año ya queda vencida: no hay nada que revisar
        if self._state.adding and self.esta_vencida():
            self.estado = "vencida"
        # Antes de super().save() el archivo todavía tiene su nombre original
        if self._state.adding and not self.nombre_original:
            self.nombre_original = Path(self.archivo.name).name
        if self._state.adding and not self.sha256:
            self.sha256 = sha256(self.archivo)
        super().save(*args, **kwargs)

    def archivo_integro(self):
        """False si el archivo guardado ya no tiene el SHA-256 con que se subió; True si coincide o no hay hash."""
        if not self.sha256:
            return True
        with self.archivo.open("rb") as archivo:
            return sha256(archivo) == self.sha256

    def graduacion(self):
        """La graduación como texto para la orden de trabajo ("+1.25", "90°"),
        o None si el personal todavía no la copia."""
        def ojo(prefijo):
            esfera, cilindro, grados, adicion = (getattr(self, f"{prefijo}_{campo}")
                                                 for campo in ("esfera", "cilindro", "eje", "adicion"))
            return {
                "esfera": "" if esfera is None else f"{esfera:+.2f}",
                "cilindro": "" if cilindro is None else f"{cilindro:+.2f}",
                "eje": "" if grados is None else f"{grados}°",
                "adicion": "" if adicion is None else f"{adicion:+.2f}",
            }
        datos = {"od": ojo("od"), "oi": ojo("oi"),
                 "dp": "" if self.distancia_pupilar is None else f"{float(self.distancia_pupilar):g}"}
        tiene_algo = datos["dp"] or any(datos["od"].values()) or any(datos["oi"].values())
        return datos if tiene_algo else None

    def como_dict(self):
        """Los datos que usan las plantillas (fechas como texto)."""
        persona = self.beneficiario
        if self.invitado:
            titular, rut = f"{self.invitado.get_full_name()} (sin cuenta)", self.invitado.rut
        else:
            titular, rut = self.titular.get_full_name() or self.titular.username, self.titular.rut_persona()
        return {
            "pk": self.pk,
            "archivo": self.nombre_original,
            "url": reverse("recetas:ver", args=[self.pk]),      # vista protegida: solo el dueño y el personal
            "emitida": f"{self.fecha_emision:%d/%m/%Y}",
            "vence": f"{self.vence():%d/%m/%Y}",
            "vencida": self.esta_vencida(),
            "meses": meses_entre(self.fecha_emision, timezone.localdate()),
            "estado": self.estado,
            "subida": f"{timezone.localtime(self.subida_en):%d/%m/%Y}",
            "revisada_por": self.revisada_por.get_full_name() if self.revisada_por else "",
            "revisada_el": f"{timezone.localtime(self.revisada_en):%d/%m/%Y}" if self.revisada_en else "",
            # De quién es la receta: el titular o su carga
            "cliente": f"{persona.nombre} (carga de {titular})" if persona else titular,
            "rut": persona.rut if persona else rut,
            "graduacion": self.graduacion(),                    # None si aún no se copia
            # Los mismos campos como números, para llenar el formulario de la graduación
            "valores": {campo: "" if getattr(self, campo) is None else str(getattr(self, campo))
                        for campo in ("od_esfera", "od_cilindro", "od_eje", "od_adicion", "oi_esfera",
                                      "oi_cilindro", "oi_eje", "oi_adicion", "distancia_pupilar")},
        }

    def __str__(self):
        persona = self.beneficiario.nombre if self.beneficiario else self.duenio().get_full_name()
        return f"Receta de {persona} (emitida {self.fecha_emision:%d/%m/%Y})"


DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]

class HistorialReceta(models.Model):
    """Lo que hace el personal con una receta: abrirla, copiar la graduación y
    marcarla (ISO/IEC 27002 8.15 y Ley N° 21.719: saber quién vio un dato de
    salud). Sale en el registro de actividad de la gerencia, tipo "Recetas"."""

    receta = models.ForeignKey(Receta, on_delete=models.CASCADE, related_name="historial")
    fecha = models.DateTimeField(auto_now_add=True)
    responsable = models.CharField(max_length=150)
    texto = models.CharField(max_length=200)

    class Meta:
        ordering = ["-fecha"]

    @classmethod
    def anotar(cls, receta, usuario, texto):
        return cls.objects.create(receta=receta, texto=texto,
                                  responsable=usuario.get_full_name().strip() or usuario.username)

    def __str__(self):
        return f"{self.receta.numero} · {self.texto}"


MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre"]


def texto_dia(dia):
    """Ej.: "jueves 19 de noviembre"."""
    return f"{DIAS[dia.weekday()]} {dia.day} de {MESES[dia.month - 1]}"


class Cita(models.Model):
    """Examen visual en la óptica para quien no tiene receta vigente (HU07, RF07).

    Una cita "agendada" por día y hora: se revisa al agendar (views_citas),
    porque MariaDB no permite un índice único solo para las agendadas.
    """

    ESTADOS = [
        ("agendada", "Agendada"),
        ("atendida", "Atendida"),
        ("no_asistio", "No asistió"),
        ("cancelada", "Cancelada"),
    ]

    titular = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="citas")
    # Para quién es: el titular, una de sus cargas o un trabajador de su empresa (solo nombre y RUT)
    beneficiario = models.ForeignKey(Beneficiario, on_delete=models.SET_NULL, null=True, blank=True, related_name="citas")
    para = models.CharField("para", max_length=150)
    para_rut = models.CharField("RUT de quien se atiende", max_length=12)
    # Vacío = en la óptica; si no, en el operativo en terreno de su convenio
    operativo = models.ForeignKey("Operativo", on_delete=models.CASCADE, null=True, blank=True, related_name="citas")
    dia = models.DateField("día")
    hora = models.TimeField()
    motivo = models.CharField(max_length=100, default="Examen visual (receta nueva)")
    estado = models.CharField(max_length=10, choices=ESTADOS, default="agendada")
    creada = models.DateTimeField(auto_now_add=True)
    # Quién del personal la marcó atendida, no asistió o cancelada
    registrada_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                       related_name="citas_registradas")

    class Meta:
        ordering = ["dia", "hora"]

    # Los nombres que leen las plantillas
    @property
    def numero(self):
        return f"C-{self.pk:04d}"

    @property
    def dia_texto(self):
        return texto_dia(self.dia)

    @property
    def estado_texto(self):
        return self.get_estado_display()

    @property
    def proxima(self):
        return self.estado == "agendada" and self.dia >= timezone.localdate()

    @property
    def lugar(self):
        return self.operativo.lugar if self.operativo_id else "Óptica Amaru"

    def __str__(self):
        return f"Cita {self.numero} · {self.dia:%d/%m/%Y} {self.hora:%H:%M} · {self.para}"


class HoraBloqueada(models.Model):
    """Día u hora en que la óptica no recibe citas: la desactiva la gerente (HU07).

    Sin hora = el día completo. Para volver a activarla se borra la fila.
    """

    dia = models.DateField("día")
    hora = models.TimeField(null=True, blank=True)
    motivo = models.CharField(max_length=100, blank=True)
    creada_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    creada = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["dia", "hora"]
        verbose_name = "hora bloqueada"
        verbose_name_plural = "horas bloqueadas"

    def __str__(self):
        cuando = f"{self.hora:%H:%M}" if self.hora else "todo el día"
        return f"{self.dia:%d/%m/%Y} · {cuando}"


class Operativo(models.Model):
    """Operativo en terreno: la óptica atiende fuera de la tienda (HU07).

    Puede ser una empresa con convenio, un jardín infantil, una feria o un
    evento social: la gerente escribe a dónde va en "nombre". Es un
    calendario interno: los clientes no agendan en él (la empresa o quien
    organiza le manda a la óptica la lista de quienes se atienden). Las
    horas van cada 30 minutos entre "desde" y "hasta", hasta "cupo" citas
    por hora (pueden ir varios ópticos). No usa los bloqueos de la óptica.
    """

    # A dónde va: texto libre (antes era solo un convenio). db_default: el
    # script .sql de datos de muestra puede insertar operativos sin nombre.
    nombre = models.CharField("a dónde va", max_length=100, default="", db_default="",
                              help_text="Ej.: Minera Ejemplo, Jardín infantil Los Copihues, feria de salud")
    # Opcional: los operativos antiguos guardan el convenio con el que se crearon
    convenio = models.ForeignKey("convenios.Convenio", on_delete=models.SET_NULL, null=True, blank=True,
                                 related_name="operativos")
    dia = models.DateField("día")
    desde = models.TimeField()
    hasta = models.TimeField(help_text="Hora en que termina: la última cita empieza 30 minutos antes.")
    lugar = models.CharField("dirección", max_length=150, help_text="Ej.: Faena Radomiro Tomic, policlínico")
    cupo = models.PositiveSmallIntegerField("citas por hora", default=1,
                                            validators=[MinValueValidator(1), MaxValueValidator(10)])
    creado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["dia", "desde"]
        verbose_name_plural = "operativos"

    # ----- Próximos y realizados -----
    # Un operativo queda "realizado" cuando ya pasó su día o, si es hoy,
    # cuando ya pasó su hora de término ("hasta").
    @staticmethod
    def _ya_termino():
        ahora = timezone.localtime()
        return models.Q(dia__lt=ahora.date()) | models.Q(dia=ahora.date(), hasta__lte=ahora.time())

    @classmethod
    def proximos(cls):
        return cls.objects.exclude(cls._ya_termino())

    @classmethod
    def realizados(cls):
        return cls.objects.filter(cls._ya_termino())

    @property
    def realizado(self):
        ahora = timezone.localtime()
        return self.dia < ahora.date() or (self.dia == ahora.date() and self.hasta <= ahora.time())

    def clean(self):
        if self.desde and self.hasta and self.desde >= self.hasta:
            raise ValidationError({"hasta": "Debe terminar después de la hora de inicio."})

    def horas(self):
        """"08:00", "08:30", ... hasta media hora antes de "hasta"."""
        inicio = datetime.combine(self.dia, self.desde)
        fin = datetime.combine(self.dia, self.hasta)
        horas = []
        while inicio + timedelta(minutes=30) <= fin:
            horas.append(inicio.strftime("%H:%M"))
            inicio += timedelta(minutes=30)
        return horas

    @property
    def dia_texto(self):
        return texto_dia(self.dia)

    @property
    def nombre_visible(self):
        """El nombre escrito o, en los antiguos, la empresa del convenio."""
        return self.nombre or (self.convenio.empresa if self.convenio_id else "Operativo en terreno")

    def __str__(self):
        return f"{self.nombre_visible} · {self.dia:%d/%m/%Y} {self.desde:%H:%M}-{self.hasta:%H:%M} · {self.lugar}"
