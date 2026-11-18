/* =============================================================================
   PROTECCIÓN DE LA VISTA · Óptica Amaru
   Modo nocturno y filtro de luz azul (interruptores del menú lateral)
   y el tamaño de letra elegido con el botón Aa+.

   Cómo funciona:
   - Se pone una clase en la etiqueta <html> ("modo-nocturno" o
     "filtro-luz-azul") y el CSS (variables.css y componentes.css) cambia
     los colores.
   - Lo que elige la persona se guarda en el navegador (localStorage), así
     se mantiene al cambiar de página.
   - Si nunca eligió el modo nocturno, se usa el modo del celular o
     computador (claro u oscuro).
   - Este archivo se carga en el <head> para aplicar los colores antes de
     dibujar la página (así no hay un parpadeo blanco).
   ============================================================================= */

const raiz = document.documentElement;   // la etiqueta <html>

/* ---------- 1. Al abrir la página: aplicar lo que se eligió antes ---------- */

// Modo nocturno: "1" = activado, "0" = desactivado, null = nunca lo eligió
const modoNocturnoGuardado = localStorage.getItem("vista-modo-nocturno");

if (modoNocturnoGuardado === "1") {
  raiz.classList.add("modo-nocturno");
} else if (modoNocturnoGuardado === null) {
  // Nunca lo eligió: se usa el modo del celular o computador
  const sistemaOscuro = window.matchMedia("(prefers-color-scheme: dark)").matches;
  if (sistemaOscuro) {
    raiz.classList.add("modo-nocturno");
  }
}

// Filtro de luz azul: solo se activa si la persona lo eligió
if (localStorage.getItem("vista-filtro-luz-azul") === "1") {
  raiz.classList.add("filtro-luz-azul");
}

// Tamaño de letra (botón Aa+): se aplica aquí, en el <head>, para que la
// página no "salte" al cargar. La barra para cambiarlo está en principal.js.
// "letraGrande" es la opción antigua (solo normal o grande = 115 %).
let tamanoLetraGuardado = localStorage.getItem("vista-tamano-letra");
if (tamanoLetraGuardado === null && localStorage.getItem("letraGrande") === "1") {
  tamanoLetraGuardado = "115";
}
if (tamanoLetraGuardado !== null) {
  raiz.style.setProperty("--escala-letra", tamanoLetraGuardado + "%");
}

/* ---------- 2. Funciones de los interruptores ---------- */

function cambiarModoNocturno(evento) {
  const activado = evento.target.checked;
  if (activado) {
    raiz.classList.add("modo-nocturno");
    localStorage.setItem("vista-modo-nocturno", "1");
  } else {
    raiz.classList.remove("modo-nocturno");
    localStorage.setItem("vista-modo-nocturno", "0");
  }
}

function cambiarFiltroLuzAzul(evento) {
  const activado = evento.target.checked;
  if (activado) {
    raiz.classList.add("filtro-luz-azul");
    localStorage.setItem("vista-filtro-luz-azul", "1");
  } else {
    raiz.classList.remove("filtro-luz-azul");
    localStorage.setItem("vista-filtro-luz-azul", "0");
  }
}

/* ---------- 3. Cuando la página terminó de cargar: conectar los interruptores ---------- */

document.addEventListener("DOMContentLoaded", function () {
  const interruptorNocturno = document.getElementById("interruptor-nocturno");
  const interruptorFiltro = document.getElementById("interruptor-filtro");

  // Solo existen en las páginas que tienen el menú lateral
  if (interruptorNocturno) {
    interruptorNocturno.checked = raiz.classList.contains("modo-nocturno");
    interruptorNocturno.addEventListener("change", cambiarModoNocturno);
  }

  if (interruptorFiltro) {
    interruptorFiltro.checked = raiz.classList.contains("filtro-luz-azul");
    interruptorFiltro.addEventListener("change", cambiarFiltroLuzAzul);
  }
});
