"""Traslado único y conservador del JSON anterior. No ejecuta SQL de muestra."""
import hashlib
import json
import re
from datetime import date, datetime
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Max
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from apps.convenios.models import Convenio
from apps.recetas.models import Receta
from apps.usuarios.validadores import formatear_rut
from apps.pedidos.models import (
    ContadorPedido, HistorialPedido, ImportacionTemporal, LineaPedido,
    Lote, OrdenTrabajo, Pago, Pedido,
)


def numero(texto, prefijo):
    coincidencia = re.fullmatch(rf"{prefijo}-(\d+)", texto)
    if not coincidencia or int(coincidencia[1]) < 1:
        raise CommandError(f"Número anterior no válido: {texto}")
    return int(coincidencia[1])


def pesos(valor):
    if isinstance(valor, int) and not isinstance(valor, bool) and valor >= 0:
        return valor
    if not re.fullmatch(r"\$?\d[\d.]*", str(valor)):
        raise CommandError("Monto anterior no reconocido; no se importó nada.")
    return int(str(valor).replace("$", "").replace(".", ""))


def momento(texto, referencia=None):
    if not texto:
        return referencia
    valor = parse_datetime(texto)
    if valor is None:
        if re.fullmatch(r"\d{2}/\d{2} · \d{2}:\d{2}", texto) and referencia:
            valor = datetime.strptime(f"{texto}/{referencia.year}", "%d/%m · %H:%M/%Y")
        else:
            try:
                valor = datetime.strptime(texto, "%d/%m/%Y")
            except ValueError as exc:
                raise CommandError(f"Fecha anterior no reconocida: {texto}") from exc
    return timezone.make_aware(valor) if timezone.is_naive(valor) else valor


