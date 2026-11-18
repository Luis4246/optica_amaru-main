/* =============================================================================
   IMPRIMIR · Óptica Amaru
   Los botones con data-imprimir abren el diálogo de impresión del navegador.
   Desde ese diálogo también se puede elegir "Guardar como PDF".
   ============================================================================= */

document.querySelectorAll("[data-imprimir]").forEach(function (boton) {
  boton.addEventListener("click", function () {
    window.print();
  });
});
