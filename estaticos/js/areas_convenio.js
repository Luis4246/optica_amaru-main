/* =============================================================================
   ÁREAS DEL CONVENIO · Óptica Amaru (convenios/formulario.html · HU43)
   "Agregar área" copia la fila vacía del <template> al final de la lista y
   "Quitar" borra su fila. Las filas se envían con el formulario del convenio
   (area_nombre, area_tipo, area_valor y area_cuotas); el backend las valida.
   ============================================================================= */

const bloqueAreas = document.querySelector("[data-areas]");

// Agrega una fila vacía y deja el cursor en su nombre
function agregarArea() {
  const plantilla = bloqueAreas.querySelector("[data-area-plantilla]");
  const lista = bloqueAreas.querySelector("[data-areas-lista]");
  const fila = plantilla.content.firstElementChild.cloneNode(true);

  lista.appendChild(fila);
  fila.querySelector("input[name='area_nombre']").focus();
}

// "Quitar": se usa un solo escuchador en la lista (sirve también para las filas nuevas)
function quitarArea(evento) {
  const boton = evento.target.closest("[data-area-quitar]");
  if (boton) {
    boton.closest("[data-area]").remove();
  }
}

// Solo existe en el formulario del convenio
if (bloqueAreas) {
  bloqueAreas.querySelector("[data-area-agregar]").addEventListener("click", agregarArea);
  bloqueAreas.querySelector("[data-areas-lista]").addEventListener("click", quitarArea);
}
