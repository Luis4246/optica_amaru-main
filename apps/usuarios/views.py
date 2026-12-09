"""
Vistas del módulo usuarios: ingreso, registro, correo, contraseña,
Ley N° 21.719 e inicio según el rol.

Implementados: registro, ingreso de clientes y personal, cierre de sesión,
toma de conocimiento del aviso de datos personales y acceso por rol.

Pendientes: verificación del correo y recuperación de contraseña.
"""


from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods, require_POST
from django.conf import settings

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.utils import timezone
from apps.catalogo.models import Armazon
from apps.recetas.models import ClienteInvitado
import math
from .models import CodigoVerificacion, Usuario, DatosEmpresa
from .servicios import (
    MENSAJE_SOLICITUD_RECUPERACION, 
    ESPERA_REENVIO_SEGUNDOS, MAX_INTENTOS, 
    PROPOSITO_VERIFICAR, 
    comprobar_codigo_verificacion, 
    enviar_codigo_verificacion, 
    enviar_codigo_recuperacion, 
    restablecer_contrasena
    )

from .forms import (
    IngresoClienteForm, 
    IngresoPersonalForm, 
    RegistroForm, 
    TomaConocimientoForm, 
    VerificarCorreoForm, 
    RecuperarContrasenaForm, 
    NuevaContrasenaForm
    )

def enmascarar_correo(correo):
    """Oculta parte del correo: 'carlos.rojas@correo.cl' -> 'ca**********@correo.cl'."""
    if not correo or "@" not in correo:
        return "el correo de tu cuenta"
    nombre, dominio = correo.split("@", 1)
    return nombre[:2] + "*" * max(len(nombre) - 2, 1) + "@" + dominio


# =============================================================================
# INGRESO Y REGISTRO (HU01, HU02, HU04)
# =============================================================================

def destino_cliente(usuario):
    """Determina el siguiente paso del cliente autenticado."""

    if usuario.correo_verificado_en is None:
        return "usuarios:verificar_correo"

    if usuario.necesita_aviso_datos():
        return "usuarios:datos_personales"

    return "usuarios:inicio_cliente"

@never_cache
@sensitive_post_parameters("password")
@require_http_methods(["GET", "POST"])
def ingresar(request):
    """Comprueba las credenciales y el estado de verificación."""

    if request.user.is_authenticated and request.user.rol == "cliente":
        return redirect(destino_cliente(request.user))

    formulario = IngresoClienteForm(
        request=request,
        data=request.POST if request.method == "POST" else None,
    )

    if request.method == "POST" and formulario.is_valid():
        usuario = formulario.get_user()

        if usuario.correo_verificado_en is None:
            # Limpia cualquier sesión anterior y conserva únicamente
            # la referencia a la cuenta pendiente de verificar.
            logout(request)
            request.session["usuario_por_verificar_id"] = usuario.pk

            messages.info(
                request,
                "Debes verificar tu correo antes de ingresar. "
                "Usa el último código recibido o solicita uno nuevo.",
            )

            return redirect("usuarios:verificar_correo")

        # Solo inicia sesión si el correo ya está verificado.
        login(request, usuario)
        request.session.pop("usuario_por_verificar_id", None)

        return redirect(destino_cliente(usuario))

    return render(
        request,
        "usuarios/ingresar.html",
        {"formulario": formulario},
    )



@never_cache
@sensitive_post_parameters("password")
@require_http_methods(["GET", "POST"])
def ingresar_personal(request):
    """Autentica al personal y muestra el panel correspondiente a su rol."""

    destinos = {
        "trabajador": "usuarios:inicio_trabajador",
        "gerente": "usuarios:inicio_gerencia",
    }

    # Si el personal ya tiene una sesión, vuelve a su panel.
    if request.user.is_authenticated:
        destino = destinos.get(request.user.rol)

        if destino:
            return redirect(destino)

    formulario = IngresoPersonalForm(
        request=request,
        data=request.POST if request.method == "POST" else None,
    )

    if request.method == "POST" and formulario.is_valid():
        usuario = formulario.get_user()

        login(request, usuario)

        return redirect(destinos[usuario.rol])

    return render(
        request,
        "usuarios/ingresar_personal.html",
        {"formulario": formulario},
    )


