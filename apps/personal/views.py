"""Cuentas del personal de la óptica (HU20 a HU23 y HU42). Solo la gerente las administra.
También cambia el correo de una cuenta de cliente que perdió el acceso (correo_cliente)."""

import secrets
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.admin.models import ADDITION, CHANGE, LogEntry
from django.contrib.auth import update_session_auth_hash
from django.core.paginator import Paginator
from django.db import transaction
from django.utils import timezone
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.usuarios.decoradores import solo_gerente
from apps.usuarios.models import CodigoVerificacion, Usuario

from .forms import ROLES_PERSONAL, CorreoClienteForm, EdicionCuentaForm, NuevaCuentaForm, RestablecerContrasenaForm


def cuentas_personal():
    """Cuentas que se administran aquí: los clientes quedan fuera."""
    return Usuario.objects.exclude(rol="cliente")


def registrar_cambio(request, cuenta, accion, detalle):
    """Guarda quién hizo el cambio y cuándo; se ve en el historial de la cuenta en /administracion/ (HU21)."""
    LogEntry.objects.log_actions(request.user.pk, [cuenta], accion, change_message=detalle)


CUENTAS_POR_PAGINA = 25


@solo_gerente
def listado_cuentas(request):
    """Listado de cuentas con rol y estado, con filtros (HU23)."""
    cuentas = cuentas_personal().order_by("first_name", "last_name")

    rol = request.GET.get("rol", "")
    estado = request.GET.get("estado", "")

    if rol:
        cuentas = cuentas.filter(rol=rol)
    if estado in ("activa", "inactiva"):
        cuentas = cuentas.filter(is_active=estado == "activa")

    # Números de todo el personal (sin filtros), arriba de la lista
    todas = cuentas_personal()
    cifras = {
        "activas": todas.filter(is_active=True).count(),
        "inactivas": todas.filter(is_active=False).count(),
        "trabajadores": todas.filter(is_active=True, rol="trabajador").count(),
        "gerentes": todas.filter(is_active=True, rol="gerente").count(),
    }
    # De a 25 (Evaluación 4: con 3.000 cuentas el listado tardaba casi 1 segundo con 25 usuarios)
    pagina = Paginator(cuentas, CUENTAS_POR_PAGINA).get_page(request.GET.get("pagina"))
    filtros = {clave: valor for clave, valor in (("rol", rol), ("estado", estado)) if valor}
    contexto = {"cuentas": list(pagina), "pagina": pagina, "total": pagina.paginator.count,
                "consulta": urlencode(filtros) + "&" if filtros else "",
                "cifras": cifras, "roles": ROLES_PERSONAL, "rol": rol, "estado": estado}
    return render(request, "personal/listado_cuentas.html", contexto)


def formulario_clave(request, cuenta):
    """
    Campos opcionales para cambiar la contraseña al editar una cuenta (HU42).

    Solo se validan si la gerente escribió algo en ellos; si los deja vacíos,
    la contraseña no cambia. El prefijo "clave" evita choques de nombres
    con los demás campos del formulario.
    """
    escribio = request.method == "POST" and any(
        request.POST.get(f"clave-{campo}") for campo in ("new_password1", "new_password2")
    )
    return RestablecerContrasenaForm(cuenta, request.POST if escribio else None, prefix="clave")


