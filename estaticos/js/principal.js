/* =============================================================================
   SCRIPT PRINCIPAL · Óptica Amaru
   Funciones comunes a todas las páginas:
   1. Botón Aa+: panel con barra para elegir el tamaño de la letra.
   2. Botón con ojo para mostrar u ocultar la contraseña.
   3. Saltar la pantalla de bienvenida tocándola.
   ============================================================================= */

/* ---------- 1. Botón Aa+: tamaño de letra con barra ---------- */
// Al tocar Aa+ se abre un panel con una barra para elegir el tamaño de la
// letra, de 100 % a 150 %. Se puede arrastrar la barra o usar A− y A+.
// El tamaño se guarda en el navegador para las otras páginas y se aplica
// al cargar desde modo_vista.js (en el <head>).

const LETRA_MINIMA = 100;
const LETRA_MAXIMA = 150;
const LETRA_PASO = 5;

const botonesLetra = document.querySelectorAll(".boton-letra");
let panelLetra = null;      // se crea la primera vez que se abre
let botonQueAbrio = null;   // para devolverle el foco al cerrar

// Tamaño actual (el guardado, o 100 si nunca se eligió)
function leerTamanoLetra() {
  const guardado = localStorage.getItem("vista-tamano-letra");
  if (guardado !== null) {
    return Number(guardado);
  }
  // Opción antigua: el botón solo tenía normal o grande (115 %)
  return localStorage.getItem("letraGrande") === "1" ? 115 : LETRA_MINIMA;
}

// Cambia el tamaño en toda la página y actualiza el panel y los botones
function aplicarTamanoLetra(porcentaje) {
  // No se sale de los límites
  porcentaje = Math.min(LETRA_MAXIMA, Math.max(LETRA_MINIMA, porcentaje));

  document.documentElement.style.setProperty("--escala-letra", porcentaje + "%");
  localStorage.setItem("vista-tamano-letra", porcentaje);

  // El botón Aa+ se ve "encendido" si la letra está más grande de lo normal
  botonesLetra.forEach(function (boton) {
    boton.classList.toggle("boton-letra--activo", porcentaje > LETRA_MINIMA);
  });

  if (panelLetra) {
    panelLetra.querySelector(".panel-letra__barra").value = porcentaje;
    panelLetra.querySelector(".panel-letra__valor").textContent = porcentaje + " %";
    ubicarPanelLetra();   // el botón se mueve al cambiar la letra
  }
}

// Crea el panel (una sola vez) y lo agrega al final de la página
function crearPanelLetra() {
  panelLetra = document.createElement("div");
  panelLetra.className = "panel-letra";
  panelLetra.id = "panel-letra";
  panelLetra.hidden = true;
  panelLetra.setAttribute("role", "dialog");
  panelLetra.setAttribute("aria-label", "Tamaño de letra");
  panelLetra.innerHTML =
    '<div class="panel-letra__cabecera">' +
      '<span class="panel-letra__titulo">Tamaño de letra</span>' +
      '<output class="panel-letra__valor">100 %</output>' +
    '</div>' +
    '<div class="panel-letra__control">' +
      '<button type="button" class="panel-letra__paso panel-letra__paso--menos" data-paso="-1" aria-label="Letra más chica">A</button>' +
      '<input type="range" class="panel-letra__barra" aria-label="Tamaño de letra"' +
        ' min="' + LETRA_MINIMA + '" max="' + LETRA_MAXIMA + '" step="' + LETRA_PASO + '">' +
      '<button type="button" class="panel-letra__paso panel-letra__paso--mas" data-paso="1" aria-label="Letra más grande">A</button>' +
    '</div>' +
    '<button type="button" class="panel-letra__normal">Volver al tamaño normal</button>';
  document.body.appendChild(panelLetra);

  // Arrastrar la barra: cambia en vivo
  panelLetra.querySelector(".panel-letra__barra").addEventListener("input", function (evento) {
    aplicarTamanoLetra(Number(evento.target.value));
  });

  // Botones A− y A+: un paso (5 %) hacia abajo o hacia arriba
  panelLetra.querySelectorAll(".panel-letra__paso").forEach(function (boton) {
    boton.addEventListener("click", function () {
      aplicarTamanoLetra(leerTamanoLetra() + Number(boton.dataset.paso) * LETRA_PASO);
    });
  });

  // Volver a 100 %
  panelLetra.querySelector(".panel-letra__normal").addEventListener("click", function () {
    aplicarTamanoLetra(LETRA_MINIMA);
  });
}

