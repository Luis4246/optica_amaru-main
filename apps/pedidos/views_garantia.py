"""Garantía y reclamos (Ciclo 3).

Historias:
    HU17  el cliente registra un reclamo o incidencia de sus lentes.
    HU38  el personal registra el envío y la recepción de la garantía en el
          laboratorio y la acción realizada (reemplaza la ficha en papel).

Del cliente (menú "Garantía"):
    garantia/                   sus reclamos y su estado
    garantia/nueva/             nuevo reclamo de un pedido ya retirado

Del personal (panel, "Garantías"):
    personal/garantias/         todos los reclamos, con filtros
    personal/garantias/<num>/   detalle y acciones: revisar, enviar al
                                laboratorio, recibir y resolver

Estados: recibida -> en_revision -> en_laboratorio -> resuelta
         (o "rechazada" si no corresponde la garantía).
Cada cambio queda en el historial del reclamo (qué, cuándo y quién).

TEMPORAL (frontend): los reclamos se guardan en temporal.py, en la lista
datos["garantias"], y la foto en multimedia/temporal/garantias/.
PENDIENTE (backend · Jorge): modelos Garantia e HistorialGarantia.
"""

from pathlib import Path
from uuid import uuid4

from django.contrib import messages
from django.core.files.storage import default_storage
from django.http import FileResponse, Http404
from django.shortcuts import redirect, render
from django.urls import reverse

from . import opciones, temporal
from .views import solo_clientes
from .views_personal import panel_de, solo_personal

# Qué le pasó a los lentes (lo elige el cliente)
MOTIVOS = [
    "Cristal rayado o dañado",
    "Armazón quebrado o suelto",
    "No veo bien con la graduación",
    "Molestia al usarlos",
    "Otro problema",
]

ESTADOS_GARANTIA = {
    "recibida": "Recibida",
    "en_revision": "En revisión",
    "en_laboratorio": "En laboratorio",
    "resuelta": "Resuelta",
    "rechazada": "Sin garantía",
}

# Lo que hizo la óptica o el laboratorio al resolverla
ACCIONES = ["Reparación del armazón", "Cambio de cristales", "Cambio de armazón", "Ajuste en la óptica"]

# Meses de garantía desde el retiro (lo informa la óptica)
MESES_GARANTIA = 6


# =============================================================================
# DATOS (TEMPORAL)
# =============================================================================
def garantias(datos):
    """La lista de reclamos (la crea si el archivo temporal aún no la tiene)."""
    return datos.setdefault("garantias", [])


def con_textos(garantia):
    garantia["estado_texto"] = ESTADOS_GARANTIA.get(garantia["estado"], garantia["estado"])
    garantia["abierta"] = garantia["estado"] not in ("resuelta", "rechazada")
    return garantia


def buscar(datos, numero):
    garantia = next((g for g in garantias(datos) if g["numero"] == numero), None)
    return con_textos(garantia) if garantia else None


def siguiente_numero(datos):
    """G-0002 si la última es G-0001."""
    numeros = [int(g["numero"].split("-")[1]) for g in garantias(datos)]
    return f"G-{max(numeros, default=0) + 1:04d}"


def registrar(garantia, texto, responsable, estado=""):
    garantia["historial"].append({"estado": estado, "texto": texto, "fecha": temporal.ahora(), "responsable": responsable})
    if estado:
        garantia["estado"] = estado


# =============================================================================
# CLIENTE: mis reclamos y nuevo reclamo (HU17)
# =============================================================================
@solo_clientes
def mis_garantias(request):
    datos = temporal.leer()
    mias = [con_textos(g) for g in garantias(datos) if g["cliente"]["rut"] == request.user.username]
    return render(request, "garantia/mis_garantias.html", {"garantias": mias, "meses": MESES_GARANTIA})


@solo_clientes
def nueva_garantia(request):
    """Reclamo de un pedido que ya retiró. Puede adjuntar una foto (opcional)."""
    datos = temporal.leer()
    retirados = [p for p in temporal.pedidos_del_cliente(request.user.username) if p["estado"] == "retirado"]
    errores = []

    if request.method == "POST":
        numero = request.POST.get("pedido", "")
        motivo = request.POST.get("motivo", "")
        detalle = request.POST.get("detalle", "").strip()
        foto = request.FILES.get("foto")
        pedido = next((p for p in retirados if p["numero"] == numero), None)

        if pedido is None:
            errores.append("Elige el pedido de los lentes con problemas.")
        if motivo not in MOTIVOS:
            errores.append("Elige qué le pasó a tus lentes.")
        if len(detalle) < 10:
            errores.append("Cuéntanos un poco más qué pasó (al menos 10 letras).")
        extension = Path(foto.name).suffix.lower().lstrip(".") if foto else ""
        if foto and extension not in ("jpg", "jpeg", "png"):
            errores.append("La foto debe ser JPG o PNG.")
        elif foto and foto.size > opciones.TAMANO_COMPROBANTE_MB * 1024 * 1024:
            errores.append(f"La foto no puede pesar más de {opciones.TAMANO_COMPROBANTE_MB} MB.")

        if not errores:
            nombre = temporal.nombre_de(request.user)
            garantia = {
                "numero": siguiente_numero(datos),
                "fecha": temporal.hoy(),
                "pedido": numero,
                "descripcion_pedido": pedido["descripcion"],
                "cliente": {"nombre": nombre, "rut": request.user.username, "correo": request.user.email,
                            "telefono": request.user.telefono},
                "motivo": motivo,
                "detalle": detalle,
                # Nombre al azar: la foto solo la ve el personal y el cliente
                "foto": default_storage.save(f"temporal/garantias/{uuid4().hex}.{extension}", foto) if foto else "",
                "estado": "recibida",
                "laboratorio": "",
                "accion": "",
                "respuesta": "",
                "historial": [],
            }
            registrar(garantia, f"Reclamo recibido desde la app: {motivo.lower()}", nombre, "recibida")
            garantias(datos).insert(0, garantia)
            temporal.guardar(datos)
            messages.success(request, f"Recibimos tu reclamo {garantia['numero']}. La óptica lo revisará y te contactará.")
            return redirect("pedidos:mis_garantias")

    return render(request, "garantia/nueva.html", {
        "retirados": retirados,
        "motivos": MOTIVOS,
        "errores": errores,
        "datos": request.POST,
        "elegido": request.GET.get("pedido", ""),
        "meses": MESES_GARANTIA,
    })


