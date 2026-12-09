"""Correos de los pedidos: el resumen del pedido y el código del invitado.

    enviar_pedido_recibido(request, pedido, url_estado)
        A TODOS los pedidos (cliente con cuenta, empresa e invitado): el N°
        del pedido, el detalle (la orden), los montos, cómo pagar la seña y
        el enlace para ver el estado. Se llama al aceptar el presupuesto.

    enviar_aviso_pedido(request, pedido, aviso)
        Avisos de cambio de estado (HU19): "listo" (lentes listos para
        retiro) y "no_autorizado" (la empresa no autorizó el descuento).

    enviar_receta_vencida(request, receta)
        La óptica marcó vencida una receta: el cliente debe agendar un
        examen visual (HU19).

    enviar_codigo(request, clave, correo, motivo) / comprobar_codigo(request, clave, codigo)
        Códigos de 6 dígitos para: verificar el correo del invitado (HU32),
        firmar el presupuesto con código (HU31) y la conformidad del retiro
        (HU25). Mismas reglas que la verificación de la cuenta
        (apps/usuarios/servicios.py): vence en 5 minutos, 3 intentos y
        60 segundos para pedir otro.

Los correos salen por Gmail con EMAIL_HOST_USER y EMAIL_HOST_PASSWORD del
archivo .env. Si no están, se muestran en la consola de runserver
(configuracion/settings.py).
Los códigos se guardan (cifrados) en la sesión de quien los pide.
"""

import math
import secrets
from datetime import datetime, timedelta
from smtplib import SMTPException

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone

from apps.contacto.models import DatosContacto
from apps.pagos.models import DatosTransferencia
from apps.usuarios.servicios import ESPERA_REENVIO_SEGUNDOS, MAX_INTENTOS, VIGENCIA_MINUTOS

from . import presentar


def enviar(asunto, plantilla, contexto, correo):
    """Envía un correo de texto con la plantilla. Devuelve True si el servidor lo aceptó."""
    try:
        enviados = send_mail(
            subject=asunto,
            message=render_to_string(plantilla, contexto),
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[correo],
            fail_silently=False,
        )
    except (SMTPException, OSError):
        enviados = 0
    return enviados == 1


# =============================================================================
# RESUMEN DEL PEDIDO (a todos los pedidos)
# =============================================================================
def enviar_pedido_recibido(request, pedido, url_estado):
    """
    Envía al correo del cliente el N° del pedido y su detalle.

    url_estado: dirección (sin dominio) donde ve el estado; se completa con
    el dominio de la página. Si el correo no sale, el pedido sigue igual y
    queda anotado en su historial para que la óptica lo sepa.
    """
    datos = presentar.pedido_dict(pedido)
    correo = datos["cliente"]["correo"]
    if not correo:
        return False
    contexto = {
        "pedido": datos,
        "url_estado": request.build_absolute_uri(url_estado),
        "cuentas": DatosTransferencia.activas() if datos["pago"] else [],
    }
    enviado = enviar(f"Recibimos tu pedido {pedido.numero} · Óptica Amaru",
                     "correos/pedido_recibido.txt", contexto, correo)
    if not enviado:
        pedido.registrar(f"No se pudo enviar el correo con el pedido a {correo}", "Sistema")
    return enviado


# =============================================================================
# AVISOS DE CAMBIO DE ESTADO (HU19)
# =============================================================================
# aviso: (asunto, plantilla)
AVISOS_PEDIDO = {
    "autorizado": ("Tu empresa autorizó el pedido {numero}", "correos/pedido_autorizado.txt"),
    "en_laboratorio": ("Tus lentes se están fabricando · Pedido {numero}", "correos/pedido_en_laboratorio.txt"),
    "listo": ("Tus lentes están listos · Pedido {numero}", "correos/pedido_listo.txt"),
    "no_autorizado": ("Tu empresa no autorizó el pedido {numero}", "correos/pedido_no_autorizado.txt"),
    "cancelado": ("Cancelamos tu pedido {numero}", "correos/pedido_cancelado.txt"),
}


