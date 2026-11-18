"""Generación, envío y comprobación de códigos de verificación."""

import math
import secrets
from datetime import timedelta
from smtplib import SMTPException

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.password_validation import validate_password
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone
from django.core.exceptions import ValidationError

from .models import CodigoVerificacion, Usuario


PROPOSITO_VERIFICAR = "verificar_correo"

VIGENCIA_MINUTOS = 5
MAX_INTENTOS = 3
ESPERA_REENVIO_SEGUNDOS = 60
MAX_ENVIOS_POR_HORA = 5


def enviar_codigo_verificacion(usuario_id):
    """
    Genera y envía un código al correo registrado del cliente.

    Devuelve:
        (True, mensaje) si el servidor de correo acepta el envío.
        (False, mensaje) si no puede enviarse.

    Debe llamarse después de que la cuenta haya quedado guardada,
    fuera de la transacción que crea al usuario.
    """

    # durable=True exige que esta sea la transacción exterior.
    # Así los datos quedan confirmados antes de contactar con Gmail.
    with transaction.atomic(durable=True):
        # Serializa las solicitudes simultáneas para la misma cuenta.
        usuario = Usuario.objects.select_for_update().get(pk=usuario_id)

        if usuario.rol != "cliente" or not usuario.is_active:
            return False, "Esta cuenta no puede verificar su correo."

        if usuario.correo_verificado_en is not None:
            return False, "El correo de esta cuenta ya está verificado."

        ahora = timezone.now()

        historial = CodigoVerificacion.objects.filter(
            usuario=usuario,
            proposito=PROPOSITO_VERIFICAR,
        )

        ultimo = historial.order_by("-creado_en", "-pk").first()

        # La espera se comprueba en el servidor, no solo con JavaScript.
        if ultimo is not None:
            transcurrido = (ahora - ultimo.creado_en).total_seconds()
            espera = math.ceil(ESPERA_REENVIO_SEGUNDOS - transcurrido)

            if espera > 0:
                return (
                    False,
                    f"Espera {espera} segundos para solicitar otro código.",
                )

        solicitudes_recientes = historial.filter(
            creado_en__gte=ahora - timedelta(hours=1),
        ).count()

        if solicitudes_recientes >= MAX_ENVIOS_POR_HORA:
            return (
                False,
                "Alcanzaste el límite de solicitudes de la última hora. "
                "Inténtalo más tarde.",
            )

        # Anula los códigos anteriores de este propósito.
        historial.filter(
            usado_en__isnull=True,
            invalidado_en__isnull=True,
        ).update(invalidado_en=ahora)

        # Ejemplo: el número 42817 se convierte en el texto "042817".
        codigo = f"{secrets.randbelow(1_000_000):06d}"

        registro = CodigoVerificacion.objects.create(
            usuario=usuario,
            proposito=PROPOSITO_VERIFICAR,
            correo_destino=usuario.email,
            codigo_hash=make_password(codigo),
            expira_en=timezone.now() + timedelta(
                minutes=VIGENCIA_MINUTOS,
            ),
        )

    # La transacción terminó: no mantenemos bloqueada la cuenta
    # mientras esperamos la respuesta del servidor de correo.
    try:
        enviados = send_mail(
            subject="Verifica tu correo · Óptica Amaru",
            message=(
                "Hola:\n\n"
                f"Tu código de verificación es: {codigo}\n\n"
                f"Vence en {VIGENCIA_MINUTOS} minutos y solo puede "
                "utilizarse una vez.\n\n"
                "Si no solicitaste este código, ignora este mensaje."
            ),
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[registro.correo_destino],
            fail_silently=False,
        )

    except (SMTPException, OSError):
        enviados = 0

    if enviados != 1:
        # Si el envío falla, este código deja de ser válido.
        # Conservamos el registro para mantener los límites de solicitudes.
        CodigoVerificacion.objects.filter(
            pk=registro.pk,
            usado_en__isnull=True,
            invalidado_en__isnull=True,
        ).update(invalidado_en=timezone.now())

        return (
            False,
            "No pudimos enviar el correo. "
            "Espera un minuto y vuelve a intentarlo.",
        )

    return True, "Enviamos un código a tu correo."