@never_cache
@sensitive_post_parameters("password1", "password2")
@require_http_methods(["GET", "POST"])
def registro(request):
    """Crea una cuenta de cliente (y los datos de su empresa si es
    "Empresa sin convenio") y solicita verificar su correo."""

    # Una cuenta con sesión abierta vuelve a su flujo correspondiente.
    if request.user.is_authenticated:
        if request.user.rol == "cliente":
            return redirect(destino_cliente(request.user))

        return redirect("usuarios:ingresar_personal")

    formulario = RegistroForm(
        request.POST if request.method == "POST" else None
    )

    if request.method == "POST" and formulario.is_valid():
        usuario = formulario.save(commit=False)
        usuario.rol = "cliente"

        # Activa y verificada son condiciones distintas.
        usuario.is_active = True
        usuario.correo_verificado_en = None

        # Ley N° 21.719: aceptó el aviso antes de llenar el registro, así
        # que no se le vuelve a mostrar al primer ingreso.
        usuario.datos_personales_leidos_en = timezone.now()
        usuario.datos_personales_version = settings.VERSION_AVISO_DATOS

        try:
            # Se guardan ambos registros o ninguno.
            with transaction.atomic():
                usuario.save()

                # Empresa sin convenio: sus datos para la factura
                if usuario.tipo_cliente == "empresa":
                    datos = formulario.cleaned_data

                    DatosEmpresa.objects.create(
                        usuario=usuario,
                        rut=datos["empresa_rut"],
                        razon_social=datos["empresa_razon_social"],
                        giro=datos["empresa_giro"],
                        direccion=datos["empresa_direccion"],
                        cargo=datos["empresa_cargo"],
                        encargado_rut=datos["encargado_rut"],
                    )

        except IntegrityError:
            formulario.add_error(
                None,
                "No se pudo crear la cuenta. "
                "Revisa los datos e inténtalo nuevamente.",
            )

        else:
            # Renueva el identificador de sesión.
            # No inicia sesión como usuario autenticado.
            request.session.cycle_key()
            request.session["usuario_por_verificar_id"] = usuario.pk

            # Se ejecuta después de confirmar el guardado de la cuenta.
            enviado, mensaje = enviar_codigo_verificacion(usuario.pk)

            if enviado:
                messages.success(request, mensaje)
            else:
                messages.warning(request, mensaje)

            return redirect("usuarios:verificar_correo")

    return render(
        request,
        "usuarios/registro.html",
        {"formulario": formulario, "version_aviso": settings.VERSION_AVISO_DATOS},
    )


@require_POST
def salir(request):
    """Cierra la sesión mediante el formulario POST del menú."""
    logout(request)
    return redirect("usuarios:ingresar")


# =============================================================================
# VERIFICAR CORREO (RF01) Y RECUPERAR CONTRASEÑA
# =============================================================================
@never_cache
@sensitive_post_parameters("codigo")
@require_http_methods(["GET", "POST"])
def verificar_correo(request):
    """Verifica el correo o permite solicitar un código nuevo."""

    if request.user.is_authenticated:
        # También contempla sesiones de clientes abiertas
        # antes de incorporar la verificación.
        if request.user.rol != "cliente":
            raise PermissionDenied

        usuario_id = request.user.pk

    else:
        usuario_id = request.session.get("usuario_por_verificar_id")

    if not usuario_id:
        messages.info(
            request,
            "Ingresa con tu RUT y contraseña para verificar tu correo.",
        )
        return redirect("usuarios:ingresar")

    usuario = Usuario.objects.filter(
        pk=usuario_id,
        rol="cliente",
        is_active=True,
    ).first()

    if usuario is None:
        request.session.pop("usuario_por_verificar_id", None)

        if request.user.is_authenticated:
            logout(request)

        return redirect("usuarios:ingresar")

    if usuario.correo_verificado_en is not None:
        request.session.pop("usuario_por_verificar_id", None)

        if request.user.is_authenticated:
            return redirect(destino_cliente(usuario))

        return redirect("usuarios:ingresar")

    formulario = VerificarCorreoForm()
    aviso = ""

    if request.method == "POST":
        accion = request.POST.get("accion", "verificar")

        if accion == "reenviar":
            enviado, mensaje = enviar_codigo_verificacion(usuario.pk)

            if enviado:
                messages.success(request, mensaje)
                return redirect("usuarios:verificar_correo")

            # Lo mostramos aunque el formulario no esté enviado.
            aviso = mensaje

        elif accion == "verificar":
            formulario = VerificarCorreoForm(request.POST)

            if formulario.is_valid():
                verificado, mensaje = comprobar_codigo_verificacion(
                    usuario.pk,
                    formulario.cleaned_data["codigo"],
                )

                if verificado:
                    request.session.pop("usuario_por_verificar_id", None)
                    messages.success(request, mensaje)
                    # HU32: lo que pidió antes como invitado pasa a su cuenta
                    pasados = ClienteInvitado.pasar_a_cuenta(usuario)
                    if pasados:
                        messages.info(request, f"Pasamos a tu cuenta {pasados} pedido(s) que hiciste sin cuenta.")

                    if request.user.is_authenticated:
                        usuario.refresh_from_db()
                        return redirect(destino_cliente(usuario))

                    messages.info(
                        request,
                        "Ya puedes ingresar con tu RUT y contraseña.",
                    )
                    return redirect("usuarios:ingresar")

                formulario.add_error("codigo", mensaje)

        else:
            aviso = "La acción solicitada no es válida."

    # Consulta el último código para mostrar tiempos reales.
    ultimo = (
        CodigoVerificacion.objects.filter(
            usuario=usuario,
            proposito=PROPOSITO_VERIFICAR,
        )
        .order_by("-creado_en", "-pk")
        .first()
    )

    segundos_restantes = 0
    segundos_reenvio = 0

    if ultimo is not None:
        ahora = timezone.now()

        segundos_reenvio = max(
            0,
            math.ceil(
                ESPERA_REENVIO_SEGUNDOS
                - (ahora - ultimo.creado_en).total_seconds()
            ),
        )

        if (
            ultimo.usado_en is None
            and ultimo.invalidado_en is None
            and ultimo.intentos_fallidos < MAX_INTENTOS
            and ultimo.correo_destino == usuario.email
        ):
            segundos_restantes = max(
                0,
                math.ceil((ultimo.expira_en - ahora).total_seconds()),
            )

    return render(
        request,
        "usuarios/verificar_correo.html",
        {
            "formulario": formulario,
            "correo_enmascarado": enmascarar_correo(usuario.email),
            "segundos_restantes": segundos_restantes,
            "segundos_reenvio": segundos_reenvio,
            "aviso": aviso,
        },
    )


