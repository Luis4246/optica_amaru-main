"""Datos TEMPORALES compartidos: pedidos, recetas y lotes (Ciclo 2 · frontend).

¿Por qué existe este archivo?
    Mientras no existan los modelos Pedido, Receta, OrdenTrabajo y Lote, las
    pantallas del cliente y del personal necesitan ver LOS MISMOS datos:
    el cliente firma un pedido y el trabajador lo ve en su panel; el
    trabajador cambia el estado y el cliente lo ve en "Mis pedidos".
    La sesión no sirve para eso (cada usuario tiene la suya), así que se
    guardan en un archivo JSON dentro de multimedia/ (que no se sube a git):

        multimedia/temporal/datos_temporales.json

    La primera vez se crea con datos de ejemplo para mostrar el panel.
    Para dejar los datos de muestra de las cuentas de prueba (datos_muestra.py):
        python manage.py reiniciar_datos_temporales

PENDIENTE (backend · Jorge y Guido): reemplazar estas funciones por los
modelos y BORRAR este archivo y la carpeta multimedia/temporal.
"""

import json
from datetime import date, datetime, timedelta
from pathlib import Path

from django.conf import settings
from django.utils import timezone

from . import opciones
from .archivos_firma import guardar_imagen_firma

# =============================================================================
# ESTADOS DEL PEDIDO (RF11) Y OPCIONES DEL PERSONAL
# =============================================================================
ESTADOS = {
    "recibido": "Recibido",
    "por_autorizar": "Por autorizar",
    "en_laboratorio": "En laboratorio",
    "listo": "Listo para retiro",
    "retirado": "Retirado",
    "rechazado": "No autorizado",          # la empresa no autorizó el descuento (se muestra así)
    "cancelado": "Cancelado",
}

# Estados que todavía necesitan algo de la óptica (para el contador del panel)
ESTADOS_ABIERTOS = ("recibido", "por_autorizar", "en_laboratorio", "listo", "rechazado")

ESTADOS_RECETA = {
    "por_revisar": "Por revisar",
    "revisada": "Revisada",
    "vencida": "Vencida",
}

ESTADOS_LOTE = {
    "por_revisar": "Por revisar",          # lo armó el trabajador; falta la gerente
    "enviado": "Enviado a la empresa",     # la gerente lo revisó y lo envió
    "respondido": "Respondido",            # todos los pedidos tienen respuesta
}

# TEMPORAL: laboratorios con los que trabaja la óptica.
# PENDIENTE (backend · Jorge): modelo Laboratorio o lista en la configuración.
LABORATORIOS = [
    "Taller de la óptica (Calama)",
    "Laboratorio Óptico Antofagasta",
    "Laboratorio Visión Norte (Santiago)",
]


# =============================================================================
# LEER Y GUARDAR EL ARCHIVO
# =============================================================================
def ruta_archivo():
    return Path(settings.MEDIA_ROOT) / "temporal" / "datos_temporales.json"


def leer():
    """Todos los datos temporales. Si el archivo no existe, crea los de ejemplo."""
    ruta = ruta_archivo()
    if not ruta.exists():
        guardar(datos_de_ejemplo())
    with open(ruta, encoding="utf-8") as archivo:
        return json.load(archivo)


def guardar(datos):
    ruta = ruta_archivo()
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with open(ruta, "w", encoding="utf-8") as archivo:
        json.dump(datos, archivo, ensure_ascii=False, indent=2)


def reiniciar():
    """
    Deja los datos de MUESTRA de las cuentas de prueba (comando
    reiniciar_datos_temporales). Las pruebas siguen con datos_de_ejemplo().
    """
    from .datos_muestra import datos_de_muestra
    guardar(datos_de_muestra())


def ahora():
    """Fecha y hora para el historial. Ej.: "11/11 · 16:05"."""
    return timezone.localtime().strftime("%d/%m · %H:%M")


def hoy():
    return timezone.localdate().strftime("%d/%m/%Y")


