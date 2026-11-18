"""Datos de MUESTRA para probar la app con las cuentas del script de datos ficticios.

    python manage.py reiniciar_datos_temporales

Deja pedidos, lotes, una garantía y una cita de las cuentas de prueba
(33.333.333-3, 44.444.444-4, 55.555.555-5, 77.777.777-7 y la invitada
18.765.432-7), en todos los estados y repartidos en varios meses.

Calzan con el script .sql de datos ficticios: mismos RUT, nombres, correos
(alias de la cuenta de pruebas, para que ningún aviso salga a terceros),
convenios, áreas y recetas (receta_id). Si cambia el script, cambiar aquí.

Las pruebas NO usan estos datos: usan temporal.datos_de_ejemplo().
PENDIENTE: borrar junto con temporal.py cuando exista el modelo Pedido.
"""

from datetime import date, timedelta

from . import opciones

TRABAJADOR = "Trabajador Prueba"        # cuenta 22.222.222-2
GERENTE = "Gerente Prueba"              # cuenta 11.111.111-1
TALLER = "Taller de la óptica (Calama)"
LABORATORIO = "Laboratorio Óptico Antofagasta"

# Armazones del catálogo del script (modelo: precio)
ARMAZONES = {"Andes": 32990, "Atacama": 28990, "Pacífico": 45990, "Austral": 39990}

# Recetas del script: (id, nombre del archivo)
RECETA_PARTICULAR = (1, "receta_prueba_hu05.pdf")
RECETA_EMPRESA = (2, "receta_dra_morales.pdf")
RECETA_CONVENIO = (3, "receta_dr_vargas.pdf")
RECETA_CARGA_EMPRESA = (4, "receta_carla_vega.pdf")
RECETA_INVITADA = (7, "receta_rosa_mamani.pdf")
RECETA_AREAS = (8, "receta_cliente_areas.pdf")


def _dia(dias_atras):
    return date.today() - timedelta(days=dias_atras)


def _fecha(dias_atras):
    return _dia(dias_atras).strftime("%d/%m/%Y")


def _corta(dias_atras, hora):
    return _dia(dias_atras).strftime("%d/%m") + f" · {hora}"


def _cliente(nombre, rut, alias, domicilio, telefono):
    return {"nombre": nombre, "rut": rut, "correo": f"prueba.amaru+{alias}@gmail.com",
            "domicilio": domicilio, "telefono": telefono}