def _espera_reenvio_recuperacion(request):
    """Segundos restantes antes de permitir otra solicitud en esta sesión."""
    permitido_desde = request.session.get(
        "recuperacion_reenviar_desde",
        0,
    )

    return max(
        0,
        math.ceil(permitido_desde - timezone.now().timestamp()),
    )


@never_cache
@require_http_methods(["GET", "POST"])
def recuperar_contrasena(request):
    """Recibe el RUT y solicita un código de recuperación."""

    formulario = RecuperarContrasenaForm(
        request.POST if request.method == "POST" else None,
    )

    if request.method == "POST" and formulario.is_valid():
        # Además del límite por cuenta del servicio, aplicamos una espera
        # en esta sesión, incluso si el RUT no corresponde a una cuenta.
        espera = _espera_reenvio_recuperacion(request)

        if espera > 0:
            formulario.add_error(
                None,
                f"Espera {espera} segundos antes de solicitar otro código.",
            )

        else:
            rut = formulario.cleaned_data["rut"]

            usuario = Usuario.objects.filter(
                username=rut,
                rol="cliente",
                is_active=True,
                correo_verificado_en__isnull=False,
            ).first()

            # Guardamos el identificador en la sesión.
            # No lo recibiremos desde un input de la segunda pantalla.
            request.session.cycle_key()
            request.session["recuperacion_iniciada"] = True
            request.session["usuario_por_recuperar_id"] = (
                usuario.pk if usuario is not None else None
            )
            request.session["recuperacion_reenviar_desde"] = (
                timezone.now().timestamp()
                + ESPERA_REENVIO_SEGUNDOS
            )

            enviar_codigo_recuperacion(
                request.session["usuario_por_recuperar_id"],
            )

            # La respuesta pública es igual exista o no una cuenta apta.
            messages.info(
                request,
                MENSAJE_SOLICITUD_RECUPERACION,
            )

            return redirect("usuarios:nueva_contrasena")

    return render(
        request,
        "usuarios/recuperar_contrasena.html",
        {"formulario": formulario},
    )


