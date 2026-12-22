"""Poblamiento masivo de recetas para las pruebas de rendimiento (Evaluación 4).

Script generado con IA (Claude) y revisado por el equipo.

    python -m apps.recetas.evaluacion4.poblar 300 3000    # 300 clientes y 3.000 recetas
    python -m apps.recetas.evaluacion4.poblar borrar      # quita todo lo que creó

Las recetas apuntan a un PDF de muestra que ya está en multimedia/recetas/
(no se copia un archivo por receta) y se reparten entre los tres estados y
los últimos 18 meses. No se ejecuta sobre la base del equipo (optica_amaru).
"""

import os
import random
import sys
import time
from datetime import timedelta

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "configuracion.settings")
import django  # noqa: E402

django.setup()

from django.conf import settings  # noqa: E402
from django.contrib.auth import get_user_model  # noqa: E402
from django.contrib.auth.hashers import make_password  # noqa: E402
from django.db import transaction  # noqa: E402
from django.utils import timezone  # noqa: E402

from apps.recetas.models import Receta  # noqa: E402

DOMINIO = "@poblado.ev4"                       # así se reconocen los clientes creados aquí
ARCHIVO = "recetas/13b0dbd280904d558e10388feb543c0e.pdf"
NOMBRES = ["Ana", "Luis", "Camila", "Jorge", "Valentina", "Pedro", "Francisca", "Diego", "Rosa", "Tomás"]
APELLIDOS = ["Rojas", "Muñoz", "Soto", "Contreras", "Silva", "Mamani", "Flores", "Vega", "Pinto", "Araya"]


def rut_con_dv(numero):
    """RUT chileno con su dígito verificador (módulo 11): 30.000.001-K."""
    suma, factor = 0, 2
    for digito in reversed(str(numero)):
        suma += int(digito) * factor
        factor = 2 if factor == 7 else factor + 1
    dv = {10: "K", 11: "0"}.get(11 - suma % 11, str(11 - suma % 11))
    return f"{numero:,}".replace(",", ".") + f"-{dv}"


def poblar(clientes, recetas):
    Usuario = get_user_model()
    hoy = timezone.localdate()
    clave = make_password(None)                # sin contraseña usable: nadie entra con estas cuentas
    with transaction.atomic():
        nuevos = Usuario.objects.bulk_create([
            Usuario(username=rut_con_dv(30_000_000 + i), email=f"cliente{i}{DOMINIO}", password=clave,
                    first_name=random.choice(NOMBRES), last_name=random.choice(APELLIDOS),
                    rol="cliente", tipo_cliente="particular")
            for i in range(1, clientes + 1)
        ], batch_size=500)
        nuevos = list(Usuario.objects.filter(email__endswith=DOMINIO))
        trabajador = Usuario.objects.filter(rol="trabajador").first()
        lote = []
        for _ in range(recetas):
            emitida = hoy - timedelta(days=random.randint(0, 540))
            vencida = (hoy - emitida).days > 365
            estado = random.choices(["por_revisar", "revisada", "vencida"], [5, 4, 1])[0]
            if vencida and estado == "revisada":
                estado = "vencida"
            revisada = estado != "por_revisar"
            lote.append(Receta(titular=random.choice(nuevos), archivo=ARCHIVO, nombre_original="receta.pdf",
                               fecha_emision=emitida, estado=estado,
                               revisada_por=trabajador if revisada else None,
                               revisada_en=timezone.now() if revisada else None))
        Receta.objects.bulk_create(lote, batch_size=500)     # bulk_create no llama a save(): el estado va listo
    return len(nuevos)


def borrar():
    clientes = get_user_model().objects.filter(email__endswith=DOMINIO)
    with transaction.atomic():
        # Primero las recetas: al borrar el cliente, Django dejaría titular en NULL antes de
        # borrarlas y MariaDB rechaza eso por la restricción receta_de_titular_o_invitado
        recetas, _ = Receta.objects.filter(titular__in=clientes).delete()
        clientes.delete()
    return recetas


if __name__ == "__main__":
    if settings.DATABASES["default"]["NAME"] == "optica_amaru":
        sys.exit("No se puebla la base del equipo: usa BD_NOMBRE=optica_amaru_ev4.")
    inicio = time.perf_counter()
    if sys.argv[1:] == ["borrar"]:
        print(f"Recetas borradas: {borrar()}")
    else:
        clientes, recetas = int(sys.argv[1]), int(sys.argv[2])
        creados = poblar(clientes, recetas)
        print(f"Clientes creados: {creados} · recetas creadas: {recetas}")
        print(f"Recetas en la base: {Receta.objects.count()} "
              f"(por revisar: {Receta.objects.filter(estado='por_revisar').count()})")
    print(f"Tiempo: {time.perf_counter() - inicio:.1f} s")
