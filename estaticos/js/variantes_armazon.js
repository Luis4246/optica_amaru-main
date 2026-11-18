/* =============================================================================
   COLORES, TALLAS Y STOCK · Óptica Amaru
   (plantillas/catalogo/formulario_armazon.html)

   - Botón "+ Agregar otro color o talla": muestra una fila que estaba
     oculta o, si ya no quedan, copia la fila modelo (<template>).
   - Botón X de una fila nueva: la vacía y la oculta. Una fila vacía no se
     guarda, así que es como quitarla.

   Django necesita saber cuántas filas hay: lo dice el campo oculto
   "variantes-TOTAL_FORMS". Por eso se le suma 1 al copiar una fila.
   ============================================================================= */

const listaVariantes = document.getElementById("lista-variantes");
const botonAgregarVariante = document.getElementById("boton-agregar-variante");
const plantillaVariante = document.getElementById("plantilla-variante");
const totalVariantes = document.getElementById("id_variantes-TOTAL_FORMS");

function agregarVariante() {
  // 1. Si hay una fila oculta, se muestra esa
  const filaOculta = listaVariantes.querySelector(".variante[hidden]");
  if (filaOculta) {
    filaOculta.hidden = false;
    filaOculta.querySelector("input:not([type=hidden])").focus();
    return;
  }

  // 2. Si no, se copia la fila modelo con el número que le toca
  const numero = totalVariantes.value;
  const html = plantillaVariante.innerHTML.replaceAll("__prefix__", numero);
  listaVariantes.insertAdjacentHTML("beforeend", html);
  totalVariantes.value = Number(numero) + 1;

  listaVariantes.lastElementChild.querySelector("input:not([type=hidden])").focus();
}

function quitarVariante(fila) {
  // Vacía los campos (el stock vuelve a 0) y oculta la fila
  fila.querySelectorAll("input").forEach(function (campo) {
    if (campo.type !== "hidden") {
      campo.value = campo.type === "number" ? "0" : "";
    }
  });
  fila.hidden = true;
}

// Solo se conecta si la página tiene la lista de variantes
if (listaVariantes) {
  botonAgregarVariante.addEventListener("click", agregarVariante);

  // Un solo "escuchador" en la lista sirve también para las filas nuevas
  listaVariantes.addEventListener("click", function (evento) {
    const botonQuitar = evento.target.closest(".variante__quitar");
    if (botonQuitar) {
      quitarVariante(botonQuitar.closest(".variante"));
    }
  });
}
