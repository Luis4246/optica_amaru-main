"""Los pedidos y lotes de la base de datos como los leen las plantillas.

Las plantillas reciben diccionarios con textos ya formateados ("fecha",
"total_clp", "pago", "orden"...). Este archivo los arma desde los modelos;
para guardar se usan los modelos directamente.
"""

from datetime import timedelta

import holidays
from django.utils import timezone

from . import opciones
from .models import Pedido

# Feriados de Chile; los años se agregan solos a medida que se consultan
FERIADOS = holidays.country_holidays("CL")

# Estados que todavía necesitan algo de la óptica (contador y filtro del panel)
ESTADOS_ABIERTOS = ("recibido", "por_autorizar", "en_laboratorio", "listo", "rechazado")

ESTADOS_PAGO = {
    "falta_adelanto": "Seña pendiente",
    "falta_saldo": "Saldo al retirar",
    "pagado": "Pagado",
}


def nombre_de(usuario):
    """Nombre del responsable que se guarda en el historial."""
    return usuario.get_full_name() or usuario.username


def dia(momento):
    """"24/11/2026" """
    return timezone.localtime(momento).strftime("%d/%m/%Y") if momento else ""


def dia_y_hora(momento):
    """"24/11 · 16:05" (fecha y hora del historial)."""
    return timezone.localtime(momento).strftime("%d/%m · %H:%M") if momento else ""


def es_dia_habil(dia):
    """De lunes a viernes y sin feriado."""
    return dia.weekday() < 5 and dia not in FERIADOS


def sumar_dias_habiles(fecha, dias):
    """La fecha después de "dias" días hábiles (sin fines de semana ni feriados)."""
    while dias > 0:
        fecha += timedelta(days=1)
        if es_dia_habil(fecha):
            dias -= 1
    return fecha