def comprobar_codigo_verificacion(usuario_id, codigo):
    """
    Comprueba el código y registra la verificación del correo.

    Devuelve:
        (True, mensaje) si la verificación se completa.
        (False, mensaje) si el código o la cuenta no permiten continuar.
    """

    with transaction.atomic():
        # Usa el mismo orden de bloqueo que la función de envío.
        usuario = Usuario.objects.select_for_update().get(pk=usuario_id)

        if usuario.rol != "cliente" or not usuario.is_active:
            return False, "Esta cuenta no puede verificar su correo."

        if usuario.correo_verificado_en is not None:
            return False, "El correo de esta cuenta ya está verificado."

        registro = (
            CodigoVerificacion.objects.select_for_update()
            .filter(
                usuario=usuario,
                proposito=PROPOSITO_VERIFICAR,
            )
            .order_by("-creado_en", "-pk")
            .first()
        )

        if registro is None:
            return False, "Solicita un código de verificación."

        if (
            registro.usado_en is not None
            or registro.invalidado_en is not None
        ):
            return False, "Este código ya no está disponible. Solicita otro."

        ahora = timezone.now()

        if ahora >= registro.expira_en:
            return False, "El código venció. Solicita uno nuevo."

        # Un código enviado a una dirección anterior no verifica otra nueva.
        if registro.correo_destino != usuario.email:
            registro.invalidado_en = ahora
            registro.save(update_fields=["invalidado_en"])

            return False, "El correo cambió. Solicita un código nuevo."

        if registro.intentos_fallidos >= MAX_INTENTOS:
            return False, "Se agotaron los intentos. Solicita otro código."

        formato_valido = (
            isinstance(codigo, str)
            and len(codigo) == 6
            and codigo.isascii()
            and codigo.isdigit()
        )

        coincide = (
            formato_valido
            and check_password(codigo, registro.codigo_hash)
        )

        if not coincide:
            registro.intentos_fallidos += 1

            campos = ["intentos_fallidos"]

            if registro.intentos_fallidos >= MAX_INTENTOS:
                registro.invalidado_en = timezone.now()
                campos.append("invalidado_en")

            registro.save(update_fields=campos)

            restantes = MAX_INTENTOS - registro.intentos_fallidos

            if restantes == 0:
                return (
                    False,
                    "Se agotaron los tres intentos. Solicita otro código.",
                )

            return (
                False,
                f"El código es incorrecto. Intentos restantes: {restantes}.",
            )

        # Comprobamos otra vez el tiempo tras calcular el hash.
        confirmado_en = timezone.now()

        if confirmado_en >= registro.expira_en:
            return False, "El código venció. Solicita uno nuevo."

        registro.usado_en = confirmado_en
        registro.save(update_fields=["usado_en"])

        usuario.correo_verificado_en = confirmado_en
        usuario.save(update_fields=["correo_verificado_en"])

    return True, "Tu correo quedó verificado correctamente."

# =============================================================================
# RECUPERACIÓN DE CONTRASEÑA
# =============================================================================

PROPOSITO_RECUPERAR = "recuperar_contrasena"

MENSAJE_SOLICITUD_RECUPERACION = (
    "Si los datos corresponden a una cuenta habilitada para recuperar "
    "su contraseña y la solicitud está dentro de los límites permitidos, "
    "recibirás un código en el correo registrado."
)

MENSAJE_CODIGO_NO_VALIDO = (
    "El código no es válido o ya no está disponible. "
    "Revisa el último código recibido o solicita uno nuevo."
)


def _puede_recuperar_contrasena(usuario):
    """La recuperación pública corresponde a clientes activos y verificados."""
    return (
        usuario is not None
        and usuario.rol == "cliente"
        and usuario.is_active
        and usuario.correo_verificado_en is not None
        and usuario.has_usable_password()
    )


def enviar_codigo_recuperacion(usuario_id):
    """
    Genera y envía un código exclusivo para recuperar la contraseña.

    Devuelve (enviado, mensaje).
    El mensaje público es igual aunque no se pueda enviar.
    """

    with transaction.atomic(durable=True):
        # Serializa las solicitudes concurrentes de esta cuenta.
        usuario = (
            Usuario.objects.select_for_update()
            .filter(pk=usuario_id)
            .first()
        )

        if not _puede_recuperar_contrasena(usuario):
            return False, MENSAJE_SOLICITUD_RECUPERACION

        ahora = timezone.now()

        historial = CodigoVerificacion.objects.filter(
            usuario=usuario,
            proposito=PROPOSITO_RECUPERAR,
        )

        ultimo = historial.order_by("-creado_en", "-pk").first()

        # La espera se comprueba en el servidor, no solo en JavaScript.
        if ultimo is not None:
            transcurrido = (ahora - ultimo.creado_en).total_seconds()

            if transcurrido < ESPERA_REENVIO_SEGUNDOS:
                return False, MENSAJE_SOLICITUD_RECUPERACION

        solicitudes_recientes = historial.filter(
            creado_en__gte=ahora - timedelta(hours=1),
        ).count()

        if solicitudes_recientes >= MAX_ENVIOS_POR_HORA:
            return False, MENSAJE_SOLICITUD_RECUPERACION

        # Después de reenviar, los códigos anteriores dejan de servir.
        historial.filter(
            usado_en__isnull=True,
            invalidado_en__isnull=True,
        ).update(invalidado_en=ahora)

        codigo = f"{secrets.randbelow(1_000_000):06d}"

        registro = CodigoVerificacion.objects.create(
            usuario=usuario,
            proposito=PROPOSITO_RECUPERAR,
            correo_destino=usuario.email,
            codigo_hash=make_password(codigo),
            expira_en=timezone.now() + timedelta(
                minutes=VIGENCIA_MINUTOS,
            ),
        )

    # El envío ocurre después de confirmar los cambios en la base de datos.
    # No mantenemos bloqueada la cuenta mientras responde el servidor SMTP.
    try:
        enviados = send_mail(
            subject="Recuperar contraseña · Óptica Amaru",
            message=(
                f"Tu código para recuperar la contraseña es: {codigo}\n\n"
                f"Vence en {VIGENCIA_MINUTOS} minutos y solo se puede "
                "utilizar una vez.\n\n"
                "Si no solicitaste este cambio, ignora este correo. "
                "Tu contraseña no ha sido modificada."
            ),
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[registro.correo_destino],
            fail_silently=False,
        )

    except (SMTPException, OSError):
        enviados = 0

    if enviados != 1:
        # Conservamos el registro para que el intento de envío cuente
        # dentro de los límites, pero impedimos utilizar ese código.
        CodigoVerificacion.objects.filter(
            pk=registro.pk,
            usado_en__isnull=True,
            invalidado_en__isnull=True,
        ).update(invalidado_en=timezone.now())

        return False, MENSAJE_SOLICITUD_RECUPERACION

    return True, MENSAJE_SOLICITUD_RECUPERACION