// Pone el panel justo debajo del botón que lo abrió, alineado a la derecha
function ubicarPanelLetra() {
  if (!panelLetra || panelLetra.hidden || !botonQueAbrio) {
    return;
  }
  const medidas = botonQueAbrio.getBoundingClientRect();
  panelLetra.style.top = (medidas.bottom + 8) + "px";
  panelLetra.style.right = Math.max(8, window.innerWidth - medidas.right) + "px";
}

function abrirPanelLetra(boton) {
  if (!panelLetra) {
    crearPanelLetra();
  }
  botonQueAbrio = boton;
  panelLetra.hidden = false;
  boton.setAttribute("aria-expanded", "true");
  aplicarTamanoLetra(leerTamanoLetra());
  panelLetra.querySelector(".panel-letra__barra").focus();
}

function cerrarPanelLetra() {
  if (!panelLetra || panelLetra.hidden) {
    return;
  }
  panelLetra.hidden = true;
  botonesLetra.forEach(function (boton) {
    boton.setAttribute("aria-expanded", "false");
  });
  if (botonQueAbrio) {
    botonQueAbrio.focus();
  }
}

botonesLetra.forEach(function (boton) {
  // El botón ahora abre un panel (ya no es de encender y apagar)
  boton.removeAttribute("aria-pressed");
  boton.setAttribute("aria-expanded", "false");
  boton.setAttribute("aria-controls", "panel-letra");
  boton.setAttribute("aria-label", "Tamaño de letra");

  boton.addEventListener("click", function (evento) {
    evento.stopPropagation();   // que no lo cierre el clic de afuera
    if (panelLetra && !panelLetra.hidden) {
      cerrarPanelLetra();
    } else {
      abrirPanelLetra(boton);
    }
  });
});

// Se cierra al tocar fuera del panel, con la tecla Escape o al cambiar el tamaño de la ventana
document.addEventListener("click", function (evento) {
  if (panelLetra && !panelLetra.hidden && !panelLetra.contains(evento.target)) {
    cerrarPanelLetra();
  }
});

document.addEventListener("keydown", function (evento) {
  if (evento.key === "Escape") {
    cerrarPanelLetra();
  }
});

window.addEventListener("resize", ubicarPanelLetra);

// Al abrir la página: marcar el botón si la letra ya estaba agrandada
aplicarTamanoLetra(leerTamanoLetra());


/* ---------- 2. Mostrar u ocultar la contraseña ---------- */
// El botón con el ojo está dentro de .campo-con-boton, junto al campo.

const botonesOjo = document.querySelectorAll(".campo-con-boton__boton");

botonesOjo.forEach(function (boton) {
  boton.addEventListener("click", function () {
    const campo = boton.parentElement.querySelector("input");

    if (campo.type === "password") {
      campo.type = "text";
      boton.setAttribute("aria-label", "Ocultar contraseña");
    } else {
      campo.type = "password";
      boton.setAttribute("aria-label", "Mostrar contraseña");
    }
  });
});


/* ---------- 3. Saltar la pantalla de bienvenida tocándola ---------- */
// La animación es CSS (bienvenida.css). Al tocarla se agrega una clase
// que la hace desaparecer de inmediato.

const pantallaBienvenida = document.querySelector(".bienvenida");

// Solo existe en el ingreso, la primera vez de la sesión
if (pantallaBienvenida) {
  pantallaBienvenida.addEventListener("click", function () {
    pantallaBienvenida.classList.add("bienvenida--saltar");
  });
}
