"""
Modelo de usuario del sistema Óptica Amaru.

Usuario hereda de AbstractUser (el usuario que ya trae Django, con contraseña,
nombre, apellido, correo, etc.) y le agrega los datos de la óptica.

El RUT se guarda en el campo "username" de Django: así se inicia sesión con el
RUT sin tener que programar nada extra.

IMPORTANTE: Los cambios en los campos del modelo se aplican mediante migraciones:
python manage.py makemigrations usuarios
python manage.py migrate """

from django.contrib.auth.models import AbstractUser
from django.db import models
from django.conf import settings

from .validadores import formatear_rut, validar_rut


class Usuario(AbstractUser):
    """Cuenta del sistema: cliente, trabajador o gerente."""

    # Opciones de rol: (valor que se guarda, texto que se muestra)
    ROLES = [
        ("cliente", "Cliente"),
        ("trabajador", "Trabajador de la óptica"),
        ("gerente", "Gerente/Administrador"),
    ]

    # Opciones de tipo de cliente (RF01)
    TIPOS_CLIENTE = [
        ("convenio", "Empresa en convenio"),
        ("empresa", "Empresa (sin convenio)"),
        ("particular", "Particular"),
    ]

    
    first_name = models.CharField("nombres", max_length=100)
    last_name = models.CharField("apellidos", max_length=100)

    #Usamos el campo username para guardar el RUT.
    username = models.CharField("RUT", max_length=12, unique=True, validators=[validar_rut])
    email = models.EmailField("correo", unique=True)
    telefono = models.CharField("teléfono", max_length=15, blank=True)
    domicilio = models.CharField(max_length=150, blank=True)
    rol = models.CharField(max_length=12, choices=ROLES, default="cliente")
    tipo_cliente = models.CharField("tipo de cliente", max_length=12, choices=TIPOS_CLIENTE, blank=True)
    convenio = models.ForeignKey("convenios.Convenio", on_delete=models.PROTECT, null=True, blank=True, related_name="clientes")
    datos_personales_leidos_en = models.DateTimeField("fecha de toma de conocimiento",null=True,blank=True,editable=False)
    datos_personales_version = models.CharField("versión del aviso leído",max_length=30,blank=True,default="",editable=False)
    correo_verificado_en = models.DateTimeField("fecha de verificación del correo",null=True,blank=True,editable=False,)
    # HU19: los avisos anteriores a esta fecha ya los leyó (la campana no los cuenta)
    notificaciones_vistas_en = models.DateTimeField("última vez que vio sus notificaciones", null=True, blank=True,
                                                    editable=False)
    # "Limpiar todo" en Notificaciones: los avisos anteriores a esta fecha ya no se muestran
    notificaciones_limpiadas_en = models.DateTimeField("última vez que limpió sus notificaciones", null=True,
                                                       blank=True, editable=False)
    # Límite de intentos de ingreso (PS-05): tras MAX_INTENTOS_INGRESO contraseñas
    # incorrectas seguidas, la cuenta queda bloqueada BLOQUEO_INGRESO_MINUTOS.
    # db_default: el script .sql de datos de muestra inserta usuarios sin estas columnas.
    intentos_fallidos = models.PositiveSmallIntegerField(default=0, db_default=0, editable=False)
    bloqueado_hasta = models.DateTimeField(null=True, blank=True, editable=False)

    def necesita_aviso_datos(self):
        """Indica si el cliente debe confirmar el aviso vigente."""
        return (
            self.datos_personales_leidos_en is None
            or self.datos_personales_version != settings.VERSION_AVISO_DATOS
        )

    def convenio_vigente(self):
        """El convenio con que pide hoy, o None. Vencido no da descuento, pero la
        cuenta sigue ligada: si la gerente amplía la vigencia, el descuento vuelve solo."""
        if self.tipo_cliente == "convenio" and self.convenio and self.convenio.esta_vigente():
            return self.convenio
        return None

    def convenio_vencido(self):
        """El convenio de la cuenta si ya venció (para avisarle en su inicio), o None."""
        if self.tipo_cliente == "convenio" and self.convenio and not self.convenio.esta_vigente():
            return self.convenio
        return None

    def rut_persona(self):
        """El RUT de la persona que usa la cuenta. La empresa sin convenio entra
        con el RUT de la empresa: ahí es el del encargado (DatosEmpresa)."""
        datos = getattr(self, "datos_empresa", None) if self.tipo_cliente == "empresa" else None
        return datos.encargado_rut if datos and datos.encargado_rut else self.username

    def save(self, *args, **kwargs):
        # El RUT siempre se guarda con el mismo formato: 15.234.678-9
        self.username = formatear_rut(self.username)
        # El superusuario (createsuperuser) es la gerente
        if self.is_superuser:
            self.rol = "gerente"
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.get_full_name() or self.username} ({self.get_rol_display()})"


class DatosEmpresa(models.Model):
    """Datos de la empresa representada por una cuenta de cliente.

    Solo para "Empresa (sin convenio)". La cuenta es de la EMPRESA: entra con
    el RUT de la empresa (Usuario.username = rut) y el correo de la empresa.
    El encargado es un dato de contacto que se cambia en "Mi cuenta" cuando
    cambia la persona; para su propio uso tiene una cuenta particular con su
    RUT. Las cuentas antiguas (encargado_rut vacío) entran con el RUT del
    encargado y siguen funcionando igual.
    A estas empresas la óptica les hace factura, por eso se guardan RUT,
    razón social, giro y dirección (entrevista con la clienta, 12-11-2026).
    """

    usuario = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="datos_empresa",
    )
    rut = models.CharField(
        "RUT de la empresa",
        max_length=12,
        validators=[validar_rut],
    )
    razon_social = models.CharField("razón social", max_length=150)
    giro = models.CharField(max_length=150)
    direccion = models.CharField("dirección", max_length=150)
    cargo = models.CharField("cargo del encargado", max_length=80)
    # db_default: el script .sql de datos de muestra inserta empresas sin esta columna.
    encargado_rut = models.CharField("RUT del encargado", max_length=12, blank=True, default="", db_default="",
                                     validators=[validar_rut])

    def save(self, *args, **kwargs):
        # Guarda el RUT siempre con puntos y guion (76.123.456-7)
        self.rut = formatear_rut(self.rut)
        if self.encargado_rut:
            self.encargado_rut = formatear_rut(self.encargado_rut)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.razon_social} ({self.rut})"


class CodigoVerificacion(models.Model):
    """Código temporal para verificar correo o recuperar contraseña."""

    PROPOSITOS = [
        ("verificar_correo", "Verificar correo"),
        ("recuperar_contrasena", "Recuperar contraseña"),
        ("firmar_presupuesto", "Firmar presupuesto"),
    ]

    usuario = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE,related_name="codigos_verificacion",)
    proposito = models.CharField(max_length=30,choices=PROPOSITOS,)
    correo_destino = models.EmailField()
    codigo_hash = models.CharField(max_length=128,editable=False,)
    creado_en = models.DateTimeField(auto_now_add=True,)
    expira_en = models.DateTimeField()
    intentos_fallidos = models.PositiveSmallIntegerField(default=0,)
    usado_en = models.DateTimeField(null=True,blank=True,editable=False,)
    invalidado_en = models.DateTimeField(null=True,blank=True,editable=False,)

    def __str__(self):
        return (
            f"{self.get_proposito_display()} "
            f"— usuario {self.usuario_id}"
        )
        