def adelanto_de(monto):
    """La seña del 50 %, redondeada hacia arriba."""
    return -(-monto * opciones.PORCENTAJE_ADELANTO // 100)


def con_todo(pedidos=None):
    """Pedidos con lo que necesita pedido_dict, en pocas consultas."""
    pedidos = Pedido.objects.all() if pedidos is None else pedidos
    return pedidos.select_related(
        "cliente__datos_empresa", "invitado", "convenio", "beneficiario", "receta", "lote", "orden", "retiro",
    ).prefetch_related("lineas", "historial", "pagos")


def buscar(numero, pedidos=None):
    """El Pedido con ese número ("OA-0009"), o None."""
    texto = str(numero).upper().removeprefix("OA-")
    if not texto.isdigit():
        return None
    return con_todo(pedidos).filter(pk=int(texto)).first()


# =============================================================================
# PEDIDO
# =============================================================================
def datos_pago(pedido, paga):
    """Seña y saldo del 50 % (None con convenio o si se canceló)."""
    if pedido.convenio_id or pedido.estado == "cancelado":
        return None
    pagos = {pago.tipo: pago for pago in pedido.pagos.all()}
    sena, saldo = pagos.get("sena"), pagos.get("saldo")
    adelanto = adelanto_de(paga)
    limite = sumar_dias_habiles(timezone.localdate(pedido.aceptado_en), opciones.DIAS_HABILES_SENA)

    def pagado(pago):
        return f"{dia_y_hora(pago.fecha)} · {pago.medio}" if pago and pago.recibido else ""

    pago = {
        # Cómo dijo el cliente que pagará la seña: "", "presencial" o "transferencia"
        "metodo": ("transferencia" if sena.comprobante else "presencial") if sena else "",
        "comprobante": sena.comprobante.name if sena and sena.comprobante else "",
        "limite": limite.strftime("%d/%m/%Y"),
        "adelanto_pagado": pagado(sena),
        "saldo_pagado": pagado(saldo),
        "total": paga, "adelanto": adelanto, "saldo": paga - adelanto,
        "total_clp": opciones.pesos(paga), "adelanto_clp": opciones.pesos(adelanto),
        "saldo_clp": opciones.pesos(paga - adelanto),
    }
    if not pago["adelanto_pagado"]:
        pago["estado"] = "falta_adelanto"
    elif not pago["saldo_pagado"]:
        pago["estado"] = "falta_saldo"
    else:
        pago["estado"] = "pagado"
    pago["estado_texto"] = ESTADOS_PAGO[pago["estado"]]
    # Pasó el plazo sin seña: el pedido no se inicia (lo decide la óptica)
    pago["vencido"] = pago["estado"] == "falta_adelanto" and timezone.localdate() > limite
    return pago


def paso(linea):
    return {"estado": linea.estado, "texto": linea.texto, "fecha": dia_y_hora(linea.fecha),
            "responsable": linea.responsable}


def factura_de(pedido):
    """Datos de la factura del pedido grupal: los que se copiaron al aceptarlo.
    Los pedidos guardados antes de copiarlos (factura_* vacíos) usan los de DatosEmpresa."""
    if pedido.factura_razon_social:
        return {"rut": pedido.factura_rut, "razon_social": pedido.factura_razon_social,
                "giro": pedido.factura_giro, "direccion": pedido.factura_direccion}
    empresa = getattr(pedido.cliente, "datos_empresa", None)
    if empresa is None:
        return None
    return {"rut": empresa.rut, "razon_social": empresa.razon_social, "giro": empresa.giro, "direccion": empresa.direccion}


class _SinReemplazo(dict):
    """Deja tal cual las marcas que no conoce: {otra} sigue diciendo {otra}."""

    def __missing__(self, clave):
        return "{" + clave + "}"


def texto_autorizacion(texto, datos):
    """El texto del sindicato con los datos del pedido en {nombre}, {rut}, ... (HU37)."""
    valores = _SinReemplazo(
        nombre=datos["cliente"]["nombre"], rut=datos["cliente"]["rut"],
        domicilio=datos["cliente"]["domicilio"] or "______________________", empresa=datos["empresa"],
        monto=datos["paga_clp"], cuotas=datos["cuotas"], valor_cuota=datos["valor_cuota_clp"],
        mes_inicio=datos["mes_inicio"], carga=datos["beneficiario"], boleta=datos["boleta"] or "________",
        folio=datos["folio"] or "—",
    )
    try:
        return texto.format_map(valores)
    except (ValueError, IndexError, AttributeError):         # llaves sueltas o mal escritas
        return texto


def pedido_dict(pedido):
    """Todo lo que muestran las plantillas de un pedido (las claves que leen las plantillas)."""
    persona = pedido.comprador()
    lineas = list(pedido.lineas.all())
    historial = list(pedido.historial.all())
    grupal = pedido.tipo_cliente == "empresa"
    factura = factura_de(pedido) if grupal else None
    con_convenio = pedido.convenio_id is not None
    empresa = pedido.convenio.empresa if con_convenio else (factura["razon_social"] if factura else "")
    paga = pedido.paga

    if grupal:
        cantidad = len(lineas)
        descripcion = f"Pedido grupal · {cantidad} lente{'s' if cantidad != 1 else ''}"
        beneficiario = f"{cantidad} trabajador{'es' if cantidad != 1 else ''} de {empresa}"
    else:
        descripcion = " · ".join(linea.descripcion for linea in lineas[:2]).replace("Armazón ", "")
        beneficiario = (pedido.beneficiario.nombre if pedido.beneficiario else
                        pedido.datos_anteriores.get("beneficiario") or f"{persona.get_full_name()} (titular)")

    datos = {
        "id": pedido.pk,
        "numero": pedido.numero,
        "fecha": dia(pedido.aceptado_en),
        "cliente": {
            "nombre": persona.get_full_name() or getattr(persona, "username", ""),
            "rut": pedido.cliente.rut_persona() if pedido.cliente else persona.rut,
            "correo": pedido.cliente.email if pedido.cliente else persona.correo,
            "domicilio": pedido.cliente.domicilio if pedido.cliente else "",
            "telefono": persona.telefono,
        },
        "invitado": pedido.invitado_id is not None,
        "beneficiario": beneficiario,
        "descripcion": descripcion,
        "plazo": pedido.plazo,
        # Pedido "sin graduación" (paso 1, sin receta): solo el armazón, sin cristal
        "sin_graduacion": not pedido.cristal,
        "lineas": [(linea.descripcion, opciones.pesos(linea.monto)) for linea in lineas],
        "total_clp": opciones.pesos(pedido.total),
        "con_convenio": con_convenio,
        "empresa": empresa,
        "sindicato": (pedido.convenio.sindicato or f"Sindicato de Trabajadores {empresa}") if con_convenio else "",
        "pide_huella": con_convenio and pedido.convenio.pide_huella,
        "autorizacion_escaneada": bool(pedido.autorizacion_escaneada),
        "area": pedido.area,
        "descuento_texto": pedido.descuento_texto,
        "cubre": pedido.cubre,
        "cubre_clp": opciones.pesos(pedido.cubre),
        "paga": paga,
        "paga_clp": opciones.pesos(paga),
        "cuotas": pedido.cuotas,
        "valor_cuota_clp": opciones.pesos(pedido.valor_cuota) if pedido.cuotas else "",
        "mes_inicio": pedido.mes_inicio,
        "metodo_firma": pedido.get_metodo_firma_display(),
        "metodo_firma_clave": pedido.metodo_firma,         # "dibujo", "codigo" o "casilla"
        "firma_archivo": pedido.firma_archivo,
        # Cuándo aceptó y firmó el presupuesto en la app, y la huella (SHA-256)
        # del presupuesto firmado: van en la autorización para la empresa (HU37)
        "firmado_el": dia_y_hora(pedido.aceptado_en),
        "presupuesto_huella": pedido.presupuesto_huella[:16],
        "receta": pedido.receta.nombre_original if pedido.receta else "",
        "receta_id": pedido.receta_id,
        "estado": pedido.estado,
        "estado_texto": pedido.get_estado_display(),
        # Lo de la orden de trabajo va en orden.historial
        "historial": [paso(linea) for linea in historial if linea.estado != "orden"],
        "orden": None,
        "lote": pedido.lote.numero if pedido.lote else "",
        "folio": pedido.folio,
        "respuesta_empresa": pedido.respuesta_empresa,
        "boleta": pedido.boleta,
        "notas": pedido.notas,
        "pago": datos_pago(pedido, paga),
        "retiro": None,
        "grupal": grupal,
    }

    if con_convenio and pedido.convenio.texto_autorizacion:
        datos["texto_autorizacion"] = texto_autorizacion(pedido.convenio.texto_autorizacion, datos)

    orden = getattr(pedido, "orden", None)
    if orden:
        datos["orden"] = {
            "numero": orden.numero, "laboratorio": orden.laboratorio, "responsable": orden.responsable,
            "observaciones": orden.observaciones, "creada": dia(orden.creada),
            "historial": [paso(linea) for linea in historial if linea.estado == "orden"],
        }

    retiro = getattr(pedido, "retiro", None)
    if retiro:
        datos["retiro"] = {
            "quien": retiro.quien, "nombre": retiro.nombre, "rut": retiro.rut, "relacion": retiro.relacion,
            "metodo": retiro.get_metodo_display(), "fecha": dia_y_hora(retiro.fecha), "responsable": retiro.responsable,
            "serie_cedula": retiro.serie_cedula,
        }

    if grupal:
        datos["trabajadores"] = [
            {"nombre": linea.trabajador_nombre, "rut": linea.trabajador_rut, "detalle": linea.descripcion,
             "monto_clp": opciones.pesos(linea.monto)}
            for linea in lineas
        ]
        if factura:
            neto = round(pedido.total / 1.19)          # los precios incluyen IVA
            datos["factura"] = dict(factura, neto_clp=opciones.pesos(neto), iva_clp=opciones.pesos(pedido.total - neto))
    return datos


def pedidos_del_cliente(usuario):
    """Los pedidos del cliente con cuenta, del más nuevo al más antiguo."""
    return [pedido_dict(p) for p in con_todo(usuario.pedidos.all())]


def senas_pendientes(usuario):
    """Cuántos pedidos del cliente esperan la seña (aviso en Inicio y en el menú)."""
    return sum(1 for p in pedidos_del_cliente(usuario)
               if p["pago"] and p["pago"]["estado"] == "falta_adelanto" and p["estado"] == "recibido")


def por_cobrar(pedidos):
    """Pedidos con algo por cobrar y el monto total (panel de la gerente)."""
    pendientes = [p for p in pedidos if p["pago"] and p["pago"]["estado"] != "pagado"]
    monto = sum(p["pago"]["adelanto"] if p["pago"]["estado"] == "falta_adelanto" else 0 for p in pendientes) \
        + sum(p["pago"]["saldo"] for p in pendientes)
    return {"cantidad": len(pendientes), "monto_clp": opciones.pesos(monto),
            "sin_adelanto": sum(1 for p in pendientes if p["pago"]["estado"] == "falta_adelanto")}


# =============================================================================
# LOTE
# =============================================================================
def lote_dict(lote):
    """El lote con sus pedidos, lo que cubre la empresa y cuántos respondió."""
    pedidos = [pedido_dict(p) for p in con_todo(lote.pedidos.order_by("folio"))]
    autorizados = sum(1 for p in pedidos if p["respuesta_empresa"] == "autorizado")
    rechazados = sum(1 for p in pedidos if p["respuesta_empresa"] == "rechazado")
    return {
        "numero": lote.numero,
        "empresa": lote.convenio.empresa,
        "sindicato": f"Sindicato de Trabajadores {lote.convenio.empresa}",
        "estado": lote.estado,
        "estado_texto": lote.get_estado_display(),
        "creado": dia(lote.creado),
        "creado_por": lote.creado_por,
        "enviado": dia(lote.enviado),
        "enviado_por": lote.enviado_por,
        "respondido": dia(lote.respondido),
        "cantidad": len(pedidos),
        "total_cubre_clp": opciones.pesos(sum(p["cubre"] for p in pedidos)),
        "autorizados": autorizados,
        "rechazados": rechazados,
        "sin_respuesta": len(pedidos) - autorizados - rechazados,
    }, pedidos