def restablecer_contrasena(usuario_id, codigo, nueva_contrasena):
    """
    Comprueba el código y guarda la nueva contraseña.

    El cambio de contraseña y el consumo del código se guardan
    juntos: si falla la operación, ninguno queda aplicado.
    """

    with transaction.atomic():
        usuario = (
            Usuario.objects.select_for_update()
            .filter(pk=usuario_id)
            .first()
        )

        if not _puede_recuperar_contrasena(usuario):
            return False, MENSAJE_CODIGO_NO_VALIDO

        registro = (
            CodigoVerificacion.objects.select_for_update()
            .filter(
                usuario=usuario,
                proposito=PROPOSITO_RECUPERAR,
            )
            .order_by("-creado_en", "-pk")
            .first()
        )

        ahora = timezone.now()

        if (
            registro is None
            or registro.usado_en is not None
            or registro.invalidado_en is not None
            or registro.expira_en <= ahora
            or registro.intentos_fallidos >= MAX_INTENTOS
        ):
            return False, MENSAJE_CODIGO_NO_VALIDO

        # Un código enviado al correo anterior no sirve si este cambió.
        if registro.correo_destino != usuario.email:
            registro.invalidado_en = ahora
            registro.save(update_fields=["invalidado_en"])

            return False, MENSAJE_CODIGO_NO_VALIDO

        formato_valido = (
            isinstance(codigo, str)
            and len(codigo) == 6
            and codigo.isascii()
            and codigo.isdigit()
        )

        if not formato_valido or not check_password(
            codigo,
            registro.codigo_hash,
        ):
            registro.intentos_fallidos += 1

            if registro.intentos_fallidos >= MAX_INTENTOS:
                registro.invalidado_en = timezone.now()

            registro.save(
                update_fields=[
                    "intentos_fallidos",
                    "invalidado_en",
                ],
            )

            return False, MENSAJE_CODIGO_NO_VALIDO

        # Primero comprobamos el código. Después evaluamos la contraseña
        # usando las reglas configuradas en AUTH_PASSWORD_VALIDATORS.
        if not isinstance(nueva_contrasena, str) or not nueva_contrasena:
            return False, "Ingresa tu nueva contraseña."

        try:
            validate_password(
                nueva_contrasena,
                user=usuario,
            )

        except ValidationError as error:
            # El código sigue disponible para corregir la contraseña,
            # mientras no venza.
            return False, " ".join(error.messages)

        # Prepara el hash; todavía no escribe la contraseña en la BD.
        usuario.set_password(nueva_contrasena)

        # Comprobamos otra vez el vencimiento después de calcular el hash.
        confirmado_en = timezone.now()

        if registro.expira_en <= confirmado_en:
            return False, MENSAJE_CODIGO_NO_VALIDO

        usuario.save(update_fields=["password"])

        registro.usado_en = confirmado_en
        registro.save(update_fields=["usado_en"])

        # Ningún otro código de recuperación pendiente debe seguir válido.
        CodigoVerificacion.objects.filter(
            usuario=usuario,
            proposito=PROPOSITO_RECUPERAR,
            usado_en__isnull=True,
            invalidado_en__isnull=True,
        ).update(invalidado_en=confirmado_en)

    return True, "Tu contraseña se cambió correctamente. Ya puedes ingresar."