@never_cache
@sensitive_post_parameters(
    "codigo",
    "contrasena",
    "contrasena_confirmacion",
)
@require_http_methods(["GET", "POST"])
def nueva_contrasena(request):
    """Comprueba el código y solicita al servicio cambiar la contraseña."""

    if not request.session.get("recuperacion_iniciada"):
        return redirect("usuarios:recuperar_contrasena")

    usuario_id = request.session.get("usuario_por_recuperar_id")
    formulario = NuevaContrasenaForm()

    if request.method == "POST":
        accion = request.POST.get("accion")

        if accion == "reenviar":
            espera = _espera_reenvio_recuperacion(request)

            if espera > 0:
                messages.info(
                    request,
                    f"Espera {espera} segundos antes de solicitar otro código.",
                )

            else:
                request.session["recuperacion_reenviar_desde"] = (
                    timezone.now().timestamp()
                    + ESPERA_REENVIO_SEGUNDOS
                )

                enviar_codigo_recuperacion(usuario_id)

                messages.info(
                    request,
                    MENSAJE_SOLICITUD_RECUPERACION,
                )

            # Evita repetir el POST al recargar la página.
            return redirect("usuarios:nueva_contrasena")

        elif accion == "cambiar":
            formulario = NuevaContrasenaForm(request.POST)

            if formulario.is_valid():
                correcto, mensaje = restablecer_contrasena(
                    usuario_id=usuario_id,
                    codigo=formulario.cleaned_data["codigo"],
                    nueva_contrasena=formulario.cleaned_data["contrasena"],
                )

                if correcto:
                    # Limpia la sesión y cualquier recuperación pendiente.
                    # El usuario deberá ingresar con su nueva contraseña.
                    logout(request)

                    messages.success(request, mensaje)

                    return redirect("usuarios:ingresar")

                formulario.add_error(None, mensaje)

        else:
            formulario.add_error(
                None,
                "La acción solicitada no es válida.",
            )

    return render(
        request,
        "usuarios/nueva_contrasena.html",
        {
            "formulario": formulario,
            "segundos_reenvio": _espera_reenvio_recuperacion(request),
        },
    )


# =============================================================================
# LEY N° 21.719 (HU27)
# =============================================================================
@never_cache
@login_required
@require_http_methods(["GET", "POST"])
def datos_personales(request):
    """Registra la toma de conocimiento del aviso vigente."""

    if request.user.rol != "cliente":
        raise PermissionDenied

    if request.user.correo_verificado_en is None:
        return redirect("usuarios:verificar_correo")

    # Si ya confirmó esta versión, puede continuar.
    if not request.user.necesita_aviso_datos():
        return redirect("usuarios:inicio_cliente")

    formulario = TomaConocimientoForm(
        data=request.POST if request.method == "POST" else None,
    )

    if request.method == "POST" and formulario.is_valid():
        usuario = request.user

        usuario.datos_personales_leidos_en = timezone.now()
        usuario.datos_personales_version = settings.VERSION_AVISO_DATOS

        usuario.save(
            update_fields=[
                "datos_personales_leidos_en",
                "datos_personales_version",
            ]
        )

        return redirect("usuarios:inicio_cliente")

    return render(
        request,
        "usuarios/datos_personales.html",
        {
            "formulario": formulario,
            "version_aviso": settings.VERSION_AVISO_DATOS,
        },
    )


# =============================================================================
# INICIO SEGÚN EL ROL
# Paneles protegidos mediante sesión y comprobación del rol.
# =============================================================================
@never_cache
@login_required
def inicio_cliente(request):
    """Muestra el menú del cliente que ya confirmó el aviso vigente."""

    if request.user.rol != "cliente":
        raise PermissionDenied
    
    if request.user.correo_verificado_en is None:
        return redirect("usuarios:verificar_correo")

    if request.user.necesita_aviso_datos():
        return redirect("usuarios:datos_personales")

    tipo_cliente = request.user.tipo_cliente

    # Sugerencias del catálogo según el tipo de cliente (HU36):
    # particular -> lentes ópticos; empresa y convenio -> lentes de seguridad.
    # Solo armazones activos y con stock. Si no hay de ese tipo, cualquiera.
    tipo_uso = "optico" if tipo_cliente == "particular" else "seguridad"
    activos = Armazon.objects.filter(activo=True).prefetch_related("variantes")
    sugerencias = [a for a in activos.filter(tipo_uso=tipo_uso) if a.tiene_stock()][:6]
    if not sugerencias:
        sugerencias = [a for a in activos if a.tiene_stock()][:6]

    return render(
        request,
        "usuarios/inicio_cliente.html",
        {"tipo_cliente": tipo_cliente, "sugerencias": sugerencias, "tipo_uso": tipo_uso},
    )


@never_cache
@login_required(login_url="usuarios:ingresar_personal")
def inicio_trabajador(request):
    """Panel reservado para una cuenta de trabajador autenticada."""
    if request.user.rol != "trabajador":
        raise PermissionDenied

    return render(request, "usuarios/inicio_trabajador.html")


@never_cache
@login_required(login_url="usuarios:ingresar_personal")
def inicio_gerencia(request):
    """Panel reservado para una cuenta de gerencia autenticada."""
    if request.user.rol != "gerente":
        raise PermissionDenied

    return render(request, "usuarios/inicio_gerencia.html")

