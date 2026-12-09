"""Los banners que ya estaban subidos pasan a "Mostrar la imagen completa".

La migración 0005 les puso "llenar" (recortar), que corta el texto de los
afiches; desde la 0006 lo normal es "completa", con el fondo difuminado.
Si alguno se ve mejor recortado, la gerente lo cambia en Editar.
"""

from django.db import migrations


def mostrar_completos(apps, schema_editor):
    Banner = apps.get_model("catalogo", "Banner")
    Banner.objects.filter(ajuste="llenar").update(ajuste="completa")


class Migration(migrations.Migration):

    dependencies = [
        ("catalogo", "0006_banner_completa_por_defecto"),
    ]

    operations = [
        migrations.RunPython(mostrar_completos, migrations.RunPython.noop),
    ]
