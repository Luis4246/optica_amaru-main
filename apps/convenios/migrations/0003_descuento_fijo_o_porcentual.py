"""El descuento del convenio puede ser un porcentaje o un monto fijo.

porcentaje_cobertura se RENOMBRA a valor_descuento (no se borra): los
convenios que ya existen conservan su porcentaje y quedan con
tipo_descuento = "porcentaje".
"""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("convenios", "0002_descuento_del_convenio"),
    ]

    operations = [
        migrations.RenameField(
            model_name="convenio",
            old_name="porcentaje_cobertura",
            new_name="valor_descuento",
        ),
        migrations.AlterField(
            model_name="convenio",
            name="valor_descuento",
            field=models.PositiveIntegerField(
                default=50,
                help_text="Si es porcentaje, de 0 a 100. Si es monto fijo, en pesos (ej.: 30000).",
                verbose_name="valor del descuento",
            ),
        ),
        migrations.AddField(
            model_name="convenio",
            name="tipo_descuento",
            field=models.CharField(
                choices=[("porcentaje", "Porcentaje del total"), ("monto", "Monto fijo en pesos")],
                default="porcentaje",
                max_length=10,
                verbose_name="tipo de descuento",
            ),
        ),
    ]