def _pedido(numero, dias, cliente, armazon, color, talla, cristal, tratamientos=(), receta=None,
            estado="recibido", empresa="", descuento=None, area="", cuotas=0, **extra):
    """
    Un pedido con los mismos datos que guarda views.datos_pedido_nuevo.
    descuento: ("porcentaje", 50) o ("monto", 30000) del convenio o del área.
    """
    cristal = opciones.buscar(opciones.CRISTALES, cristal)
    lineas = [(f"Armazón {armazon} · {color} · {talla}", ARMAZONES[armazon]),
              (f"Cristales {cristal['nombre'].lower()}", cristal["precio"])]
    for valor in tratamientos:
        tratamiento = opciones.buscar(opciones.TRATAMIENTOS, valor)
        lineas.append((tratamiento["nombre"], tratamiento["precio"]))
    total = sum(monto for _, monto in lineas)

    cubre, descuento_texto = 0, ""
    if descuento:
        tipo, valor = descuento
        cubre = total * valor // 100 if tipo == "porcentaje" else min(valor, total)
        descuento_texto = f"{valor} %" if tipo == "porcentaje" else opciones.pesos(valor)
        if area:
            descuento_texto = f"{area} · {descuento_texto}"
    paga = total - cubre
    receta_id, receta_nombre = receta or (None, "")
    return {
        "numero": numero,
        "fecha": _fecha(dias),
        "cliente": cliente,
        "beneficiario": f"{cliente['nombre']} (titular)",
        "estado": estado,
        "descripcion": f"{armazon} · {color} · {talla} · Cristales {cristal['nombre'].lower()}",
        "con_convenio": bool(empresa),
        "empresa": empresa,
        "sindicato": f"Sindicato de Trabajadores {empresa}" if empresa else "",
        "area": area,
        "plazo": cristal["plazo"],
        "lineas": [(texto, opciones.pesos(monto)) for texto, monto in lineas],
        "total_clp": opciones.pesos(total),
        "descuento_texto": descuento_texto,
        "cubre": cubre,
        "cubre_clp": opciones.pesos(cubre),
        "paga_clp": opciones.pesos(paga),
        "cuotas": cuotas,
        "valor_cuota_clp": opciones.pesos(-(-paga // cuotas)) if cuotas else "",
        "mes_inicio": opciones.meses_inicio(1)[0] if cuotas else "",
        "metodo_firma": "Firma dibujada",
        "firma_archivo": "",
        "receta": receta_nombre,
        "receta_id": receta_id,
        "historial": [
            {"estado": "recibido", "texto": "Pedido recibido desde la app", "fecha": _corta(dias, "10:12"), "responsable": cliente["nombre"]},
            {"estado": "firmado", "texto": "Presupuesto aceptado con firma dibujada", "fecha": _corta(dias, "10:15"), "responsable": cliente["nombre"]},
        ],
        "orden": None,
        "lote": "",
        "respuesta_empresa": "",
        "boleta": "",
        "notas": "",
        **extra,
    }


def _paso(pedido, dias, hora, estado, texto, responsable=TRABAJADOR):
    pedido["historial"].append({"estado": estado, "texto": texto, "fecha": _corta(dias, hora), "responsable": responsable})


def _mitades(pedido):
    """(seña, saldo) del pago 50/50, como texto."""
    total = opciones.pesos_a_numero(pedido["paga_clp"])
    adelanto = -(-total * opciones.PORCENTAJE_ADELANTO // 100)
    return opciones.pesos(adelanto), opciones.pesos(total - adelanto)


def _sena(pedido, dias, medio="Transferencia"):
    """La óptica registró la seña del 50 %."""
    pedido["pago"] = {"adelanto_pagado": f"{_corta(dias, '11:05')} · {medio}", "saldo_pagado": ""}
    _paso(pedido, dias, "11:05", "pago_adelanto", f"Seña de {_mitades(pedido)[0]} recibida ({medio.lower()})")


def _lote(pedido, numero, dias_armado, dias_respuesta, respuesta):
    """La empresa respondió el lote: "autorizado" o "rechazado"."""
    empresa = pedido["empresa"]
    pedido.update(lote=numero, folio=f"{numero}/01", respuesta_empresa=respuesta)
    _paso(pedido, dias_armado, "09:40", "lote", f"Agregado al lote {numero}")
    texto = "autorizó" if respuesta == "autorizado" else "no autorizó"
    _paso(pedido, dias_respuesta, "15:20", respuesta, f"{empresa} {texto} el descuento")
    return {"numero": numero, "empresa": empresa, "sindicato": pedido["sindicato"], "pedidos": [pedido["numero"]],
            "estado": "respondido", "creado": _fecha(dias_armado), "creado_por": TRABAJADOR,
            "enviado": _fecha(dias_armado), "enviado_por": GERENTE, "respondido": _fecha(dias_respuesta)}


def _laboratorio(pedido, orden, dias, laboratorio=TALLER):
    _paso(pedido, dias, "11:30", "en_laboratorio", f"Enviado a {laboratorio}")
    pedido["orden"] = {
        "numero": orden, "laboratorio": laboratorio, "responsable": TRABAJADOR, "observaciones": "", "creada": _fecha(dias),
        "historial": [{"texto": f"Orden creada · {laboratorio}", "fecha": _corta(dias, "11:30"), "responsable": TRABAJADOR}],
    }


def _listo(pedido, dias):
    _paso(pedido, dias, "17:45", "listo", "Lentes listos para retiro")
    pedido["orden"]["historial"].append(
        {"texto": "Recibida del laboratorio: lentes listos", "fecha": _corta(dias, "17:45"), "responsable": TRABAJADOR})


def _retirado(pedido, dias, tercero=None):
    """Retiro con conformidad. tercero: (nombre, rut, relación) si no retiró el titular."""
    if pedido.get("pago"):
        pedido["pago"]["saldo_pagado"] = f"{_corta(dias, '11:15')} · Efectivo"
        _paso(pedido, dias, "11:15", "pago_saldo", f"Saldo de {_mitades(pedido)[1]} recibido (efectivo)")
    nombre, rut, relacion = tercero or (pedido["cliente"]["nombre"], pedido["cliente"]["rut"], "")
    pedido["retiro"] = {"quien": "tercero" if tercero else "titular", "nombre": nombre, "rut": rut, "relacion": relacion,
                        "metodo": "firma dibujada", "fecha": _corta(dias, "11:20"), "responsable": TRABAJADOR}
    quien = f"{nombre} ({relacion.lower()} del titular)" if tercero else "el titular"
    _paso(pedido, dias, "11:20", "retirado", f"Retirado por {quien} · conformidad con firma dibujada")


def _completo(pedido, orden, dias, **retiro):
    """Pedido antiguo ya retirado (para el informe anual): laboratorio, listo y retiro."""
    if not pedido["con_convenio"]:
        _sena(pedido, dias)
    _laboratorio(pedido, orden, dias - 1)
    _listo(pedido, dias - 3)
    _retirado(pedido, dias - 5, **retiro)


def datos_de_muestra():
    particular = _cliente("Cliente Particular", "33.333.333-3", "particular", "Calle Ficticia 103", "900000003")
    empresa = _cliente("Cliente Empresa", "44.444.444-4", "empresa", "Calle Ficticia 104", "900000004")
    convenio = _cliente("Cliente Convenio", "55.555.555-5", "convenio", "Calle Ficticia 105", "900000005")
    areas = _cliente("Cliente Áreas", "77.777.777-7", "areas", "Calle Ficticia 107", "900000007")
    invitada = _cliente("Rosa Mamani Quispe", "18.765.432-7", "invitada", "", "+56912345678")

    # Convenios del script: 1 "Empresa Vigente" (50 %, 6 cuotas) y 3 "Minera Ejemplo" con áreas
    vigente = {"empresa": "Empresa Vigente", "descuento": ("porcentaje", 50), "receta": RECETA_CONVENIO}
    minera = {"empresa": "Minera Ejemplo", "receta": RECETA_AREAS}

    # ---- Pedidos antiguos ya retirados: dan datos al informe anual de gerencia ----
    p1 = _pedido("OA-0001", 270, particular, "Andes", "Negro", "M", "monofocal", receta=RECETA_PARTICULAR, estado="retirado")
    _completo(p1, "OT-0001", 270)

    p2 = _pedido("OA-0002", 200, areas, "Atacama", "Negro", "M", "monofocal", ["antiempanante"], estado="retirado",
                 descuento=("monto", 40000), area="Planta", cuotas=4, **minera)
    lote1 = _lote(p2, "L-0001", 199, 196, "autorizado")
    _completo(p2, "OT-0002", 195)

    p3 = _pedido("OA-0003", 150, convenio, "Andes", "Gris", "M", "bifocal", estado="retirado", cuotas=3, **vigente)
    lote2 = _lote(p3, "L-0002", 149, 146, "autorizado")
    _completo(p3, "OT-0003", 145)

    p4 = _pedido("OA-0004", 95, particular, "Austral", "Negro", "M", "bifocal", ["antirreflejo"],
                 receta=RECETA_PARTICULAR, estado="retirado")
    _completo(p4, "OT-0004", 95, tercero=("Marcela Díaz Rojas", "12.345.678-5", "Familiar"))

    # ---- 33.333.333-3 (particular): retirado, listo, en laboratorio y recibido ----
    # Retirado hace poco: sirve para "Pedir garantía" (tiene el reclamo G-0001)
    p5 = _pedido("OA-0005", 40, particular, "Pacífico", "Negro", "M", "multifocal", ["antirreflejo"],
                 receta=RECETA_PARTICULAR, estado="retirado")
    _completo(p5, "OT-0005", 40)

    # Listo para retiro, con el saldo por cobrar: retiro del titular, de un tercero, código y QR
    p8 = _pedido("OA-0008", 8, particular, "Austral", "Negro", "M", "monofocal", ["filtro_azul"],
                 receta=RECETA_PARTICULAR, estado="listo")
    _sena(p8, 8)
    _laboratorio(p8, "OT-0007", 7)
    _listo(p8, 2)

    # En laboratorio: "Pedido en curso" del Inicio
    p9 = _pedido("OA-0009", 4, particular, "Andes", "Negro", "L", "bifocal",
                 receta=RECETA_PARTICULAR, estado="en_laboratorio")
    _sena(p9, 4, "Tarjeta")
    _laboratorio(p9, "OT-0008", 3, LABORATORIO)

    # Recibido hoy con la seña pendiente: Pagos
    p13 = _pedido("OA-0013", 0, particular, "Pacífico", "Negro", "M", "monofocal", ["antirreflejo", "filtro_azul"],
                  receta=RECETA_PARTICULAR)

    # ---- 55.555.555-5 (convenio): rechazado (decide el cliente, HU11) y por autorizar ----
    p6 = _pedido("OA-0006", 12, convenio, "Atacama", "Negro", "M", "monofocal", estado="rechazado", cuotas=6, **vigente)
    lote3 = _lote(p6, "L-0003", 11, 4, "rechazado")
    p11 = _pedido("OA-0011", 2, convenio, "Andes", "Negro", "M", "monofocal", ["antiempanante"],
                  estado="por_autorizar", cuotas=3, **vigente)

    # ---- 77.777.777-7 (convenio con áreas): por autorizar con el descuento de su área ----
    p12 = _pedido("OA-0012", 1, areas, "Andes", "Negro", "L", "bifocal", estado="por_autorizar",
                  descuento=("porcentaje", 70), area="Operaciones mina", cuotas=6, **minera)

    # ---- La invitada (sin cuenta): "Revisar estado del pedido" con OA-0007 y su RUT ----
    p7 = _pedido("OA-0007", 6, invitada, "Austral", "Negro", "M", "monofocal", receta=RECETA_INVITADA,
                 estado="en_laboratorio", invitado=True, invitado_id=1, aviso_datos={"version": "1", "fecha": _fecha(6)})
    _sena(p7, 5)
    _laboratorio(p7, "OT-0006", 5)

    p10 = _pedido_grupal("OA-0010", 3, empresa)

    garantia = {
        "numero": "G-0001", "fecha": _fecha(3), "pedido": p5["numero"], "descripcion_pedido": p5["descripcion"],
        "cliente": {campo: particular[campo] for campo in ("nombre", "rut", "correo", "telefono")},
        "motivo": "Cristal rayado o dañado", "detalle": "El cristal derecho apareció rayado sin haberlo golpeado.",
        "foto": "", "estado": "en_revision", "laboratorio": "", "accion": "", "respuesta": "",
        "historial": [
            {"estado": "recibida", "texto": "Reclamo recibido desde la app: cristal rayado o dañado",
             "fecha": _corta(3, "16:20"), "responsable": particular["nombre"]},
            {"estado": "en_revision", "texto": "La óptica está revisando el reclamo",
             "fecha": _corta(2, "10:30"), "responsable": TRABAJADOR},
        ],
    }

    # Cita para mañana: sale el recordatorio en Notificaciones
    cita = {
        "numero": "C-0001", "dia": _dia(-1).isoformat(), "hora": "10:00",
        "cliente": {campo: particular[campo] for campo in ("nombre", "rut", "correo", "telefono")},
        "para": particular["nombre"], "motivo": "Examen visual (receta nueva)", "estado": "agendada",
        "creada": _corta(1, "12:00"),
    }

    return {
        # Del más nuevo al más antiguo, como los guarda temporal.agregar_pedido
        "pedidos": [p13, p12, p11, p10, p9, p8, p7, p6, p5, p4, p3, p2, p1],
        "recetas": {},                    # las recetas ya están en la base de datos (receta_id)
        "lotes": [lote3, lote2, lote1],
        "garantias": [garantia],
        "citas": [cita],
    }


def _pedido_grupal(numero, dias, encargado):
    """44.444.444-4 (empresa sin convenio): pedido grupal con la seña pendiente (views_empresa)."""
    filas = [
        # nombre, RUT, armazón, detalle, cristal, receta
        (encargado["nombre"], encargado["rut"], "Andes", "Negro · talla M", "monofocal", RECETA_EMPRESA),
        ("Carla Vega Muñoz", "18.222.222-4", "Atacama", "Negro · talla M", "monofocal", RECETA_CARGA_EMPRESA),
        ("Héctor Ramos Cortés", "15.111.111-6", "Atacama", "Negro · talla L", "", None),
    ]
    trabajadores = []
    for nombre, rut, armazon, detalle, cristal, receta in filas:
        monto = ARMAZONES[armazon]
        if cristal:
            opcion = opciones.buscar(opciones.CRISTALES, cristal)
            monto += opcion["precio"]
            detalle += f" · cristal {opcion['nombre'].lower()}"
        else:
            detalle += " · sin graduación"
        receta_id, receta_nombre = receta or (None, "")
        trabajadores.append({"nombre": nombre, "rut": rut, "detalle": f"{armazon} · {detalle}", "graduacion": bool(cristal),
                             "receta": receta_nombre, "receta_id": receta_id, "monto": monto, "monto_clp": opciones.pesos(monto)})

    total = sum(t["monto"] for t in trabajadores)
    neto = round(total / 1.19)
    razon_social = "Constructora Ejemplo SpA"
    nombre = encargado["nombre"]
    return {
        "numero": numero,
        "fecha": _fecha(dias),
        "cliente": encargado,
        "beneficiario": f"{len(trabajadores)} trabajadores de {razon_social}",
        "estado": "recibido",
        "descripcion": f"Pedido grupal · {len(trabajadores)} lentes",
        "con_convenio": False,
        "empresa": razon_social,
        "sindicato": "",
        "plazo": "1 día hábil",
        "lineas": [(f"{t['nombre']} · {t['detalle']}", t["monto_clp"]) for t in trabajadores],
        "total_clp": opciones.pesos(total),
        "descuento_texto": "",
        "cubre": 0,
        "cubre_clp": "$0",
        "paga_clp": opciones.pesos(total),
        "cuotas": 0,
        "valor_cuota_clp": "",
        "mes_inicio": "",
        "metodo_firma": "Aceptado por el encargado de la empresa",
        "firma_archivo": "",
        "receta": "",
        "receta_id": None,
        "grupal": True,
        "trabajadores": trabajadores,
        # Los mismos datos de DatosEmpresa del script
        "factura": {"rut": "76.123.456-0", "razon_social": razon_social, "giro": "Construcción de obras civiles",
                    "direccion": "Av. Ficticia 2040, Calama", "cargo": "Encargada de prevención de riesgos",
                    "encargado": nombre, "correo": encargado["correo"],
                    "neto_clp": opciones.pesos(neto), "iva_clp": opciones.pesos(total - neto)},
        "historial": [
            {"estado": "recibido", "texto": "Pedido grupal recibido desde la app", "fecha": _corta(dias, "09:30"), "responsable": nombre},
            {"estado": "firmado", "texto": f"Presupuesto aceptado por {nombre} ({razon_social})", "fecha": _corta(dias, "09:35"), "responsable": nombre},
        ],
        "orden": None,
        "lote": "",
        "respuesta_empresa": "",
        "boleta": "",
        "notas": "",
    }
