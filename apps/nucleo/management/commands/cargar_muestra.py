"""Carga los datos de muestra sin borrar ni sobrescribir datos existentes."""

import json
from datetime import datetime, timezone
from pathlib import Path

from django.apps import apps
from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError, transaction


class Command(BaseCommand):
    help = "Agregar datos ficticios con nuevos IDs; por defecto solo simula la carga."

    def add_arguments(self, parser):
        parser.add_argument("--aplicar", action="store_true")

    def handle(self, *args, **options):
        ruta = Path(__file__).resolve().parents[2] / "datos" / "muestra.json"
        filas = json.loads(ruta.read_text(encoding="utf-8"))
        modelos = {modelo._meta.db_table: modelo for modelo in apps.get_models()}
        equivalencias = {}
        try:
            with transaction.atomic():
                for fila in filas:
                    modelo = modelos[fila["tabla"]]
                    valores = dict(fila["campos"])
                    anterior = valores.pop("id")
                    for campo in modelo._meta.concrete_fields:
                        if campo.primary_key or campo.attname not in valores:
                            continue
                        valor = valores[campo.attname]
                        if valor is None and not campo.null:
                            del valores[campo.attname]
                            continue
                        if campo.is_relation and valor is not None:
                            clave = (campo.related_model._meta.db_table, valor)
                            valores[campo.attname] = equivalencias[clave]
                        elif valor is not None:
                            valores[campo.attname] = campo.to_python(valor)
                            fecha = valores[campo.attname]
                            if isinstance(fecha, datetime) and fecha.tzinfo is None:
                                valores[campo.attname] = fecha.replace(tzinfo=timezone.utc)
                    # bulk_create evita normalizar RUT ficticios y respeta los datos
                    # históricos sin ejecutar lógica de save() que cambia estados.
                    objeto = modelo(**valores)
                    modelo.objects.bulk_create([objeto])
                    equivalencias[(fila["tabla"], anterior)] = objeto.pk
                if not options["aplicar"]:
                    transaction.set_rollback(True)
        except IntegrityError as error:
            raise CommandError(
                "Carga cancelada: hay datos únicos repetidos o una restricción incumplida. "
                "No se guardó ninguna fila. No vuelvas a importar el SQL original."
            ) from error
        accion = "Agregadas" if options["aplicar"] else "Simuladas (sin guardar)"
        self.stdout.write(self.style.SUCCESS(f"{accion}: {len(filas)} filas."))
        self.stdout.write("Las cuentas ficticias no tienen contraseña utilizable. Tu cuenta actual se conserva.")
        self.stdout.write("Esta carga conserva cuentas existentes; no importar el SQL destructivo sobre la instancia.")
