"""Borra las recetas vencidas hace mucho que no están en ningún pedido.

    python manage.py limpiar_recetas_vencidas              # solo muestra cuáles
    python manage.py limpiar_recetas_vencidas --confirmar  # las borra
    python manage.py limpiar_recetas_vencidas --dias 365   # otro plazo

Evaluación 4 (Ley N° 21.719, principio de proporcionalidad, e ISO/IEC 27002
8.10, eliminación de información): una receta es un dato de salud y no se
guarda para siempre. Se borran la receta y su archivo cuando venció hace más
de --dias días (por defecto 730, dos años) y ningún pedido la usa: las de un
pedido se conservan con él. Sin --confirmar no borra nada.
"""

from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db.models import Q
from django.utils import timezone

from apps.pedidos.models import LineaPedido, Pedido
from apps.recetas.models import Receta, un_anio_despues


class Command(BaseCommand):
    help = "Borra las recetas vencidas hace más de --dias días que no están en un pedido."

    def add_arguments(self, parser):
        parser.add_argument("--dias", type=int, default=730, help="Días desde que venció (por defecto 730).")
        parser.add_argument("--confirmar", action="store_true", help="Borrarlas de verdad (sin esto solo se muestran).")

    def handle(self, *args, dias, confirmar, **kwargs):
        limite = timezone.localdate() - timedelta(days=dias)
        en_pedidos = set(Pedido.objects.exclude(receta=None).values_list("receta_id", flat=True))
        en_pedidos |= set(LineaPedido.objects.exclude(receta=None).values_list("receta_id", flat=True))
        # Vencida hace más de "dias": emitida al menos un año antes del límite
        candidatas = Receta.objects.filter(Q(fecha_emision__lte=limite.replace(year=limite.year - 1)) | Q(estado="vencida"))
        viejas = [r for r in candidatas.exclude(pk__in=en_pedidos) if un_anio_despues(r.fecha_emision) <= limite]

        for receta in viejas:
            self.stdout.write(f"{receta.numero} · emitida {receta.fecha_emision:%d/%m/%Y} · {receta.nombre_original}")
        if not confirmar:
            self.stdout.write(self.style.WARNING(f"{len(viejas)} receta(s) se borrarían. Agrega --confirmar para borrarlas."))
            return
        for receta in viejas:
            receta.archivo.delete(save=False)     # el archivo de la carpeta
            receta.delete()
        self.stdout.write(self.style.SUCCESS(f"Se borraron {len(viejas)} receta(s) vencidas hace más de {dias} días."))
