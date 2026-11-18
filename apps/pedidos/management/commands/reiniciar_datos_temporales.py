"""python manage.py reiniciar_datos_temporales

Deja los pedidos, lotes, garantías y citas TEMPORALES con los datos de
muestra de las cuentas de prueba (apps/pedidos/datos_muestra.py). Sirve
después de importar el script de datos ficticios y antes de mostrar la app.
PENDIENTE: borrar junto con temporal.py.
"""

from django.core.management.base import BaseCommand

from apps.pedidos import temporal


class Command(BaseCommand):
    help = "Deja los datos temporales con la muestra de las cuentas de prueba."

    def handle(self, *args, **opciones):
        temporal.reiniciar()
        self.stdout.write(self.style.SUCCESS(f"Datos de muestra listos en {temporal.ruta_archivo()}"))
