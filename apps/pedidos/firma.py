"""Envío y validación del código para aceptar un presupuesto."""

import hashlib
import json
import math
import secrets
from datetime import timedelta
from smtplib import SMTPException

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone

from apps.usuarios.models import CodigoVerificacion, Usuario


PROPOSITO = "firmar_presupuesto"
VIGENCIA_MINUTOS = 5
MAX_INTENTOS = 3
ESPERA_SEGUNDOS = 60
MAX_ENVIOS_HORA = 5


def huella_presupuesto(request, pedido):
    """Identifica la solicitud y los importes que el cliente acepta."""
    contenido = {
        "usuario": request.user.pk,
        "correo": request.user.email,
        "solicitud": request.session.get("solicitud", {}),
        "empresa": pedido["empresa"],
        "con_convenio": pedido["con_convenio"],
        "lineas": pedido["lineas"],
        "total": pedido["total_clp"],
        "cubre": pedido["cubre"],
        "paga": pedido["paga"],
        "cuotas_maximo": pedido["cuotas_maximo"],
        "plazo": pedido["plazo"],
    }
    texto = json.dumps(
        contenido,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def enviar_codigo_firma(usuario_id, huella):
    """Devuelve (enviado, mensaje, identificador_del_codigo)."""
    with transaction.atomic(durable=True):
        usuario = Usuario.objects.select_for_update().get(pk=usuario_id)

        if (
            usuario.rol != "cliente"
            or not usuario.is_active
            or usuario.correo_verificado_en is None
        ):
            return False, "Necesitas una cuenta activa con correo verificado.", None

        ahora = timezone.now()
        historial = CodigoVerificacion.objects.filter(
            usuario=usuario,
            proposito=PROPOSITO,
        )
        ultimo = historial.order_by("-creado_en", "-pk").first()

        if ultimo:
            espera = math.ceil(
                ESPERA_SEGUNDOS
                - (ahora - ultimo.creado_en).total_seconds()
            )
            if espera > 0:
                return False, f"Espera {espera} segundos para solicitar otro código.", None

        if historial.filter(
            creado_en__gte=ahora - timedelta(hours=1)
        ).count() >= MAX_ENVIOS_HORA:
            return False, "Alcanzaste el límite de cinco envíos por hora.", None

        historial.filter(
            usado_en__isnull=True,
            invalidado_en__isnull=True,
        ).update(invalidado_en=ahora)

        codigo = f"{secrets.randbelow(1_000_000):06d}"

        registro = CodigoVerificacion.objects.create(
            usuario=usuario,
            proposito=PROPOSITO,
            correo_destino=usuario.email,
            # El hash incorpora el presupuesto, además del código.
            codigo_hash=make_password(f"{huella}:{codigo}"),
            expira_en=ahora + timedelta(minutes=VIGENCIA_MINUTOS),
        )

    try:
        enviados = send_mail(
            subject="Acepta tu presupuesto · Óptica Amaru",
            message=(
                "Hola:\n\n"
                f"Tu código para aceptar el presupuesto es: {codigo}\n\n"
                "Vence en 5 minutos y solo puede utilizarse una vez.\n"
                "Antes de confirmar, revisa los datos y montos en la aplicación.\n\n"
                "Si no solicitaste este código, ignora este mensaje."
            ),
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[registro.correo_destino],
            fail_silently=False,
        )
    except (SMTPException, OSError):
        enviados = 0

    if enviados != 1:
        CodigoVerificacion.objects.filter(pk=registro.pk).update(
            invalidado_en=timezone.now()
        )
        return False, "No pudimos enviar el correo. Espera un minuto e inténtalo otra vez.", None

    return True, "Enviamos el código a tu correo. Vence en cinco minutos.", registro.pk


def comprobar_codigo_firma(usuario_id, registro_id, huella, codigo):
    """Valida y consume el código. Devuelve (correcto, mensaje)."""
    with transaction.atomic():
        usuario = Usuario.objects.select_for_update().get(pk=usuario_id)

        if (
            usuario.rol != "cliente"
            or not usuario.is_active
            or usuario.correo_verificado_en is None
        ):
            return False, "Esta cuenta no puede confirmar el presupuesto."

        registro = (
            CodigoVerificacion.objects.select_for_update()
            .filter(
                pk=registro_id,
                usuario=usuario,
                proposito=PROPOSITO,
            )
            .first()
        )

        if registro is None:
            return False, "Primero solicita un código para este presupuesto."

        ahora = timezone.now()

        if (
            registro.usado_en is not None
            or registro.invalidado_en is not None
            or registro.intentos_fallidos >= MAX_INTENTOS
        ):
            return False, "Este código ya no está disponible. Solicita otro."

        if ahora >= registro.expira_en:
            return False, "El código venció. Solicita uno nuevo."

        if registro.correo_destino != usuario.email:
            registro.invalidado_en = ahora
            registro.save(update_fields=["invalidado_en"])
            return False, "El correo de la cuenta cambió. Solicita otro código."

        formato_valido = (
            isinstance(codigo, str)
            and len(codigo) == 6
            and codigo.isascii()
            and codigo.isdigit()
        )

        coincide = formato_valido and check_password(
            f"{huella}:{codigo}",
            registro.codigo_hash,
        )

        if not coincide:
            registro.intentos_fallidos += 1

            if registro.intentos_fallidos >= MAX_INTENTOS:
                registro.invalidado_en = timezone.now()

            registro.save(
                update_fields=["intentos_fallidos", "invalidado_en"]
            )
            restantes = MAX_INTENTOS - registro.intentos_fallidos

            if restantes == 0:
                return False, "Se agotaron los tres intentos. Solicita otro código."

            return False, f"Código incorrecto. Intentos restantes: {restantes}."

        ahora = timezone.now()
        if ahora >= registro.expira_en:
            return False, "El código venció. Solicita uno nuevo."

        registro.usado_en = ahora
        registro.save(update_fields=["usado_en"])

    return True, "Código confirmado."

def estado_codigo_firma(usuario, pendiente, huella):
    """Datos para mostrar el botón y la vigencia real del código."""
    ahora = timezone.now()

    historial = CodigoVerificacion.objects.filter(
        usuario=usuario,
        proposito=PROPOSITO,
    )

    # La espera pertenece a la cuenta: recargar no la reinicia.
    ultimo = historial.order_by("-creado_en", "-pk").first()
    espera = 0

    if ultimo:
        espera = max(
            0,
            math.ceil(
                ESPERA_SEGUNDOS
                - (ahora - ultimo.creado_en).total_seconds()
            ),
        )

    registro = None

    if pendiente.get("huella") == huella:
        registro = historial.filter(
            pk=pendiente.get("registro_id"),
        ).first()

    disponible = bool(
        registro
        and registro.usado_en is None
        and registro.invalidado_en is None
        and registro.intentos_fallidos < MAX_INTENTOS
        and registro.expira_en > ahora
        and registro.correo_destino == usuario.email
    )

    vigencia = (
        max(0, int((registro.expira_en - ahora).total_seconds()))
        if disponible
        else 0
    )

    return {
        "codigo_solicitado": registro is not None,
        "codigo_disponible": disponible and vigencia > 0,
        "vigencia_codigo": vigencia,
        "espera_reenvio": espera,
    }