/* =============================================================================
   ÁREA DEL PEDIDO · Óptica Amaru (pedidos/solicitar_resumen.html · HU43)
   Al elegir el área del sindicato, envía el formulario con el botón
   "Ver mi descuento" (accion=area) para que el resumen se recalcule con el
   descuento y las cuotas de esa área. Con JS el botón queda oculto.
   ============================================================================= */

const bloqueArea = document.querySelector("[data-area-pedido]");

// Solo existe si el convenio tiene áreas
if (bloqueArea) {
  const selectArea = bloqueArea.querySelector("[data-area-select]");
  const botonArea = bloqueArea.querySelector("[data-area-boton]");

  botonArea.hidden = true;
  selectArea.addEventListener("change", function () {
    selectArea.form.requestSubmit(botonArea);
  });
}
