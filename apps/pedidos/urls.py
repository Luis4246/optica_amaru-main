"""Rutas de los pedidos: del cliente y del panel del personal (Ciclo 2)."""

from django.urls import path

from . import (views, views_actividad, views_citas, views_empresa, views_garantia, views_historial, views_invitado, views_opciones,
               views_personal, views_registro, views_retiro)

app_name = "pedidos"

urlpatterns = [
    # Solicitar lentes en 3 pasos, firma y confirmación (HU08, HU05, HU09, HU14, HU15, HU24)
    path("solicitar/", views.solicitar_para_quien, name="solicitar"),
    path("solicitar/lente/", views.solicitar_lente, name="solicitar_lente"),
    path("solicitar/resumen/", views.solicitar_resumen, name="solicitar_resumen"),
    path("solicitar/firmar/", views.firmar_presupuesto, name="firmar"),
    path("solicitar/enviado/", views.pedido_enviado, name="enviado"),

    # Empresa sin convenio: un pedido con varios trabajadores y factura a la empresa
    path("solicitar/empresa/", views_empresa.pedido_empresa, name="empresa"),
    path("solicitar/empresa/resumen/", views_empresa.resumen_empresa, name="empresa_resumen"),

    # Modo invitado: pedir o revisar el estado sin crear una cuenta (HU32, HU39)
    # (van antes de "<str:numero>/" para que "invitado" no se lea como un número)
    path("invitado/", views_invitado.inicio_invitado, name="invitado"),
    path("invitado/estado/", views_invitado.consultar_estado, name="invitado_estado"),
    path("invitado/estado/<str:numero>/", views_invitado.estado_pedido, name="invitado_estado_pedido"),
    path("invitado/estado/<str:numero>/pago/", views_invitado.pago_invitado, name="invitado_pago"),
    path("invitado/pedido/", views_invitado.datos_pedido, name="invitado_pedido"),
    path("invitado/pedido/verificar/", views_invitado.verificar_correo, name="invitado_verificar"),
    path("invitado/pedido/lente/", views_invitado.lente_invitado, name="invitado_lente"),
    path("invitado/pedido/resumen/", views_invitado.resumen_invitado, name="invitado_resumen"),
    path("invitado/pedido/firmar/", views_invitado.firmar_invitado, name="invitado_firmar"),
    path("invitado/pedido/enviado/", views_invitado.enviado_invitado, name="invitado_enviado"),

    # Garantía y reclamos: del cliente y del personal (HU17, HU38)
    path("garantia/", views_garantia.mis_garantias, name="mis_garantias"),
    path("garantia/nueva/", views_garantia.nueva_garantia, name="nueva_garantia"),
    path("garantia/<str:numero>/foto/", views_garantia.ver_foto, name="garantia_foto"),
    path("garantia/<str:numero>/foto/<int:indice>/", views_garantia.ver_foto, name="garantia_foto"),
    path("personal/garantias/", views_garantia.lista_garantias, name="personal_garantias"),
    path("personal/garantias/<str:numero>/", views_garantia.detalle_garantia, name="personal_garantia"),

    # Citas para el examen visual: del cliente y agenda del personal (HU07)
    path("citas/", views_citas.mis_citas, name="mis_citas"),
    path("citas/nueva/", views_citas.nueva_cita, name="nueva_cita"),
    path("personal/citas/", views_citas.agenda, name="agenda"),
    path("personal/citas/horario/", views_citas.horario_citas, name="horario_citas"),
    path("personal/citas/operativos/", views_citas.operativos_citas, name="operativos_citas"),
    path("personal/citas/operativos/informe/", views_citas.informe_operativos, name="informe_operativos"),

    # Historial del cliente y notificaciones (HU18, HU19)
    path("historial/", views_actividad.historial_cliente, name="historial_cliente"),
    path("notificaciones/", views_actividad.notificaciones, name="notificaciones"),

    # Cristales, tratamientos, laboratorios y garantías que edita la gerente
    path("personal/opciones/", views_opciones.inicio_opciones, name="opciones"),               # Servicios
    path("personal/opciones/lentes/", views_opciones.lentes, name="opciones_lentes"),
    path("personal/opciones/laboratorios/", views_opciones.laboratorios, name="opciones_laboratorios"),
    path("personal/opciones/garantia/", views_opciones.garantias, name="opciones_garantias"),
    path("personal/opciones/nueva/", views_opciones.formulario_opcion, name="opciones_nueva"),
    path("personal/opciones/<int:pk>/editar/", views_opciones.formulario_opcion, name="opciones_editar"),
    path("personal/opciones/garantias/nueva/", views_opciones.formulario_garantia, name="garantias_nueva"),
    path("personal/opciones/garantias/<int:pk>/editar/", views_opciones.formulario_garantia, name="garantias_editar"),
    path("personal/opciones/<str:modelo>/<int:pk>/estado/", views_opciones.cambiar_estado, name="opciones_estado"),

    # Historial de todos los pedidos e informe anual (HU29 · gerencia)
    path("personal/historial/", views_historial.historial, name="historial"),
    path("personal/historial/informe/", views_historial.informe_anual, name="informe_anual"),
    # Registro de actividad del personal (gerencia)
    path("personal/registro/", views_registro.registro_actividad, name="registro_actividad"),
    path("personal/registro/informe/", views_registro.informe_registro, name="informe_registro"),

    # Panel del personal: lista, detalle, acciones y orden de trabajo (HU10-HU12)
    # (van antes de "<str:numero>/" para que "personal" no se lea como un número)
    path("personal/", views_personal.lista_pedidos, name="personal_lista"),
    path("personal/<str:numero>/", views_personal.detalle_pedido, name="personal_detalle"),
    path("personal/<str:numero>/accion/", views_personal.accion_pedido, name="personal_accion"),
    path("personal/<str:numero>/orden/", views_personal.imprimir_orden, name="personal_orden"),
    path("personal/<str:numero>/retiro/", views_retiro.registrar_retiro, name="personal_retiro"),   # HU16, HU25, HU26, HU30
    path("personal/<str:numero>/firma/", views.ver_firma_pedido, name="personal_firma"),

    # Mis pedidos y estado de cada uno (HU13); decidir si la empresa rechaza (HU11)
    path("", views.mis_pedidos, name="mis_pedidos"),
    path("<str:numero>/", views.detalle_pedido, name="detalle"),
    path("<str:numero>/decidir/", views.decidir_rechazado, name="decidir"),
    path("<str:numero>/imprimir/", views.imprimir_pedido, name="imprimir"),

    # Seña del 50 %: pagar en la óptica o subir el comprobante de transferencia
    path("<str:numero>/pago/", views.elegir_pago, name="pago"),
    path("<str:numero>/comprobante/", views.ver_comprobante, name="comprobante"),
]
