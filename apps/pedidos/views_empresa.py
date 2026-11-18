"""Pedido grupal de la EMPRESA SIN CONVENIO (entrevista con la clienta, 12-11-2026).

Cómo compra este tipo de cliente:
    Una empresa sin convenio compra de una vez los lentes de varios
    trabajadores (por ejemplo 30 lentes de seguridad). La óptica le hace UNA
    factura a la empresa (no una boleta a cada trabajador, como en convenio).

Por eso el encargado arma UN pedido con la lista de sus trabajadores:
    - nombre y RUT de cada uno,
    - armazón, color y talla,
    - si necesita graduación: tipo de cristal y su receta (opcional por
      trabajador; los lentes de seguridad normalmente van sin graduación).

Pasos:
    1. solicitar/empresa/          lista de trabajadores (pedido_empresa)
    2. solicitar/empresa/resumen/  montos, datos de la factura y aceptar
    3. solicitar/enviado/          la misma pantalla de "pedido enviado"

Datos de la empresa para la factura: vienen del registro (modelo
DatosEmpresa de apps/usuarios, usuario.datos_empresa). En el paso 1 se
muestran cerrados y se pueden cambiar; si la cuenta se creó antes de que el
registro los pidiera, se piden ahí la primera vez y se guardan en el modelo.

TEMPORAL (frontend): la lista se guarda en la sesión entre el paso 1 y 2, y
al aceptar el pedido queda en temporal.py como los demás pedidos.
PENDIENTE (backend · Jorge): modelos Pedido y PedidoTrabajador (o líneas
del pedido) y la factura.
"""

import re

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import transaction
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone

from apps.catalogo.models import Armazon
from apps.recetas.forms import RecetaForm
from apps.recetas.models import un_anio_despues
from apps.usuarios.models import DatosEmpresa
from apps.usuarios.validadores import normalizar_rut

from . import correos, opciones, temporal
from .views import solo_clientes

# Máximo de trabajadores en un pedido (para que el formulario no se desborde)
MAXIMO_TRABAJADORES = 60

# Los campos de cada fila se llaman t0-nombre, t0-rut, t1-nombre...
PATRON_FILA = re.compile(r"^t(\d+)-nombre$")


# =============================================================================
# AYUDAS
# =============================================================================
def solo_empresas(vista):
    """Solo el encargado de una empresa sin convenio (los demás van al pedido normal)."""
    @solo_clientes
    def envoltura(request, *args, **kwargs):
        if request.user.tipo_cliente != "empresa":
            return redirect("pedidos:solicitar")
        return vista(request, *args, **kwargs)
    return envoltura


def armazones_disponibles():
    """Armazones activos con stock, con sus colores y tallas (para las listas del formulario)."""
    lista = []
    for armazon in Armazon.objects.filter(activo=True).prefetch_related("variantes"):
        variantes = [v for v in armazon.variantes.all() if v.stock > 0]
        if not variantes:
            continue
        lista.append({
            "pk": armazon.pk,
            "modelo": armazon.modelo,
            "tipo": armazon.get_tipo_uso_display(),
            "precio": armazon.precio,
            "precio_clp": armazon.precio_clp(),
            "foto": armazon.foto.url if armazon.foto else "",     # para verlo en la fila
            "colores": sorted({v.color for v in variantes}),
            "tallas": sorted({v.talla for v in variantes}),
        })
    return lista


# Datos de la empresa para la factura: (campo, mensaje si falta)
CAMPOS_FACTURA = [
    ("rut", "Ingresa el RUT de la empresa."),
    ("razon_social", "Ingresa la razón social."),
    ("giro", "Ingresa el giro de la empresa."),
    ("direccion", "Ingresa la dirección de la empresa."),
    ("cargo", "Ingresa tu cargo en la empresa."),
]


def datos_factura(usuario):
    """
    Datos de la empresa para la factura, con los del encargado.

    Vienen de DatosEmpresa (se guardan al registrarse). Devuelve None si la
    cuenta aún no los tiene (cuentas creadas antes de que el registro los pidiera).
    """
    empresa = DatosEmpresa.objects.filter(usuario=usuario).first()
    if empresa is None:
        return None
    datos = {campo: getattr(empresa, campo) for campo, _ in CAMPOS_FACTURA}
    return dict(datos, encargado=usuario.get_full_name(), correo=usuario.email)