def enviar_aviso_pedido(request, pedido, aviso, motivo=""):
    """
    Avisa al cliente un cambio de estado de su pedido. aviso: una llave de
    AVISOS_PEDIDO. motivo: solo para "cancelado". Devuelve True si el correo
    salió.

    Si no sale, lo anota en el historial del pedido.
    """
    datos = presentar.pedido_dict(pedido)
    correo = datos["cliente"]["correo"]
    if not correo:
        return False
    asunto, plantilla = AVISOS_PEDIDO[aviso]
    # Sin cuenta, el estado se ve con el N° del pedido y el RUT
    url = reverse("pedidos:invitado_estado") if pedido.invitado_id \
        else reverse("pedidos:detalle", args=[pedido.numero])
    contexto = {
        "pedido": datos,
        "url_estado": request.build_absolute_uri(url),
        "contacto": DatosContacto.obtener(),
        "motivo": motivo,
    }
    enviado = enviar(asunto.format(numero=pedido.numero) + " · Óptica Amaru", plantilla, contexto, correo)
    if not enviado:
        pedido.registrar(f"No se pudo enviar el correo de aviso a {correo}", "Sistema")
    return enviado


# =============================================================================
# OPERATIVO EN TERRENO PROGRAMADO: aviso al equipo de la óptica (HU07)
# =============================================================================
def enviar_aviso_operativo(request, operativo):
    """
    Avisa por correo a quienes trabajan en la óptica (trabajadores y gerencia
    activos con correo, menos quien lo programó) que hay un operativo en
    terreno. Devuelve a cuántas personas les llegó.
    """
    from django.contrib.auth import get_user_model

    equipo = (get_user_model().objects.filter(rol__in=["trabajador", "gerente"], is_active=True)
              .exclude(email="").exclude(pk=request.user.pk))
    contexto = {"operativo": operativo, "url": request.build_absolute_uri(reverse("pedidos:agenda"))}
    asunto = f"Operativo en terreno el {operativo.dia_texto}: {operativo.nombre} · Óptica Amaru"
    return sum(1 for persona in equipo
               if enviar(asunto, "correos/operativo_programado.txt", dict(contexto, persona=persona), persona.email))


# =============================================================================
# AVISOS DE LA GARANTÍA (HU38)
# =============================================================================
AVISOS_GARANTIA = {
    "recibida": ("Recibimos tu reclamo {numero}: trae tus lentes a la óptica", "correos/garantia_recibida.txt"),
    "resuelta": ("Tus lentes del reclamo {numero} están listos", "correos/garantia_resuelta.txt"),
    "rechazada": ("Revisamos tu reclamo {numero}", "correos/garantia_rechazada.txt"),
}


def enviar_aviso_garantia(request, garantia, aviso):
    """
    Avisa al cliente un paso de su reclamo. garantia: el diccionario de
    views_garantia._presentar_garantia. aviso: una llave de AVISOS_GARANTIA.
    Devuelve True si el correo salió.
    """
    correo = garantia["cliente"]["correo"]
    if not correo:
        return False
    asunto, plantilla = AVISOS_GARANTIA[aviso]
    contexto = {
        "garantia": garantia,
        "url": request.build_absolute_uri(reverse("pedidos:mis_garantias")),
        "contacto": DatosContacto.obtener(),
    }
    return enviar(asunto.format(numero=garantia["numero"]) + " · Óptica Amaru", plantilla, contexto, correo)


def enviar_receta_vencida(request, receta):
    """Avisa al titular (o al invitado) que su receta o la de su carga venció y debe agendar un examen."""
    if receta.invitado:
        correo, nombre = receta.invitado.correo, receta.invitado.nombres
    else:
        correo, nombre = receta.titular.email, receta.titular.first_name or receta.titular.get_full_name()
    if not correo:
        return False
    contexto = {
        "nombre": nombre,
        "carga": receta.beneficiario.nombre if receta.beneficiario else "",
        "emitida": f"{receta.fecha_emision:%d/%m/%Y}",
        "url_contacto": request.build_absolute_uri(reverse("contacto:contacto")),
        "contacto": DatosContacto.obtener(),
        # El invitado no tiene cuenta para agendar en la app: solo WhatsApp
        "url_cita": "" if receta.invitado else request.build_absolute_uri(reverse("pedidos:nueva_cita")),
    }
    return enviar("Tu receta venció: agenda tu examen visual · Óptica Amaru",
                  "correos/receta_vencida.txt", contexto, correo)


