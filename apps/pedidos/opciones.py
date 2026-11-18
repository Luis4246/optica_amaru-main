"""Opciones del pedido mientras no existen sus modelos.

TEMPORAL (frontend): tipos de cristal, tratamientos, cobertura y cuotas
escritos aquí para que las pantallas funcionen.
PENDIENTE (backend · Jorge): modelos TipoCristal y Tratamiento (Evaluación 2).
La cobertura y el máximo de cuotas ya vienen del Convenio (los define la
gerente al crearlo); los de abajo solo los usan los datos de ejemplo.
"""

from datetime import date


def pesos(monto):
    """25000 -> "$25.000" (formato chileno)."""
    return "$" + f"{monto:,}".replace(",", ".")


# plazo: tiempo de entrega según el tipo de cristal (RF13)
CRISTALES = [
    {"valor": "monofocal", "nombre": "Monofocal", "detalle": "Una sola graduación", "precio": 29990, "plazo": "1 día hábil"},
    {"valor": "bifocal", "nombre": "Bifocal", "detalle": "Lejos y cerca, con línea", "precio": 49990, "plazo": "3 días hábiles"},
    {"valor": "multifocal", "nombre": "Multifocal", "detalle": "Todas las distancias, sin línea", "precio": 89990, "plazo": "7 a 10 días hábiles"},
]

TRATAMIENTOS = [
    {"valor": "antirreflejo", "nombre": "Antirreflejo", "detalle": "Menos brillo y reflejos", "precio": 14990},
    {"valor": "antiempanante", "nombre": "Antiempañante", "detalle": "Para trabajo con cambios de temperatura", "precio": 9990},
    {"valor": "filtro_azul", "nombre": "Filtro de luz azul", "detalle": "Para pantallas", "precio": 12990},
    {"valor": "fotocromatico", "nombre": "Fotocromático", "detalle": "Se oscurece con el sol", "precio": 24990},
]

for _opcion in CRISTALES + TRATAMIENTOS:
    _opcion["precio_clp"] = pesos(_opcion["precio"])

PARENTESCOS = [
    ("hijo", "Hijo o hija"),
    ("conyuge", "Cónyuge o pareja"),
    ("padre", "Padre o madre"),
    ("otro", "Otra persona"),
]

# =============================================================================
# PAGO 50 % / 50 % (particular y empresa sin convenio)
# Entrevista con la clienta, 12-11-2026: el cliente paga la mitad por
# adelantado (seña) y la otra mitad al retirar sus lentes.
# Las cuentas para transferir las administra la gerente en "Cuentas para
# transferencias" (modelo DatosTransferencia, apps/pagos).
# =============================================================================
PORCENTAJE_ADELANTO = 50
DIAS_HABILES_SENA = 5          # plazo para pagar la seña; si no, el pedido no se inicia

# Comprobante de transferencia que sube el cliente
EXTENSIONES_COMPROBANTE = ["jpg", "jpeg", "png", "pdf"]
TAMANO_COMPROBANTE_MB = 5

# Cómo pagó el cliente (lo elige el personal al registrar el pago)
MEDIOS_PAGO = ["Transferencia", "Efectivo", "Tarjeta"]


def pesos_a_numero(texto):
    """"$25.000" -> 25000."""
    return int(str(texto).replace("$", "").replace(".", "").strip() or 0)


# Cobertura y cuotas de los pedidos de ejemplo (temporal.py)
PORCENTAJE_COBERTURA = 50
CUOTAS_MAXIMO = 6

MESES = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio",
         "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre"]


def meses_inicio(cantidad=3):
    """Los próximos meses para el primer descuento. Ej.: ["Diciembre 2026", ...]."""
    hoy = date.today()
    lista = []
    for salto in range(1, cantidad + 1):
        mes = (hoy.month - 1 + salto) % 12
        anio = hoy.year + (hoy.month - 1 + salto) // 12
        lista.append(f"{MESES[mes]} {anio}")
    return lista


def buscar(lista, valor):
    """Devuelve la opción con ese valor, o None."""
    return next((opcion for opcion in lista if opcion["valor"] == valor), None)