def guardar_factura(usuario, factura):
    """Guarda en DatosEmpresa los datos que el encargado revisó o cambió en el paso 1."""
    DatosEmpresa.objects.update_or_create(
        usuario=usuario,
        defaults={campo: factura[campo] for campo, _ in CAMPOS_FACTURA},
    )


def leer_factura(request):
    """Lee y revisa los datos de la factura del formulario. Devuelve (datos, errores)."""
    datos = {campo: request.POST.get(f"empresa_{campo}", "").strip() for campo, _ in CAMPOS_FACTURA}
    errores = [mensaje for campo, mensaje in CAMPOS_FACTURA if not datos[campo]]
    if datos["rut"]:
        try:
            datos["rut"] = normalizar_rut(datos["rut"])
        except ValidationError:
            errores.append("Revisa el RUT de la empresa.")
    return datos, errores


def leer_filas(request):
    """Lee las filas que envió el formulario, en el orden en que aparecen."""
    indices = sorted(int(m.group(1)) for clave in request.POST if (m := PATRON_FILA.match(clave)))
    filas = []
    for indice in indices:
        prefijo = f"t{indice}-"
        filas.append({
            "indice": indice,
            "nombre": request.POST.get(prefijo + "nombre", "").strip(),
            "rut": request.POST.get(prefijo + "rut", "").strip(),
            "armazon": request.POST.get(prefijo + "armazon", ""),
            "color": request.POST.get(prefijo + "color", ""),
            "talla": request.POST.get(prefijo + "talla", ""),
            "graduacion": request.POST.get(prefijo + "graduacion") == "1",
            "cristal": request.POST.get(prefijo + "cristal", ""),
            "fecha_emision": request.POST.get(prefijo + "fecha_emision", ""),
            # Si vuelve desde el resumen, la receta que ya había subido
            "receta_id": request.POST.get(prefijo + "receta_id", ""),
            "errores": [],
        })
    return filas


def validar_filas(request, filas, armazones):
    """Revisa cada trabajador. Devuelve True si todo está bien.

    Los errores quedan en fila["errores"] para mostrarlos bajo esa fila.
    """
    por_pk = {str(a["pk"]): a for a in armazones}
    ruts_vistos = set()

    for fila in filas:
        errores = fila["errores"]
        if not fila["nombre"]:
            errores.append("Escribe el nombre del trabajador.")

        try:
            fila["rut"] = normalizar_rut(fila["rut"])
        except ValidationError:
            errores.append("Revisa el RUT del trabajador.")
        else:
            if fila["rut"] in ruts_vistos:
                errores.append("Este RUT ya está en la lista.")
            ruts_vistos.add(fila["rut"])

        armazon = por_pk.get(fila["armazon"])
        if armazon is None:
            errores.append("Elige el armazón.")
        elif fila["color"] not in armazon["colores"] or fila["talla"] not in armazon["tallas"]:
            errores.append("Elige el color y la talla.")

        # Graduación (opcional): tipo de cristal y receta de menos de un año
        if fila["graduacion"]:
            if not opciones.buscar(opciones.CRISTALES, fila["cristal"]):
                errores.append("Elige el tipo de cristal.")
            prefijo = f"t{fila['indice']}"
            # Ya subió su receta antes (volvió desde el resumen) y no eligió otra
            guardada = None
            if fila["receta_id"] and f"{prefijo}-archivo_receta" not in request.FILES:
                guardada = request.user.recetas.filter(pk=fila["receta_id"]).first()
            if guardada and not guardada.esta_vencida():
                fila["receta_id"] = guardada.pk
                fila["receta"] = guardada.nombre_original
                continue
            fila["receta_id"] = ""
            receta = RecetaForm(request.POST, request.FILES, prefix=prefijo)
            if not receta.is_valid():
                errores.extend(lista[0] for lista in receta.errors.values())
            elif un_anio_despues(receta.cleaned_data["fecha_emision"]) < timezone.localdate():
                errores.append("La receta tiene más de un año: necesita un examen visual nuevo.")
            fila["receta_form"] = receta

    return not any(fila["errores"] for fila in filas)