class Command(BaseCommand):
    help = "Simula el traslado del JSON a tablas; --aplicar confirma. Requiere detener escrituras durante la aplicación."

    def add_arguments(self, parser):
        parser.add_argument("--archivo", type=Path, default=Path(settings.MEDIA_ROOT) / "temporal" / "datos_temporales.json")
        parser.add_argument("--aplicar", action="store_true")
        parser.add_argument("--crear-titulares-inactivos", action="store_true",
                            help="Conserva titulares de ejemplos sin cuenta como usuarios inactivos y sin contraseña.")

    def convenio(self, empresa, sindicato=""):
        encontrados = Convenio.objects.filter(empresa__iexact=empresa)
        if encontrados.count() > 1 or not empresa:
            raise CommandError("Convenio anterior ambiguo o sin empresa.")
        if encontrados.exists():
            return encontrados.get()
        # Es una referencia histórica; nunca otorga un beneficio vigente.
        codigo = "HIST-" + hashlib.sha256(empresa.encode()).hexdigest()[:20].upper()
        return Convenio.objects.create(empresa=empresa, sindicato=sindicato,
            codigo=codigo, vigente_hasta=date(2000, 1, 1), valor_descuento=0)

    def titular(self, datos, permitir):
        Usuario = get_user_model()
        rut = formatear_rut(datos["rut"])
        cuenta = Usuario.objects.filter(username=rut).first()
        if cuenta:
            if cuenta.email.casefold() != datos["correo"].casefold():
                raise CommandError("Un RUT coincide con otro correo. Revisar antes de importar.")
            return cuenta
        if not permitir:
            raise CommandError("Hay titulares sin cuenta. Revisar y usar --crear-titulares-inactivos si son ejemplos históricos.")
        if Usuario.objects.filter(email__iexact=datos["correo"]).exists():
            raise CommandError("Un correo anterior ya pertenece a otro RUT.")
        nombre, _, apellidos = datos["nombre"].partition(" ")
        cuenta = Usuario(username=rut, email=datos["correo"], first_name=nombre,
            last_name=apellidos, telefono=datos.get("telefono", ""),
            domicilio=datos.get("domicilio", ""), is_active=False, tipo_cliente="particular")
        cuenta.set_unusable_password()
        cuenta.save()
        return cuenta

    def handle(self, *args, **opts):
        contenido = Path(opts["archivo"]).read_bytes()
        huella = hashlib.sha256(contenido).hexdigest()
        datos = json.loads(contenido.decode("utf-8-sig"))
        with transaction.atomic():
            # Serializa también con la creación normal de pedidos.
            contador, _ = ContadorPedido.objects.get_or_create(pk=1)
            contador = ContadorPedido.objects.select_for_update().get(pk=contador.pk)
            if ImportacionTemporal.objects.filter(huella=huella).exists():
                self.stdout.write("Este archivo ya fue importado; sin cambios.")
                return
            if ImportacionTemporal.objects.exists():
                raise CommandError("Ya existe otra importación. No se mezclará un JSON cambiado.")
            if any(datos.get(k) for k in ("citas", "garantias")):
                raise CommandError("Hay citas o garantías antiguas: requieren un traslado específico antes de continuar.")
            if any(p.get(k) for p in datos["pedidos"] for k in ("pago", "retiro", "invitado")):
                raise CommandError("Hay pagos, retiros o invitados explícitos: revisar su traslado antes de continuar.")
            ids = [numero(p["numero"], "OA") for p in datos["pedidos"]]
            if len(ids) != len(set(ids)) or Pedido.objects.filter(pk__in=ids).exists():
                raise CommandError("Colisión de números de pedido. No se reemplaza ningún registro.")
            lotes = {}
            for antiguo in datos.get("lotes", []):
                pk = numero(antiguo["numero"], "L")
                if Lote.objects.filter(pk=pk).exists():
                    raise CommandError("Colisión de números de lote.")
                convenio = self.convenio(antiguo["empresa"], antiguo.get("sindicato", ""))
                lote = Lote.objects.create(pk=pk, convenio=convenio, estado=antiguo["estado"],
                    creado_por=antiguo.get("creado_por", ""), enviado_por=antiguo.get("enviado_por", ""),
                    enviado=momento(antiguo.get("enviado")), respondido=momento(antiguo.get("respondido")))
                Lote.objects.filter(pk=pk).update(creado=momento(antiguo["creado"]))
                lotes[antiguo["numero"]] = lote
            for antiguo in datos["pedidos"]:
                self.importar_pedido(antiguo, lotes, opts["crear_titulares_inactivos"])
            # Verifica también los enlaces que declara cada lote.
            for antiguo in datos.get("lotes", []):
                esperados = {numero(n, "OA") for n in antiguo["pedidos"]}
                reales = set(lotes[antiguo["numero"]].pedidos.values_list("pk", flat=True))
                if esperados != reales:
                    raise CommandError("Los pedidos del lote no coinciden con el archivo anterior.")
            contador.ultimo_numero = max(contador.ultimo_numero, Pedido.objects.aggregate(n=Max("id"))["n"] or 0)
            contador.save(update_fields=["ultimo_numero"])
            ImportacionTemporal.objects.create(huella=huella, datos=datos)
            self.stdout.write(f"Pedidos: {len(ids)}. Lotes: {len(lotes)}. Copia íntegra archivada.")
            if not opts["aplicar"]:
                transaction.set_rollback(True)
                self.stdout.write("Simulación: no se guardaron cambios.")
            else:
                self.stdout.write(self.style.SUCCESS("Importación aplicada sin reemplazar datos existentes."))

    def importar_pedido(self, antiguo, lotes, permitir):
        cliente = self.titular(antiguo["cliente"], permitir)
        receta = None
        if antiguo.get("receta_id"):
            receta = Receta.objects.filter(pk=antiguo["receta_id"], titular=cliente).first()
            if receta is None:
                raise CommandError("La receta anterior no corresponde al titular.")
        convenio = self.convenio(antiguo["empresa"], antiguo.get("sindicato", "")) if antiguo.get("con_convenio") else None
        lote = lotes.get(antiguo.get("lote"))
        if (antiguo.get("lote") and not lote) or (lote and (not convenio or lote.convenio_id != convenio.pk)):
            raise CommandError("Lote anterior incompatible con el convenio.")
        fecha = momento(antiguo.get("aceptado_en") or antiguo["fecha"])
        lineas = [(d, pesos(m)) for d, m in antiguo["lineas"]]
        total = pesos(antiguo["total_clp"])
        if sum(m for _, m in lineas) != total:
            raise CommandError("El total anterior no coincide con sus líneas.")
        metodo = {"Firma dibujada": "dibujo", "Código por correo": "codigo", "Casilla de aceptación": "casilla"}.get(
            antiguo.get("metodo_firma"), antiguo.get("metodo_firma"))
        if metodo not in dict(Pedido.METODOS_FIRMA) or antiguo["estado"] not in dict(Pedido.ESTADOS):
            raise CommandError("Estado o método anterior desconocido.")
        cristal = next((valor for valor in ("multifocal", "bifocal", "monofocal")
                        if any(valor in d.lower() for d, _ in lineas)), "")
        pedido = Pedido.objects.create(pk=numero(antiguo["numero"], "OA"), cliente=cliente,
            tipo_cliente="convenio" if convenio else "particular", convenio=convenio,
            receta=receta, beneficiario=receta.beneficiario if receta else None,
            cristal=cristal, plazo=antiguo["plazo"], total=total, cubre=pesos(antiguo.get("cubre", 0)),
            cuotas=antiguo.get("cuotas", 0), mes_inicio=antiguo.get("mes_inicio", ""),
            descuento_texto=antiguo.get("descuento_texto") or str(antiguo.get("porcentaje", "")),
            estado=antiguo["estado"], metodo_firma=metodo, firma_archivo=antiguo.get("firma_archivo", ""),
            codigo_firma_id=antiguo.get("codigo_firma_id"), presupuesto_huella=antiguo.get("presupuesto_huella", ""),
            boleta=antiguo.get("boleta", ""), notas=antiguo.get("notas", ""),
            lote=lote, folio=antiguo.get("folio", ""), respuesta_empresa=antiguo.get("respuesta_empresa", ""),
            datos_anteriores=antiguo)
        Pedido.objects.filter(pk=pedido.pk).update(aceptado_en=fecha)
        for descripcion, monto in lineas:
            LineaPedido.objects.create(pedido=pedido, descripcion=descripcion, monto=monto)
        for paso in antiguo.get("historial", []):
            self.historial(pedido, paso, fecha)
        orden = antiguo.get("orden")
        if orden:
            pk = numero(orden["numero"], "OT")
            if OrdenTrabajo.objects.filter(pk=pk).exists():
                raise CommandError("Colisión de números de orden de trabajo.")
            OrdenTrabajo.objects.create(pk=pk, pedido=pedido, laboratorio=orden["laboratorio"],
                responsable=orden["responsable"], observaciones=orden.get("observaciones", ""))
            OrdenTrabajo.objects.filter(pk=pk).update(creada=momento(orden.get("creada"), fecha))
            for paso in orden.get("historial", []):
                self.historial(pedido, dict(paso, estado="orden"), fecha)
        # El JSON inicial presentaba los ejemplos avanzados como pagados sin
        # comprobante ni fecha real. Se conserva esa condición y su procedencia.
        if not convenio and pedido.estado in ("en_laboratorio", "listo", "retirado"):
            sena = -(-pedido.paga // 2)
            Pago.objects.create(pedido=pedido, tipo="sena", monto=sena, fecha=fecha,
                registrado_por="Ejemplo histórico migrado; fecha original del pago no registrada")
            if pedido.estado == "retirado":
                Pago.objects.create(pedido=pedido, tipo="saldo", monto=pedido.paga-sena, fecha=fecha,
                    registrado_por="Ejemplo histórico migrado; fecha original del pago no registrada")

    def historial(self, pedido, paso, fecha):
        registro = HistorialPedido.objects.create(pedido=pedido, estado=paso.get("estado", ""),
            texto=paso["texto"], responsable=paso.get("responsable", ""))
        HistorialPedido.objects.filter(pk=registro.pk).update(fecha=momento(paso.get("fecha"), fecha))
