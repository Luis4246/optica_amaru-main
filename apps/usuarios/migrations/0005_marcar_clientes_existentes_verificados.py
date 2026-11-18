"""Marca como verificados a los clientes que ya existían antes de la 0004.

La verificación del correo (0004) agregó correo_verificado_en vacío a todas
las cuentas. Sin esto, los clientes creados antes no podrían ingresar si su
correo no recibe el código (por ejemplo, cuentas de prueba). Solo afecta a
los clientes que ya estaban en la base de datos al migrar; los nuevos sí
verifican su correo.
"""

from django.db import migrations
from django.utils import timezone


def marcar_verificados(apps, schema_editor):
    Usuario = apps.get_model("usuarios", "Usuario")
    Usuario.objects.filter(rol="cliente", correo_verificado_en__isnull=True).update(
        correo_verificado_en=timezone.now()
    )


class Migration(migrations.Migration):

    dependencies = [
        ("usuarios", "0004_usuario_correo_verificado_en_codigoverificacion"),
    ]

    operations = [
        # Al deshacer la migración no se borra nada (noop)
        migrations.RunPython(marcar_verificados, migrations.RunPython.noop),
    ]
