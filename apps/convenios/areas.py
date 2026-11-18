"""
Áreas de un convenio (HU43, RF43).

Un sindicato puede tener varias áreas (por ejemplo: Mantención, Operaciones y
Administración), cada una con su propio descuento (porcentaje o monto fijo) y
su máximo de cuotas. El trabajador elige su área en el resumen del pedido y
se usa ese descuento en vez del general del convenio.

Las áreas se guardan en el modelo AreaConvenio. Las funciones de abajo
reciben y devuelven diccionarios con las claves nombre, tipo_descuento,
valor_descuento y cuotas_maximo, que es lo que usan las plantillas.
"""

from django.db import transaction

from apps.pedidos.opciones import pesos

from .models import AreaConvenio, Convenio

TIPOS = dict(Convenio.TIPOS_DESCUENTO)   # {"porcentaje": "...", "monto": "..."}
CUOTAS_MINIMO, CUOTAS_MAXIMO = 1, 12      # los mismos límites del convenio
CAMPOS = ("nombre", "tipo_descuento", "valor_descuento", "cuotas_maximo")


# =============================================================================
# LEER Y GUARDAR
# =============================================================================
def areas_de(convenio):
    """Las áreas del convenio, en el orden en que la gerente las agregó."""
    if convenio is None or convenio.pk is None:
        return []
    return list(convenio.areas.values(*CAMPOS))


@transaction.atomic
def guardar_areas(convenio, areas):
    """Deja el convenio con exactamente estas áreas (ya validadas)."""
    # ponytail: borra y vuelve a crear. Sirve mientras nada apunte a AreaConvenio
    # (el pedido guarda el nombre del área); si aparece una ForeignKey, actualizar por id.
    convenio.areas.all().delete()
    AreaConvenio.objects.bulk_create(AreaConvenio(convenio=convenio, **area) for area in areas)


def buscar_area(convenio, nombre):
    """El área con ese nombre, o None."""
    return next((area for area in areas_de(convenio) if area["nombre"] == nombre), None)


# =============================================================================
# DESCUENTO DE UN ÁREA (igual que Convenio.cobertura y descuento_texto)
# =============================================================================
def cobertura(area, total):
    """Cuánto paga la empresa de un pedido de "total" pesos con el descuento del área."""
    if area["tipo_descuento"] == "monto":
        return min(area["valor_descuento"], total)
    return total * area["valor_descuento"] // 100


def descuento_texto(area):
    """"60 %" o "$25.000"."""
    if area["tipo_descuento"] == "monto":
        return pesos(area["valor_descuento"])
    return f"{area['valor_descuento']} %"


def con_textos(areas):
    """Agrega "descuento_texto" a cada área (para mostrarlas)."""
    return [{**area, "descuento_texto": descuento_texto(area)} for area in areas]


# =============================================================================
# LEER LAS ÁREAS DEL FORMULARIO DEL CONVENIO
# =============================================================================
def _entero(texto):
    """"30.000" o "30000" -> 30000. None si no es un número."""
    texto = (texto or "").replace(".", "").replace("$", "").strip()
    return int(texto) if texto.isdigit() else None


def leer_del_formulario(post):
    """
    Lee las filas de áreas del formulario (campos area_nombre, area_tipo,
    area_valor y area_cuotas, uno por fila) y las valida.

    Devuelve (areas, errores). Las filas totalmente vacías se ignoran.
    Si hay errores, "areas" trae lo que escribió la gerente para volver a
    mostrarlo tal cual.
    """
    filas = zip(
        post.getlist("area_nombre"), post.getlist("area_tipo"),
        post.getlist("area_valor"), post.getlist("area_cuotas"),
    )
    areas, errores, nombres = [], [], set()

    for numero, (nombre, tipo, valor, cuotas) in enumerate(filas, start=1):
        nombre = " ".join(nombre.split())          # sin espacios de más
        if not nombre and not valor.strip() and not cuotas.strip():
            continue                               # fila vacía: se ignora

        etiqueta = f"Área {numero}" + (f" ({nombre})" if nombre else "")
        valor_numero, cuotas_numero = _entero(valor), _entero(cuotas)

        if not nombre:
            errores.append(f"{etiqueta}: escribe el nombre del área.")
        elif nombre.lower() in nombres:
            errores.append(f"{etiqueta}: ya hay otra área con ese nombre.")
        nombres.add(nombre.lower())

        if tipo not in TIPOS:
            errores.append(f"{etiqueta}: elige el tipo de descuento.")
        if valor_numero is None:
            errores.append(f"{etiqueta}: escribe el descuento con números.")
        elif tipo == "porcentaje" and valor_numero > 100:
            errores.append(f"{etiqueta}: el porcentaje no puede ser mayor que 100.")
        if cuotas_numero is None or not CUOTAS_MINIMO <= cuotas_numero <= CUOTAS_MAXIMO:
            errores.append(f"{etiqueta}: las cuotas van de {CUOTAS_MINIMO} a {CUOTAS_MAXIMO}.")

        areas.append({
            "nombre": nombre,
            "tipo_descuento": tipo if tipo in TIPOS else "porcentaje",
            "valor_descuento": valor_numero if valor_numero is not None else valor,
            "cuotas_maximo": cuotas_numero if cuotas_numero is not None else cuotas,
        })

    return areas, errores
