"""Formulario de registro de clientes de Óptica Amaru."""

from datetime import timedelta

from django import forms
from django.conf import settings
from django.contrib.auth.forms import AuthenticationForm, BaseUserCreationForm
from django.db import transaction
from django.utils import timezone

from apps.convenios.models import Convenio
from .models import Usuario
from .validadores import normalizar_rut


MENSAJE_CODIGO_CONVENIO = "El código de convenio no existe o ya no está vigente."


def convenio_con_codigo(codigo):
    """El convenio vigente con ese código (ya en mayúsculas), o None.
    Lo usan el registro y "Mi cuenta" (views_cuenta.CodigoConvenioForm)."""
    convenio = Convenio.objects.filter(codigo=codigo).first()
    return convenio if convenio and convenio.esta_vigente() else None


class RegistroForm(BaseUserCreationForm):
    """
    Valida los datos del registro de clientes.

    BaseUserCreationForm aporta password1 y password2,
    comprueba las contraseñas y prepara su hash al guardar.
    Si el cliente es "Empresa (sin convenio)", también exige los datos
    de la empresa para la factura (se guardan en DatosEmpresa). La cuenta
    de empresa entra con el RUT de la EMPRESA: clean() lo pasa a
    "username" y deja el RUT del encargado en cleaned_data["encargado_rut"].
    """

    tipo_cliente = forms.ChoiceField(
        label="¿Cómo compras tus lentes?",
        choices=Usuario.TIPOS_CLIENTE,
        error_messages={
            "required": "Selecciona un tipo de cliente.",
            "invalid_choice": "Selecciona un tipo de cliente válido.",
        },
    )

    # Ley N° 21.719 (HU27): se acepta ANTES de llenar el formulario. La vista
    # guarda la fecha y la versión del aviso en el Usuario (igual que
    # TomaConocimientoForm al primer ingreso de las cuentas antiguas).
    toma_conocimiento = forms.BooleanField(
        required=True,
        error_messages={"required": "Marca que leíste cómo usamos tus datos personales."},
    )
    version_aviso = forms.CharField(max_length=30, required=False, widget=forms.HiddenInput)

    # Es un campo del formulario, no una columna del modelo Usuario.
    codigo_convenio = forms.CharField(
        label="Código de convenio",
        max_length=30,
        required=False,
    )

    # ---------- Empresa sin convenio ----------
    # Datos de la empresa para la factura. No son columnas de Usuario:
    # la vista registro los guarda en DatosEmpresa. Empiezan como no
    # obligatorios; __init__ los vuelve obligatorios solo si el tipo es
    # "empresa". Sus nombres son los de plantillas/usuarios/registro.html.
    empresa_rut = forms.CharField(
        label="RUT de la empresa",
        max_length=12,
        required=False,
        error_messages={"required": "Ingresa el RUT de la empresa."},
    )
    empresa_razon_social = forms.CharField(
        label="Razón social",
        max_length=150,
        required=False,
        error_messages={"required": "Ingresa la razón social."},
    )
    empresa_giro = forms.CharField(
        label="Giro",
        max_length=150,
        required=False,
        error_messages={"required": "Ingresa el giro de la empresa."},
    )
    empresa_direccion = forms.CharField(
        label="Dirección de la empresa",
        max_length=150,
        required=False,
        error_messages={"required": "Ingresa la dirección de la empresa."},
    )
    empresa_cargo = forms.CharField(
        label="Cargo del encargado",
        max_length=80,
        required=False,
        error_messages={"required": "Ingresa tu cargo en la empresa."},
    )

    # Los campos de la empresa, para recorrerlos juntos en __init__
    CAMPOS_EMPRESA = (
        "empresa_rut",
        "empresa_razon_social",
        "empresa_giro",
        "empresa_direccion",
        "empresa_cargo",
    )

    def clean_version_aviso(self):
        """El aviso que leyó debe ser el vigente (si cambió mientras llenaba)."""
        version = self.cleaned_data.get("version_aviso") or settings.VERSION_AVISO_DATOS
        if version != settings.VERSION_AVISO_DATOS:
            raise forms.ValidationError("El aviso de datos personales cambió. Léelo de nuevo y vuelve a marcarlo.")
        return version

    class Meta:
        model = Usuario

        # Solo estos campos del modelo se aceptan desde el formulario.
        # password1 y password2 ya vienen del formulario heredado.
        fields = [
            "tipo_cliente",
            "first_name",
            "last_name",
            "username",
            "telefono",
            "domicilio",
            "email",
        ]

        error_messages = {
            "username": {
                "required": "Ingresa tu RUT.",
                "unique": "Ya existe una cuenta con este RUT.",
            },
            "email": {
                "required": "Ingresa tu correo.",
                "invalid": "Ingresa un correo válido.",
                "unique": "Ya existe una cuenta con este correo.",
            },
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # Estos datos son obligatorios en el registro de clientes.
        for campo in (
            "first_name",
            "last_name",
            "telefono",
            "domicilio",
            "email",
        ):
            self.fields[campo].required = True

        # Datos de la empresa: obligatorios solo con "Empresa (sin convenio)".
        # Se revisa lo que llegó en el POST porque el tipo aún no está validado.
        if self.is_bound:
            es_empresa = (
                self.data.get(self.add_prefix("tipo_cliente")) == "empresa"
            )

            for nombre in self.CAMPOS_EMPRESA:
                self.fields[nombre].required = es_empresa

                # Ignora datos empresariales enviados para otros tipos.
                self.fields[nombre].disabled = not es_empresa

    def clean_username(self):
        """Valida y formatea el RUT antes de comprobar duplicados."""
        return normalizar_rut(self.cleaned_data["username"])

    def clean_empresa_rut(self):
        """Valida el RUT de la empresa y lo deja como 76.123.456-7."""
        rut = self.cleaned_data.get("empresa_rut", "")

        if not rut:
            return ""

        # Evita dígitos de otros alfabetos que int() sí aceptaría
        if not rut.isascii():
            raise forms.ValidationError("Ingresa un RUT de empresa válido.")

        # Comprueba el RUT y devuelve su formato normalizado.
        return normalizar_rut(rut)

    def clean_codigo_convenio(self):
        """Quita espacios de los extremos y convierte el código a mayúsculas."""
        return self.cleaned_data["codigo_convenio"].strip().upper()

    def clean(self):
        """Comprueba el convenio según el tipo de cliente."""
        datos = super().clean()

        tipo_cliente = datos.get("tipo_cliente")
        codigo = datos.get("codigo_convenio")

        # Prepara al usuario sin convenio.
        # Esta asignación todavía no escribe en la base de datos.
        self.instance.convenio = None

        if tipo_cliente == "empresa" and datos.get("empresa_rut") and datos.get("username"):
            datos["encargado_rut"] = datos["username"]
            datos["username"] = datos["empresa_rut"]

        if tipo_cliente in ("empresa", "particular"):
            datos["codigo_convenio"] = ""
            return datos

        # Si el tipo falta o es inválido, su campo ya tendrá un error.
        if tipo_cliente != "convenio":
            return datos

        # Conserva errores previos, como superar los 30 caracteres.
        if self.has_error("codigo_convenio"):
            return datos

        if not codigo:
            self.add_error(
                "codigo_convenio",
                "Ingresa el código de convenio de tu empresa o sindicato.",
            )
            return datos

        convenio = convenio_con_codigo(codigo)
        if convenio is None:
            self.add_error("codigo_convenio", MENSAJE_CODIGO_CONVENIO)
            return datos

        # Asocia el convenio encontrado al usuario que prepara el formulario.
        self.instance.convenio = convenio

        return datos

    def _post_clean(self):
        """Con empresa, el RUT repetido es el de la empresa: el error va bajo ese campo."""
        super()._post_clean()
        if "encargado_rut" in self.cleaned_data and self.has_error("username", "unique"):
            del self.errors["username"]
            self.add_error("empresa_rut", "Esta empresa ya tiene cuenta. Si cambió el encargado, recupera "
                                          "la contraseña con el correo de la empresa o contacta a la óptica.")


MAX_INTENTOS_INGRESO = 5
BLOQUEO_INGRESO_MINUTOS = 15


class LimiteIntentosMixin:
    """
    Bloquea la cuenta (el RUT) BLOQUEO_INGRESO_MINUTOS después de
    MAX_INTENTOS_INGRESO contraseñas incorrectas seguidas (PS-05, defecto D-01).
    Mientras está bloqueada no se revisa la contraseña, ni siquiera la correcta.
    Un ingreso correcto vuelve el contador a cero.
    """

    mensaje_bloqueo = (f"Hiciste demasiados intentos. Espera {BLOQUEO_INGRESO_MINUTOS} minutos "
                       "o recupera tu contraseña.")

    def clean(self):
        """
        Evaluación 4 (prueba pendiente del módulo de usuarios): 20 contraseñas
        incorrectas enviadas al mismo tiempo no bloqueaban la cuenta, porque
        cada intento leía el contador antes de que el otro lo guardara. Ahora
        la cuenta queda bloqueada (select_for_update) mientras se revisa cada
        intento: van uno tras otro y el contador no pierde ninguno.
        """
        error, datos = None, None
        with transaction.atomic():
            cuenta = Usuario.objects.select_for_update().filter(username=self.cleaned_data.get("username")).first()
            ahora = timezone.now()
            if cuenta and cuenta.bloqueado_hasta and cuenta.bloqueado_hasta > ahora:
                error = forms.ValidationError(self.mensaje_bloqueo, code="bloqueado")
            else:
                try:
                    datos = super().clean()
                except forms.ValidationError as incorrecta:
                    error = incorrecta
                    if cuenta:
                        cuenta.intentos_fallidos += 1
                        if cuenta.intentos_fallidos >= MAX_INTENTOS_INGRESO:
                            cuenta.intentos_fallidos = 0
                            cuenta.bloqueado_hasta = ahora + timedelta(minutes=BLOQUEO_INGRESO_MINUTOS)
                        cuenta.save(update_fields=["intentos_fallidos", "bloqueado_hasta"])
                else:
                    if cuenta and (cuenta.intentos_fallidos or cuenta.bloqueado_hasta):
                        cuenta.intentos_fallidos, cuenta.bloqueado_hasta = 0, None
                        cuenta.save(update_fields=["intentos_fallidos", "bloqueado_hasta"])
        # El error se lanza fuera de la transacción: así el contador queda guardado
        if error:
            raise error
        return datos


class IngresoClienteForm(LimiteIntentosMixin, AuthenticationForm):
    """Comprueba las credenciales de una cuenta de cliente existente."""

    username = forms.CharField(
        label="RUT",
        max_length=12,
    )

    tipo_cliente = forms.ChoiceField(
        label="Tipo de cliente",
        choices=Usuario.TIPOS_CLIENTE,
    )

    error_messages = {
        "invalid_login": "No pudimos iniciar sesión con los datos ingresados.",
        "inactive": "No pudimos iniciar sesión con los datos ingresados.",
    }

    def clean_username(self):
        """Valida y normaliza el RUT antes de buscar la cuenta."""
        rut = self.cleaned_data["username"]

        # Rechaza caracteres especiales que el validador no contempla.
        if not rut.isascii():
            raise forms.ValidationError(
                "Ingresa un RUT válido.",
                code="invalid",
            )

        return normalizar_rut(rut)

    def confirm_login_allowed(self, usuario):
        """Comprueba que la cuenta pueda ingresar por esta pantalla."""
        # Conserva la comprobación de cuenta activa de Django.
        super().confirm_login_allowed(usuario)

        if (
            usuario.rol != "cliente"
            or usuario.tipo_cliente != self.cleaned_data.get("tipo_cliente")
        ):
            raise self.get_invalid_login_error()

class IngresoPersonalForm(LimiteIntentosMixin, AuthenticationForm):
    """Autentica cuentas activas de trabajadores y gerencia."""

    username = forms.CharField(
        label="RUT",
        max_length=12,
    )

    error_messages = {
        "invalid_login": "No pudimos iniciar sesión con los datos ingresados.",
        "inactive": "No pudimos iniciar sesión con los datos ingresados.",
    }

    def clean_username(self):
        """Valida y normaliza el RUT antes de autenticar."""
        rut = self.cleaned_data["username"]

        if not rut.isascii():
            raise forms.ValidationError(
                "Ingresa un RUT válido.",
                code="invalid",
            )

        return normalizar_rut(rut)

    def confirm_login_allowed(self, usuario):
        """Permite ingresar solamente a cuentas activas del personal."""
        super().confirm_login_allowed(usuario)

        if usuario.rol not in ("trabajador", "gerente"):
            raise self.get_invalid_login_error()

class TomaConocimientoForm(forms.Form):
    """Valida la confirmación del aviso que se mostró al cliente."""

    toma_conocimiento = forms.BooleanField(
        required=True,
        error_messages={
            "required": "Debes marcar la casilla para continuar.",
        },
    )

    version_aviso = forms.CharField(
        max_length=30,
        widget=forms.HiddenInput,
    )

    def clean_version_aviso(self):
        version = self.cleaned_data["version_aviso"]

        if version != settings.VERSION_AVISO_DATOS:
            raise forms.ValidationError(
                "El aviso cambió. Lee el texto actualizado y vuelve a confirmarlo."
            )

        return version

class VerificarCorreoForm(forms.Form):
    """Comprueba que el código recibido tenga seis dígitos."""

    codigo = forms.RegexField(
        regex=r"\A[0-9]{6}\Z",
        min_length=6,
        max_length=6,
        strip=False,
        error_messages={
            "required": "Ingresa el código que enviamos a tu correo.",
            "invalid": "El código debe contener exactamente seis números.",
            "min_length": "El código debe contener seis números.",
            "max_length": "El código debe contener seis números.",
        },
    )

class RecuperarContrasenaForm(forms.Form):
    """Valida el formato del RUT utilizado para solicitar recuperación."""

    rut = forms.CharField(
        label="RUT",
        max_length=12,
        error_messages={
            "required": "Ingresa tu RUT.",
            "max_length": "Ingresa un RUT válido.",
        },
    )

    def clean_rut(self):
        rut = self.cleaned_data["rut"]

        if not rut.isascii():
            raise forms.ValidationError("Ingresa un RUT válido.")

        return normalizar_rut(rut)


class NuevaContrasenaForm(forms.Form):
    """Valida el formato del código y la confirmación de contraseña."""

    codigo = forms.RegexField(
        regex=r"\A[0-9]{6}\Z",
        min_length=6,
        max_length=6,
        strip=False,
        error_messages={
            "required": "Ingresa el código recibido.",
            "invalid": "El código debe contener exactamente seis números.",
            "min_length": "El código debe contener seis números.",
            "max_length": "El código debe contener seis números.",
        },
    )

    contrasena = forms.CharField(
        label="Nueva contraseña",
        strip=False,
        widget=forms.PasswordInput,
        error_messages={
            "required": "Ingresa tu nueva contraseña.",
        },
    )

    contrasena_confirmacion = forms.CharField(
        label="Repetir nueva contraseña",
        strip=False,
        widget=forms.PasswordInput,
        error_messages={
            "required": "Repite tu nueva contraseña.",
        },
    )

    def clean(self):
        datos = super().clean()

        contrasena = datos.get("contrasena")
        confirmacion = datos.get("contrasena_confirmacion")

        if contrasena and confirmacion and contrasena != confirmacion:
            self.add_error(
                "contrasena_confirmacion",
                "Las contraseñas no coinciden.",
            )

        return datos
