/* =============================================================================
   CUOTAS DEL PEDIDO · Óptica Amaru (pedidos/solicitar_resumen.html · HU14)
   Al elegir el número de cuotas, muestra cuánto se descuenta cada mes.
   Es solo una ayuda para el cliente: el backend vuelve a calcular el valor
   al guardar el pedido.
   ============================================================================= */

const bloqueCuotas = document.querySelector("[data-cuotas]");

// "14995" -> "$14.995" (formato chileno)
function formatearPesos(monto) {
  return "$" + monto.toLocaleString("es-CL");
}

function actualizarCuotas() {
  const monto = Number(bloqueCuotas.dataset.monto);
  const numero = Number(bloqueCuotas.querySelector("[data-cuotas-numero]").value);
  // Se redondea hacia arriba para no quedar debiendo pesos
  const valorCuota = Math.ceil(monto / numero);

  bloqueCuotas.querySelector("[data-cuotas-texto]").textContent =
    numero === 1 ? "1 cuota de" : numero + " cuotas de";
  bloqueCuotas.querySelector("[data-cuotas-valor]").textContent = formatearPesos(valorCuota);
}

// Solo existe con convenio
if (bloqueCuotas) {
  bloqueCuotas.querySelector("[data-cuotas-numero]").addEventListener("change", actualizarCuotas);
  actualizarCuotas();
}