@solo_gerente
def formulario_cuenta(request, pk=None):
    """Crear o editar una cuenta del personal (HU20, HU21). Al editar, también cambia la contraseña (HU42)."""
    cuenta = get_object_or_404(cuentas_personal(), pk=pk) if pk else None
    Formulario = EdicionCuentaForm if pk else NuevaCuentaForm
    form = Formulario(request.POST or None, instance=cuenta)
    form_clave = formulario_clave(request, cuenta) if cuenta else None
    cambia_clave = bool(form_clave and form_clave.is_bound)

    # Un campo disabled ignora lo que llegue en el POST. El superusuario siempre es
    # gerente (Usuario.save) y la gerente perdería el acceso si cambia su propio rol.
    if cuenta and (cuenta.is_superuser or cuenta == request.user):
        form.fields["rol"].disabled = True
        form.fields["rol"].help_text = "El rol de esta cuenta no se puede cambiar."

    # Se validan los dos formularios para mostrar todos los errores a la vez.
    datos_ok = form.is_valid()
    clave_ok = form_clave.is_valid() if cambia_clave else True

    if datos_ok and clave_ok:
        with transaction.atomic():
            guardada = form.save()
            if form.has_changed():
                registrar_cambio(request, guardada, CHANGE if pk else ADDITION, f"Campos: {', '.join(form.changed_data)}")
            if cambia_clave:
                # Al cambiarla se cierran las sesiones abiertas de esa cuenta
                # (Django compara el hash de la contraseña en cada visita).
                form_clave.save()
                # En el historial queda que se cambió, nunca la contraseña.
                registrar_cambio(request, guardada, CHANGE, "Se restableció la contraseña")

        # Si la gerente cambia la suya, su propia sesión sigue abierta.
        if cambia_clave and guardada == request.user:
            update_session_auth_hash(request, guardada)

        if cambia_clave:
            messages.success(request, "La cuenta y su nueva contraseña se guardaron. Entrégale la contraseña en persona.")
        else:
            messages.success(request, "La cuenta se guardó correctamente.")
        return redirect("personal:listado")

    contexto = {"form": form, "cuenta": cuenta, "form_clave": form_clave, "cambia_clave": cambia_clave}
    return render(request, "personal/formulario_cuenta.html", contexto)


@solo_gerente
@require_POST
def cambiar_estado(request, pk):
    """Desactivar o reactivar una cuenta. No se borra, para conservar su historial (HU22)."""
    cuenta = get_object_or_404(cuentas_personal(), pk=pk)

    # Quien desactiva sigue activa, así que nunca se queda la óptica sin gerente.
    if cuenta == request.user:
        messages.error(request, "No puedes desactivar tu propia cuenta.")
        return redirect("personal:listado")

    cuenta.is_active = not cuenta.is_active
    estado = "activó" if cuenta.is_active else "desactivó"
    with transaction.atomic():
        cuenta.save(update_fields=["is_active"])
        registrar_cambio(request, cuenta, CHANGE, f"Se {estado} la cuenta")
    messages.success(request, f"Se {estado} la cuenta de {cuenta.get_full_name() or cuenta.username}.")
    return redirect("personal:listado")


@solo_gerente
def correo_cliente(request):
    """
    Cambia el correo de una cuenta de cliente, después de comprobar la solicitud
    con la empresa o el titular. Además le pone una contraseña al azar: quien la
    conocía (ej.: el encargado que se fue) queda fuera, también de sus sesiones
    abiertas. La empresa entra con "¿Olvidaste tu contraseña?" y el código llega
    al correo nuevo, que queda como verificado porque la gerente lo comprobó.
    """
    form = CorreoClienteForm(request.POST or None)
    if form.is_valid():
        cuenta, correo = form.cleaned_data["rut"], form.cleaned_data["correo"]
        ahora = timezone.now()
        with transaction.atomic():
            cuenta.email, cuenta.correo_verificado_en = correo, ahora
            cuenta.set_password(secrets.token_urlsafe(32))
            cuenta.save(update_fields=["email", "correo_verificado_en", "password"])
            # Los códigos enviados al correo anterior ya no sirven
            CodigoVerificacion.objects.filter(usuario=cuenta, usado_en__isnull=True,
                                              invalidado_en__isnull=True).update(invalidado_en=ahora)
            registrar_cambio(request, cuenta, CHANGE, "La gerente cambió el correo y la contraseña de la cuenta")
        messages.success(request, f"Listo. Pide que ingresen con «¿Olvidaste tu contraseña?» y el RUT "
                                  f"{cuenta.username}: el código llegará a {correo}.")
        return redirect("personal:correo_cliente")
    return render(request, "personal/correo_cliente.html", {"form": form})