def nombre_de(usuario):
    """Nombre del responsable que se guarda en el historial."""
    return usuario.get_full_name() or usuario.username


# =============================================================================
# PEDIDOS
# =============================================================================
# =============================================================================
# PAGO 50 % / 50 % (particular y empresa sin convenio)
# El pedido guarda en "pago" cuándo y cómo se pagó cada mitad.
# Con convenio no hay pago 50/50: se descuenta por planilla.
# PENDIENTE (backend · Jorge): modelo Pago (pedido, tipo adelanto/saldo,
# monto, medio, fecha y usuario que lo registró).
# =============================================================================
ESTADOS_PAGO = {
    "falta_adelanto": "Seña pendiente",
    "falta_saldo": "Saldo al retirar",
    "pagado": "Pagado",
}


def sumar_dias_habiles(fecha, dias):
    """La fecha después de "dias" días hábiles (sin sábados ni domingos).
    PENDIENTE: descontar también los feriados (librería holidays, Jorge)."""
    while dias > 0:
        fecha += timedelta(days=1)
        if fecha.weekday() < 5:
            dias -= 1
    return fecha


def con_pago(pedido):
    """Agrega pedido["pago"] con los montos y el estado del pago, o None si no corresponde."""
    if pedido.get("con_convenio") or pedido["estado"] == "cancelado":
        pedido["pago"] = None
        return
    pago = pedido.get("pago") or {}
    total = opciones.pesos_a_numero(pedido.get("paga_clp") or pedido.get("total_clp"))
    adelanto = -(-total * opciones.PORCENTAJE_ADELANTO // 100)       # redondea hacia arriba
    # Pedidos de ejemplo que ya avanzaron: el adelanto (y al retirar, el saldo) ya se pagó
    if "adelanto_pagado" not in pago:
        pago["adelanto_pagado"] = "Registrado" if pedido["estado"] in ("en_laboratorio", "listo", "retirado") else ""
        pago["saldo_pagado"] = "Registrado" if pedido["estado"] == "retirado" else ""
    # Cómo pagará la seña: "" (aún no elige), "presencial" o "transferencia"
    pago.setdefault("metodo", "")
    pago.setdefault("comprobante", "")
    # Plazo de la seña: 5 días hábiles desde el día del pedido
    if not pago.get("limite"):
        dia = datetime.strptime(pedido["fecha"], "%d/%m/%Y").date()
        pago["limite"] = sumar_dias_habiles(dia, opciones.DIAS_HABILES_SENA).strftime("%d/%m/%Y")
    pago.update(
        total=total, adelanto=adelanto, saldo=total - adelanto,
        total_clp=opciones.pesos(total), adelanto_clp=opciones.pesos(adelanto), saldo_clp=opciones.pesos(total - adelanto),
    )
    if not pago["adelanto_pagado"]:
        pago["estado"] = "falta_adelanto"
    elif not pago["saldo_pagado"]:
        pago["estado"] = "falta_saldo"
    else:
        pago["estado"] = "pagado"
    pago["estado_texto"] = ESTADOS_PAGO[pago["estado"]]
    # Pasó el plazo sin seña: el pedido no se inicia (lo decide la óptica)
    pago["vencido"] = pago["estado"] == "falta_adelanto" and \
        timezone.localdate() > datetime.strptime(pago["limite"], "%d/%m/%Y").date()
    pedido["pago"] = pago


def senas_pendientes(rut):
    """Cuántos pedidos del cliente esperan la seña (aviso en Inicio y en el menú)."""
    return sum(1 for p in pedidos_del_cliente(rut)
               if p.get("pago") and p["pago"]["estado"] == "falta_adelanto" and p["estado"] == "recibido")


def por_cobrar(pedidos):
    """Pedidos con algo por cobrar y el monto total (panel de la gerente)."""
    pendientes = [p for p in pedidos if p.get("pago") and p["pago"]["estado"] != "pagado"]
    monto = sum(p["pago"]["adelanto"] if p["pago"]["estado"] == "falta_adelanto" else 0 for p in pendientes) \
        + sum(p["pago"]["saldo"] for p in pendientes)
    return {"cantidad": len(pendientes), "monto_clp": opciones.pesos(monto),
            "sin_adelanto": sum(1 for p in pendientes if p["pago"]["estado"] == "falta_adelanto")}


def con_textos(pedido):
    """Agrega los textos que muestran las plantillas."""
    pedido["estado_texto"] = ESTADOS.get(pedido["estado"], pedido["estado"])
    con_pago(pedido)
    # Descuento del convenio: "50 %" o "$30.000". Los pedidos de ejemplo solo traen el porcentaje.
    pedido.setdefault("descuento_texto", f"{pedido.get('porcentaje', 0)} %")
    return pedido


def todos_los_pedidos(datos=None):
    datos = datos or leer()
    return [con_textos(p) for p in datos["pedidos"]]


def pedidos_del_cliente(rut):
    return [p for p in todos_los_pedidos() if p["cliente"]["rut"] == rut]


def buscar_pedido(datos, numero):
    """El pedido con ese número dentro de "datos", o None."""
    pedido = next((p for p in datos["pedidos"] if p["numero"] == numero), None)
    return con_textos(pedido) if pedido else None


def siguiente_numero(datos):
    """OA-0009 si el último es OA-0008."""
    numeros = [int(p["numero"].split("-")[1]) for p in datos["pedidos"]]
    return f"OA-{max(numeros, default=0) + 1:04d}"


# Los datos de las empresas sin convenio para la factura ya no van aquí:
# están en el modelo DatosEmpresa (apps/usuarios), que se llena al registrarse.


def agregar_pedido(pedido):
    """Guarda el pedido y, si corresponde, su firma como archivo PNG."""
    datos = leer()
    pedido = dict(pedido)
    pedido["numero"] = siguiente_numero(datos)

    # La imagen llega validada desde firmar_presupuesto.
    # Se retira del diccionario para no guardar el base64 en el JSON.
    imagen = pedido.pop("firma_imagen", "")

    if imagen:
        pedido["firma_archivo"] = guardar_imagen_firma(imagen)
    else:
        pedido["firma_archivo"] = ""

    datos["pedidos"].insert(0, pedido)
    guardar(datos)

    return con_textos(pedido)


def registrar(pedido, texto, responsable, estado=""):
    """Agrega una línea al historial: qué pasó, cuándo y quién (RF11)."""
    pedido["historial"].append({"estado": estado, "texto": texto, "fecha": ahora(), "responsable": responsable})


def siguiente_orden(datos):
    """Número de la próxima orden de trabajo. Ej.: OT-0004."""
    numeros = [int(p["orden"]["numero"].split("-")[1]) for p in datos["pedidos"] if p.get("orden")]
    return f"OT-{max(numeros, default=0) + 1:04d}"


def nueva_orden(datos, laboratorio, responsable, observaciones=""):
    """Orden de trabajo compartida: cualquier trabajador la puede seguir (HU12)."""
    return {
        "numero": siguiente_orden(datos),
        "laboratorio": laboratorio,
        "responsable": responsable,
        "observaciones": observaciones,
        "creada": hoy(),
        "historial": [{"texto": f"Orden creada · {laboratorio}", "fecha": ahora(), "responsable": responsable}],
    }


# =============================================================================
# RECETAS (una por cliente: la última que subió)
# =============================================================================
def receta_del_cliente(rut):
    return leer()["recetas"].get(rut)


def guardar_receta(rut, receta):
    datos = leer()
    datos["recetas"][rut] = receta
    guardar(datos)


# =============================================================================
# LOTES
# =============================================================================
def con_textos_lote(lote):
    lote["estado_texto"] = ESTADOS_LOTE.get(lote["estado"], lote["estado"])
    return lote


def buscar_lote(datos, numero):
    lote = next((l for l in datos["lotes"] if l["numero"] == numero), None)
    return con_textos_lote(lote) if lote else None


def siguiente_lote(datos):
    numeros = [int(l["numero"].split("-")[1]) for l in datos["lotes"]]
    return f"L-{max(numeros, default=0) + 1:04d}"


# =============================================================================
# DATOS DE EJEMPLO
# Clientes inventados (RUT válidos pero ficticios) con pedidos en todos los
# estados, para mostrar el panel del trabajador y los lotes.
# =============================================================================
def _fecha(dias_atras):
    return (date.today() - timedelta(days=dias_atras)).strftime("%d/%m/%Y")


def _corta(dias_atras, hora):
    return (date.today() - timedelta(days=dias_atras)).strftime("%d/%m") + f" · {hora}"


def _pedido(numero, dias, cliente, armazon, color, talla, cristal, tratamientos, empresa="", cuotas=0,
            beneficiario="", boleta="", estado="recibido"):
    """Arma un pedido de ejemplo con los mismos cálculos que el paso 3."""
    cristal = opciones.buscar(opciones.CRISTALES, cristal)
    precios_armazon = {"Steelpro Spy": 25000, "Uvex Pheos": 32000, "Ray-Ban RB5154": 79990, "Lumière 220": 45000}
    lineas = [(f"Armazón {armazon} · {color} · {talla}", precios_armazon[armazon]),
              (f"Cristales {cristal['nombre'].lower()}", cristal["precio"])]
    for valor in tratamientos:
        tratamiento = opciones.buscar(opciones.TRATAMIENTOS, valor)
        lineas.append((tratamiento["nombre"], tratamiento["precio"]))

    total = sum(monto for _, monto in lineas)
    porcentaje = opciones.PORCENTAJE_COBERTURA if empresa else 0
    cubre = total * porcentaje // 100
    paga = total - cubre
    return {
        "numero": numero,
        "fecha": _fecha(dias),
        "cliente": cliente,
        "beneficiario": beneficiario or f"{cliente['nombre']} (titular)",
        "descripcion": f"{armazon} · {color} · {talla} · Cristales {cristal['nombre'].lower()}",
        "plazo": cristal["plazo"],
        "lineas": [(texto, opciones.pesos(monto)) for texto, monto in lineas],
        "total_clp": opciones.pesos(total),
        "con_convenio": bool(empresa),
        "empresa": empresa,
        "sindicato": f"Sindicato de Trabajadores {empresa}" if empresa else "",
        "porcentaje": porcentaje,
        "cubre": cubre,
        "cubre_clp": opciones.pesos(cubre),
        "paga_clp": opciones.pesos(paga),
        "cuotas": cuotas,
        "valor_cuota_clp": opciones.pesos(-(-paga // cuotas)) if cuotas else "",
        "mes_inicio": opciones.meses_inicio(1)[0] if cuotas else "",
        "metodo_firma": "Firma dibujada",
        "estado": estado,
        "historial": [
            {"estado": "recibido", "texto": "Pedido recibido desde la app", "fecha": _corta(dias, "10:12"), "responsable": cliente["nombre"]},
            {"estado": "firmado", "texto": "Presupuesto aceptado con firma dibujada", "fecha": _corta(dias, "10:15"), "responsable": cliente["nombre"]},
        ],
        "orden": None,
        "lote": "",
        "respuesta_empresa": "",
        "boleta": boleta,
        "notas": "",
    }


def _cliente(nombre, rut, correo, domicilio, telefono="+56 9 5555 0000"):
    return {"nombre": nombre, "rut": rut, "correo": correo, "domicilio": domicilio, "telefono": telefono}


def _orden(numero, dias, laboratorio, responsable, historial_extra=()):
    historial = [{"texto": f"Orden creada y enviada a {laboratorio}", "fecha": _corta(dias, "11:30"), "responsable": responsable}]
    historial += list(historial_extra)
    return {"numero": numero, "laboratorio": laboratorio, "responsable": responsable,
            "observaciones": "", "creada": _fecha(dias), "historial": historial}


def datos_de_ejemplo():
    vendedora = "Marisol Quispe"          # trabajadora ficticia de los ejemplos
    gerente = "Gerencia"

    pedro = _cliente("Pedro Rojas Castillo", "16.234.561-3", "pedro.rojas@correo.cl", "Av. Granaderos 2150, Calama")
    camila = _cliente("Camila Flores Mamani", "18.452.390-6", "camila.flores@correo.cl", "Calle Sotomayor 1840, Calama")
    luis = _cliente("Luis Choque Vargas", "15.873.204-1", "luis.choque@correo.cl", "Pasaje Ollagüe 455, Calama")
    ana = _cliente("Ana Gutiérrez Soto", "19.654.872-6", "ana.gutierrez@correo.cl", "Av. Balmaceda 3620, Calama")
    jorge = _cliente("Jorge Mamani Cruz", "14.328.765-3", "jorge.mamani@correo.cl", "Calle Vargas 1120, Calama")
    sofia = _cliente("Sofía Pérez Alanoca", "21.034.567-1", "sofia.perez@correo.cl", "Villa Ayquina 87, Calama")
    diego = _cliente("Diego Araya Muñoz", "17.890.123-0", "diego.araya@correo.cl", "Av. O'Higgins 990, Calama")
    marta = _cliente("Marta Huanca Ticona", "13.567.842-2", "marta.huanca@correo.cl", "Calle Abaroa 1500, Calama")

    p1 = _pedido("OA-0007", 1, pedro, "Steelpro Spy", "Negro", "M", "monofocal", ["antiempanante"],
                 empresa="Minera Norte", cuotas=3, boleta="B-20431", estado="por_autorizar")
    p2 = _pedido("OA-0006", 2, camila, "Uvex Pheos", "Gris", "S", "bifocal", ["antirreflejo"],
                 empresa="Minera Norte", cuotas=4, beneficiario="Tomás Flores (hijo)", boleta="B-20428", estado="por_autorizar")
    p3 = _pedido("OA-0005", 2, luis, "Steelpro Spy", "Amarillo", "L", "monofocal", [],
                 empresa="Constructora Altiplano", cuotas=2, boleta="B-20425", estado="por_autorizar")
    p4 = _pedido("OA-0008", 0, ana, "Ray-Ban RB5154", "Carey", "M", "multifocal", ["antirreflejo", "filtro_azul"],
                 estado="recibido")
    p5 = _pedido("OA-0003", 9, jorge, "Uvex Pheos", "Negro", "M", "monofocal", ["antiempanante"],
                 empresa="Minera Norte", cuotas=3, boleta="B-20377", estado="en_laboratorio")
    p6 = _pedido("OA-0004", 6, sofia, "Lumière 220", "Rosa", "S", "monofocal", ["filtro_azul"],
                 estado="listo")
    p7 = _pedido("OA-0002", 10, diego, "Steelpro Spy", "Negro", "XL", "bifocal", [],
                 empresa="Constructora Altiplano", cuotas=6, boleta="B-20366", estado="rechazado")
    p8 = _pedido("OA-0001", 20, marta, "Lumière 220", "Negro", "M", "monofocal", [],
                 estado="retirado")

    # OA-0003: autorizado en el lote L-0002 y en laboratorio
    p5["lote"], p5["respuesta_empresa"] = "L-0002", "autorizado"
    p5["historial"] += [
        {"estado": "lote", "texto": "Agregado al lote L-0002", "fecha": _corta(8, "09:40"), "responsable": vendedora},
        {"estado": "autorizado", "texto": "Minera Norte autorizó el descuento", "fecha": _corta(5, "15:20"), "responsable": vendedora},
        {"estado": "en_laboratorio", "texto": "Enviado a Laboratorio Óptico Antofagasta", "fecha": _corta(5, "16:00"), "responsable": vendedora},
    ]
    p5["orden"] = _orden("OT-0003", 5, "Laboratorio Óptico Antofagasta", vendedora)

    # OA-0004: particular, ya volvió del laboratorio
    p6["historial"] += [
        {"estado": "en_laboratorio", "texto": "Enviado a Taller de la óptica (Calama)", "fecha": _corta(6, "12:10"), "responsable": vendedora},
        {"estado": "listo", "texto": "Lentes listos para retiro", "fecha": _corta(5, "17:45"), "responsable": "Rodrigo Tapia"},
    ]
    p6["orden"] = _orden("OT-0002", 6, "Taller de la óptica (Calama)", "Rodrigo Tapia", [
        {"texto": "Reasignada a Rodrigo Tapia", "fecha": _corta(6, "15:00"), "responsable": vendedora},
        {"texto": "Recibida del laboratorio: lentes listos", "fecha": _corta(5, "17:45"), "responsable": "Rodrigo Tapia"},
    ])

    # OA-0002: la empresa no autorizó (lote L-0001); el cliente debe decidir
    p7["lote"], p7["respuesta_empresa"] = "L-0001", "rechazado"
    p7["historial"] += [
        {"estado": "lote", "texto": "Agregado al lote L-0001", "fecha": _corta(9, "10:05"), "responsable": vendedora},
        {"estado": "rechazado", "texto": "Constructora Altiplano no autorizó el descuento", "fecha": _corta(4, "12:30"), "responsable": vendedora},
    ]

    # OA-0001: particular, retirado
    p8["historial"] += [
        {"estado": "en_laboratorio", "texto": "Enviado a Taller de la óptica (Calama)", "fecha": _corta(20, "12:00"), "responsable": vendedora},
        {"estado": "listo", "texto": "Lentes listos para retiro", "fecha": _corta(19, "18:00"), "responsable": vendedora},
        {"estado": "retirado", "texto": "Retirado por la titular", "fecha": _corta(17, "11:20"), "responsable": vendedora},
    ]
    p8["orden"] = _orden("OT-0001", 20, "Taller de la óptica (Calama)", vendedora)

    lotes = [
        {"numero": "L-0001", "empresa": "Constructora Altiplano", "sindicato": "Sindicato de Trabajadores Constructora Altiplano",
         "pedidos": ["OA-0002"], "estado": "respondido", "creado": _fecha(9), "creado_por": vendedora,
         "enviado": _fecha(8), "enviado_por": gerente, "respondido": _fecha(4)},
        {"numero": "L-0002", "empresa": "Minera Norte", "sindicato": "Sindicato de Trabajadores Minera Norte",
         "pedidos": ["OA-0003"], "estado": "respondido", "creado": _fecha(8), "creado_por": vendedora,
         "enviado": _fecha(7), "enviado_por": gerente, "respondido": _fecha(5)},
    ]

    def receta(dias_emitida, dias_subida, estado):
        emitida = date.today() - timedelta(days=dias_emitida)
        try:
            vence = emitida.replace(year=emitida.year + 1)
        except ValueError:
            vence = emitida.replace(year=emitida.year + 1, day=28)
        return {"archivo": "receta.pdf", "emitida": emitida.strftime("%d/%m/%Y"), "vence": vence.strftime("%d/%m/%Y"),
                "estado": estado, "subida": _fecha(dias_subida), "revisada_por": "", "revisada_el": ""}

    recetas = {
        ana["rut"]: dict(receta(40, 0, "por_revisar"), archivo="receta_ana_gutierrez.jpg"),
        pedro["rut"]: dict(receta(330, 1, "por_revisar"), archivo="receta_dr_vargas.pdf"),
        camila["rut"]: dict(receta(120, 2, "por_revisar"), archivo="receta_tomas.pdf"),
        marta["rut"]: dict(receta(420, 0, "por_revisar"), archivo="receta_marta_2025.jpg"),
        luis["rut"]: dict(receta(200, 2, "revisada"), archivo="receta_luis.png", revisada_por=vendedora, revisada_el=_fecha(2)),
    }
    for pedido, rut in ((p1, pedro["rut"]), (p2, camila["rut"]), (p3, luis["rut"]), (p4, ana["rut"])):
        pedido["receta"] = recetas[rut]["archivo"]

    return {"pedidos": [p4, p1, p2, p3, p6, p5, p7, p8], "recetas": recetas, "lotes": lotes}