def guardar_recetas(usuario, filas):
    """Guarda la receta de cada trabajador con graduación.

    El trabajador queda como "Otra persona" del encargado (Beneficiario),
    así su receta se ve en "Mi receta" y la óptica la revisa como cualquier otra.
    """
    with transaction.atomic():
        for fila in filas:
            if not fila["graduacion"] or "receta_form" not in fila:
                continue
            trabajador, _ = usuario.beneficiarios.update_or_create(
                rut=fila["rut"], defaults={"nombre": fila["nombre"], "parentesco": "otro"},
            )
            receta = fila.pop("receta_form").guardar(usuario, trabajador)
            fila["receta_id"] = receta.pk
            fila["receta"] = receta.nombre_original


def armar_pedido_empresa(filas, armazones):
    """Líneas, montos y plazo del pedido grupal (lo usan el resumen y el guardado)."""
    por_pk = {str(a["pk"]): a for a in armazones}
    trabajadores = []
    total = 0
    plazo = "1 día hábil"
    for fila in filas:
        armazon = por_pk[fila["armazon"]]
        monto = armazon["precio"]
        detalle = f"{armazon['modelo']} · {fila['color']} · talla {fila['talla']}"
        if fila["graduacion"]:
            cristal = opciones.buscar(opciones.CRISTALES, fila["cristal"])
            monto += cristal["precio"]
            detalle += f" · cristal {cristal['nombre'].lower()}"
            # El plazo del pedido es el del cristal que más demora
            if opciones.CRISTALES.index(cristal) > [c["plazo"] for c in opciones.CRISTALES].index(plazo):
                plazo = cristal["plazo"]
        else:
            detalle += " · sin graduación"
        total += monto
        trabajadores.append({
            "nombre": fila["nombre"],
            "rut": fila["rut"],
            "detalle": detalle,
            "graduacion": fila["graduacion"],
            "receta": fila.get("receta", ""),
            "receta_id": fila.get("receta_id"),
            "monto": monto,
            "monto_clp": opciones.pesos(monto),
        })

    # Los precios incluyen IVA: la factura lo muestra separado
    neto = round(total / 1.19)
    adelanto = -(-total * opciones.PORCENTAJE_ADELANTO // 100)
    return {
        # 50 % de adelanto y 50 % al retirar
        "adelanto_clp": opciones.pesos(adelanto),
        "saldo_clp": opciones.pesos(total - adelanto),
        "trabajadores": trabajadores,
        "cantidad": len(trabajadores),
        "total": total,
        "total_clp": opciones.pesos(total),
        "neto_clp": opciones.pesos(neto),
        "iva_clp": opciones.pesos(total - neto),
        "plazo": plazo,
    }


# =============================================================================
# PASO 1: LISTA DE TRABAJADORES
# =============================================================================
@solo_empresas
def pedido_empresa(request):
    armazones = armazones_disponibles()
    filas = request.session.get("pedido_empresa", {}).get("filas", [])
    factura = datos_factura(request.user)
    errores_factura = []

    if request.method == "POST":
        filas = leer_filas(request)
        factura, errores_factura = leer_factura(request)
        if errores_factura:
            messages.error(request, "Completa los datos de la empresa para la factura.")
            validar_filas(request, filas, armazones)
        elif not filas:
            messages.error(request, "Agrega al menos un trabajador.")
        elif len(filas) > MAXIMO_TRABAJADORES:
            messages.error(request, f"Puedes pedir hasta {MAXIMO_TRABAJADORES} lentes por pedido.")
        elif not validar_filas(request, filas, armazones):
            messages.error(request, "Revisa los datos marcados en rojo. Si alguien necesita graduación, vuelve a elegir su receta.")
        else:
            guardar_factura(request.user, factura)
            guardar_recetas(request.user, filas)
            for fila in filas:
                fila.pop("errores", None)
            request.session["pedido_empresa"] = {"filas": filas}
            return redirect("pedidos:empresa_resumen")

    # Sin filas (primera vez): una fila vacía; si viene del catálogo, con ese armazón
    if not filas:
        filas = [{"indice": 0, "armazon": request.GET.get("armazon", ""), "errores": []}]

    return render(request, "pedidos/empresa_trabajadores.html", {
        "filas": filas,
        "armazones": armazones,
        "cristales": opciones.CRISTALES,
        "factura": factura,
        "errores_factura": errores_factura,
        "maximo": MAXIMO_TRABAJADORES,
    })


# =============================================================================
# PASO 2: RESUMEN, FACTURA Y ACEPTAR EL PRESUPUESTO
# =============================================================================
@solo_empresas
def resumen_empresa(request):
    filas = request.session.get("pedido_empresa", {}).get("filas")
    armazones = armazones_disponibles()
    disponibles = {str(a["pk"]) for a in armazones}
    if not filas or any(fila["armazon"] not in disponibles for fila in filas):
        return redirect("pedidos:empresa")

    factura = datos_factura(request.user)
    if factura is None:                   # sin datos para la factura, vuelve al paso 1
        return redirect("pedidos:empresa")
    pedido = armar_pedido_empresa(filas, armazones)

    if request.method == "POST":
        if not request.POST.get("acepto"):
            messages.error(request, "Marca la casilla para aceptar el presupuesto.")
            return redirect("pedidos:empresa_resumen")

        # TEMPORAL (frontend): el pedido se guarda en temporal.py.
        # PENDIENTE (backend · Jorge): Pedido de empresa con sus líneas y la factura.
        usuario = request.user
        nombre = usuario.get_full_name() or usuario.username
        empresa = factura["razon_social"]
        cantidad = pedido["cantidad"]
        nuevo = temporal.agregar_pedido({
            "fecha": temporal.hoy(),
            "cliente": {"nombre": nombre, "rut": usuario.username, "correo": usuario.email,
                        "domicilio": usuario.domicilio, "telefono": usuario.telefono},
            "beneficiario": f"{cantidad} trabajador{'es' if cantidad != 1 else ''} de {empresa}",
            "estado": "recibido",
            "descripcion": f"Pedido grupal · {cantidad} lente{'s' if cantidad != 1 else ''}",
            "con_convenio": False,
            "empresa": empresa,
            "sindicato": "",
            "plazo": pedido["plazo"],
            "lineas": [(f"{t['nombre']} · {t['detalle']}", t["monto_clp"]) for t in pedido["trabajadores"]],
            "total_clp": pedido["total_clp"],
            "descuento_texto": "",
            "cubre": 0,
            "cubre_clp": "$0",
            "paga_clp": pedido["total_clp"],
            "cuotas": 0,
            "valor_cuota_clp": "",
            "mes_inicio": "",
            "metodo_firma": "Aceptado por el encargado de la empresa",
            "receta": "",
            "receta_id": None,
            # Lo propio del pedido grupal
            "grupal": True,
            "trabajadores": pedido["trabajadores"],
            "factura": dict(factura, neto_clp=pedido["neto_clp"], iva_clp=pedido["iva_clp"]),
            "historial": [
                {"estado": "recibido", "texto": "Pedido grupal recibido desde la app", "fecha": temporal.ahora(), "responsable": nombre},
                {"estado": "firmado", "texto": f"Presupuesto aceptado por {nombre} ({empresa})", "fecha": temporal.ahora(), "responsable": nombre},
            ],
            "orden": None,
            "lote": "",
            "respuesta_empresa": "",
            "boleta": "",
            "notas": "",
        })
        # El N° del pedido y su detalle llegan al correo del encargado
        correos.enviar_pedido_recibido(request, nuevo, reverse("pedidos:detalle", args=[nuevo["numero"]]))
        request.session["pedido_enviado"] = nuevo
        request.session.pop("pedido_empresa", None)
        return redirect("pedidos:enviado")

    return render(request, "pedidos/empresa_resumen.html", {
        "pedido": pedido,
        "factura": factura,
        "paso_anterior": reverse("pedidos:empresa"),
    })
