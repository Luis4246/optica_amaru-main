"""Valores fijos del pedido y las funciones que leen las opciones que edita la gerente.

Los cristales, tratamientos y laboratorios están en la base (OpcionLente y
Laboratorio): cristales(), tratamientos() y laboratorios() los devuelven.
La cobertura y el máximo de cuotas vienen del Convenio (los define la
gerente al crearlo).
"""

from datetime import date


def pesos(monto):
    """25000 -> "$25.000" (formato chileno)."""
    return "$" + f"{monto:,}".replace(",", ".")


# Cristales, tratamientos y laboratorios: los edita la gerente (modelos
# OpcionLente y Laboratorio). Estas funciones devuelven los activos con la
# misma forma que tenían las listas fijas, para no cambiar las plantillas.
def _opciones_lente(tipo):
    from .models import OpcionLente          # aquí: models.py importa este archivo
    return [{"valor": o.valor, "nombre": o.nombre, "detalle": o.detalle, "precio": o.precio,
             "precio_clp": pesos(o.precio), "plazo": o.plazo, "dias_plazo": o.dias_plazo}
            for o in OpcionLente.objects.filter(tipo=tipo, activo=True)]


def cristales():
    """[{valor, nombre, detalle, precio, precio_clp, plazo, dias_plazo}] (plazo: RF13)."""
    return _opciones_lente("cristal")


def tratamientos():
    """[{valor, nombre, detalle, precio, precio_clp}]."""
    return _opciones_lente("tratamiento")


def laboratorios():
    """Los nombres de los laboratorios activos (orden de trabajo y garantías)."""
    from .models import Laboratorio
    return list(Laboratorio.objects.filter(activo=True).values_list("nombre", flat=True))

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