def ver_foto(request, numero):
    """La foto del reclamo: solo el cliente que lo hizo y el personal."""
    if not request.user.is_authenticated:
        raise Http404("No encontramos esa foto.")
    garantia = buscar(temporal.leer(), numero)
    es_dueno = garantia and garantia["cliente"]["rut"] == request.user.username
    es_personal = request.user.rol in ("trabajador", "gerente")
    if not garantia or not garantia["foto"] or not (es_dueno or es_personal):
        raise Http404("No encontramos esa foto.")
    return FileResponse(default_storage.open(garantia["foto"], "rb"))


# =============================================================================
# PERSONAL: lista, detalle y seguimiento con el laboratorio (HU38)
# =============================================================================
FILTROS = [("abiertas", "Abiertas"), ("en_laboratorio", "En laboratorio"), ("cerradas", "Cerradas"), ("todas", "Todas")]


@solo_personal
def lista_garantias(request):
    todas = [con_textos(g) for g in garantias(temporal.leer())]
    filtro = request.GET.get("estado", "abiertas")

    def filtrar(valor):
        if valor == "abiertas":
            return [g for g in todas if g["abierta"]]
        if valor == "cerradas":
            return [g for g in todas if not g["abierta"]]
        if valor == "en_laboratorio":
            return [g for g in todas if g["estado"] == "en_laboratorio"]
        return todas

    return render(request, "garantia/personal_lista.html", {
        "garantias": filtrar(filtro),
        "filtros": [(valor, texto, len(filtrar(valor))) for valor, texto in FILTROS],
        "filtro": filtro,
        "panel": panel_de(request.user),
    })


@solo_personal
def detalle_garantia(request, numero):
    datos = temporal.leer()
    garantia = buscar(datos, numero)
    if garantia is None:
        raise Http404("No encontramos ese reclamo.")

    if request.method == "POST":
        accion = request.POST.get("accion", "")
        responsable = temporal.nombre_de(request.user)
        estado = garantia["estado"]

        if accion == "revisar" and estado == "recibida":
            registrar(garantia, "La óptica revisa los lentes", responsable, "en_revision")
            messages.success(request, "El reclamo quedó en revisión.")
        elif accion == "laboratorio" and estado == "en_revision":
            laboratorio = request.POST.get("laboratorio", "")
            if laboratorio not in temporal.LABORATORIOS:
                messages.error(request, "Elige el laboratorio.")
                return redirect("pedidos:personal_garantia", numero=numero)
            garantia["laboratorio"] = laboratorio
            registrar(garantia, f"Enviada al laboratorio {laboratorio}", responsable, "en_laboratorio")
            messages.success(request, f"Registraste el envío a {laboratorio}.")
        elif accion in ("resolver", "rechazar") and estado in ("en_revision", "en_laboratorio"):
            respuesta = request.POST.get("respuesta", "").strip()
            if accion == "resolver":
                hecha = request.POST.get("accion_realizada", "")
                if hecha not in ACCIONES:
                    messages.error(request, "Elige qué se hizo con los lentes.")
                    return redirect("pedidos:personal_garantia", numero=numero)
                garantia["accion"] = hecha
                if estado == "en_laboratorio":
                    registrar(garantia, f"Recibida del laboratorio {garantia['laboratorio']}", responsable)
                registrar(garantia, f"Resuelta: {hecha.lower()}", responsable, "resuelta")
                messages.success(request, "Reclamo resuelto. El cliente ya lo ve en su app.")
            else:
                if not respuesta:
                    messages.error(request, "Explícale al cliente por qué no corresponde la garantía.")
                    return redirect("pedidos:personal_garantia", numero=numero)
                registrar(garantia, "No corresponde la garantía", responsable, "rechazada")
                messages.success(request, "Registraste que no corresponde la garantía.")
            garantia["respuesta"] = respuesta
        else:
            return redirect("pedidos:personal_garantia", numero=numero)

        temporal.guardar(datos)
        return redirect("pedidos:personal_garantia", numero=numero)

    return render(request, "garantia/personal_detalle.html", {
        "garantia": garantia,
        "pedido": temporal.buscar_pedido(datos, garantia["pedido"]),
        "laboratorios": temporal.LABORATORIOS,
        "acciones": ACCIONES,
        "panel": panel_de(request.user),
        "url_foto": reverse("pedidos:garantia_foto", args=[numero]) if garantia["foto"] else "",
    })