# =============================================================================
# CÓDIGOS DE 6 DÍGITOS POR CORREO
# Se usan para: verificar el correo del invitado, firmar el presupuesto con
# código (HU31) y la conformidad del retiro con código (HU25). Cada uso
# guarda su código en la sesión con su propia "clave".
# =============================================================================
CODIGO_INVITADO = "codigo_invitado"


def _ahora():
    return timezone.now()


def segundos_para_reenviar(request, clave=CODIGO_INVITADO):
    """Cuánto falta para poder pedir otro código (0 si ya puede)."""
    codigo = request.session.get(clave)
    if not codigo:
        return 0
    transcurrido = (_ahora() - datetime.fromisoformat(codigo["enviado_en"])).total_seconds()
    return max(0, math.ceil(ESPERA_REENVIO_SEGUNDOS - transcurrido))


def segundos_restantes(request, clave=CODIGO_INVITADO):
    """Cuánto le queda al código vigente (para la cuenta regresiva de la página)."""
    codigo = request.session.get(clave)
    if not codigo:
        return 0
    return max(0, int((datetime.fromisoformat(codigo["expira_en"]) - _ahora()).total_seconds()))


def codigo_enviado(request, clave):
    """True si hay un código vigente para esa clave (ya se envió)."""
    return segundos_restantes(request, clave) > 0


def enviar_codigo(request, clave, correo, motivo):
    """
    Genera un código de 6 dígitos, lo guarda cifrado en la sesión y lo envía.
    motivo: para qué es (aparece en el correo), por ejemplo "firmar tu presupuesto".
    Devuelve (True, mensaje) o (False, mensaje).
    """
    espera = segundos_para_reenviar(request, clave)
    if espera:
        return False, f"Espera {espera} segundos para pedir otro código."

    codigo = f"{secrets.randbelow(1_000_000):06d}"
    ahora = _ahora()
    # Solo se guarda cifrado (como una contraseña), nunca el código
    request.session[clave] = {
        "correo": correo,
        "hash": make_password(codigo),
        "enviado_en": ahora.isoformat(),
        "expira_en": (ahora + timedelta(minutes=VIGENCIA_MINUTOS)).isoformat(),
        "intentos": 0,
    }
    enviado = enviar(f"Tu código para {motivo} · Óptica Amaru", "correos/codigo.txt",
                     {"codigo": codigo, "minutos": VIGENCIA_MINUTOS, "motivo": motivo}, correo)
    if not enviado:
        request.session.pop(clave, None)
        return False, "No pudimos enviar el correo. Revisa que esté bien escrito o inténtalo en un minuto."
    return True, f"Enviamos un código a {correo_corto(correo)}."


def comprobar_codigo(request, clave, codigo):
    """Devuelve (True, "") si el código es correcto, o (False, mensaje de error)."""
    guardado = request.session.get(clave)
    if not guardado:
        return False, "Primero pide el código."
    if _ahora() > datetime.fromisoformat(guardado["expira_en"]):
        return False, "El código venció. Pide uno nuevo."
    if guardado["intentos"] >= MAX_INTENTOS:
        return False, "Hiciste demasiados intentos. Pide un código nuevo."
    if not check_password(str(codigo).strip(), guardado["hash"]):
        guardado["intentos"] += 1
        request.session[clave] = guardado
        quedan = MAX_INTENTOS - guardado["intentos"]
        return False, f"El código no es correcto. Te quedan {quedan} intento{'s' if quedan != 1 else ''}." if quedan \
            else "El código no es correcto. Pide un código nuevo."
    request.session.pop(clave, None)
    return True, ""


def correo_corto(correo):
    """ro**@correo.cl: para mostrar a dónde se envió sin mostrarlo completo."""
    usuario, _, dominio = correo.partition("@")
    return f"{usuario[:2]}{'*' * max(len(usuario) - 2, 2)}@{dominio}"


# Verificar el correo del invitado (modo invitado, HU32)
def enviar_codigo_invitado(request, correo):
    return enviar_codigo(request, CODIGO_INVITADO, correo, "pedir sin cuenta")


def comprobar_codigo_invitado(request, codigo):
    return comprobar_codigo(request, CODIGO_INVITADO, codigo)
