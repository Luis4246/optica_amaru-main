/* =============================================================================
   BUSCAR EN EL PANEL DE GERENCIA (usuarios/inicio_gerencia.html)
   Mientras se escribe en "¿Qué quieres hacer?", deja visibles solo las
   tarjetas cuyo título, detalle o palabras parecidas (data-buscar) contienen
   lo escrito. Oculta las categorías que quedan vacías y avisa si no hay nada.
   No distingue mayúsculas ni tildes ("catalogo" encuentra "Catálogo").
   También da vuelta las tarjetas con números (data-giro). Este archivo lo
   usan el panel de gerencia, el del trabajador y Servicios: si la página no
   tiene buscador, solo se encarga de las tarjetas.
   ============================================================================= */

/* ---------- Texto sin tildes y en minúscula ---------- */
function sinTildes(texto) {
  return texto.toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "");
}

/* ---------- Filtrar las tarjetas con lo escrito ---------- */
function filtrarPanel() {
  const campo = document.getElementById("buscar-panel");
  const buscado = sinTildes(campo.value.trim());
  const categorias = document.querySelectorAll("[data-categoria]");
  let visibles = 0;

  categorias.forEach(function (categoria) {
    let enCategoria = 0;
    categoria.querySelectorAll(".modulo").forEach(function (tarjeta) {
      const texto = sinTildes(tarjeta.textContent + " " + (tarjeta.dataset.buscar || ""));
      const coincide = buscado === "" || texto.includes(buscado);
      // Si la tarjeta se da vuelta, se esconde el contenedor completo
      (tarjeta.closest("[data-giro]") || tarjeta).hidden = !coincide;
      if (coincide) {
        enCategoria += 1;
      }
    });
    categoria.hidden = enCategoria === 0;
    visibles += enCategoria;
  });

  document.getElementById("buscar-panel-vacio").hidden = visibles > 0;
}

/* ---------- Escuchar lo que se escribe (y la tecla Esc para borrar) ---------- */
const campoBuscarPanel = document.getElementById("buscar-panel");
if (campoBuscarPanel) {
  campoBuscarPanel.addEventListener("input", filtrarPanel);
  campoBuscarPanel.addEventListener("keydown", function (evento) {
    if (evento.key === "Escape") {
      campoBuscarPanel.value = "";
      filtrarPanel();
    }
  });
}

/* ---------- Tarjetas que se dan vuelta (las que tienen data-giro)
   Computador: al pasar el mouse se da vuelta y muestra su número; al salir,
   vuelve al frente. "Volver" pone el frente y ahí se queda, salvo que el mouse
   siga encima más de SEGUNDOS_ESPERA: entonces se da vuelta otra vez.
   Celular (sin mouse): giran solas cada SEGUNDOS_CELULAR segundos.
   La cara que no se ve queda "inert" (no se puede tocar). Sin giro si la
   persona pidió menos movimiento en su equipo. ---------- */
const SEGUNDOS_ESPERA = 5;
const SEGUNDOS_CELULAR = 4;

function mostrarCara(contenedor, reverso) {
  contenedor.classList.toggle("modulo-giro--vuelta", reverso);
  contenedor.querySelector(".modulo").inert = reverso;
  contenedor.querySelector(".modulo-reverso").inert = !reverso;
  contenedor.querySelector(".modulo-giro__volver").hidden = !reverso;
}

const menosMovimiento = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const conMouse = window.matchMedia("(hover: hover)").matches;

document.querySelectorAll("[data-giro]").forEach(function (contenedor, posicion) {
  let espera = null;          // temporizador del mouse encima

  function cancelarEspera() {
    clearTimeout(espera);
    espera = null;
  }

  // "Volver": al frente; si el mouse sigue encima, espera y se da vuelta de nuevo
  contenedor.querySelector(".modulo-giro__volver").addEventListener("click", function () {
    mostrarCara(contenedor, false);
    cancelarEspera();
    if (conMouse && !menosMovimiento) {
      espera = setTimeout(function () { mostrarCara(contenedor, true); }, SEGUNDOS_ESPERA * 1000);
    }
  });

  if (menosMovimiento) {
    return;
  }

  if (conMouse) {
    // Una pausa cortita para que no gire si el mouse solo pasa de largo
    contenedor.addEventListener("mouseenter", function () {
      cancelarEspera();
      espera = setTimeout(function () { mostrarCara(contenedor, true); }, 250);
    });
    contenedor.addEventListener("mouseleave", function () {
      cancelarEspera();
      mostrarCara(contenedor, false);
    });
  } else {
    // Celular: giran solas, la segunda un poco después que la primera
    setTimeout(function () {
      setInterval(function () {
        if (!contenedor.hidden) {
          mostrarCara(contenedor, !contenedor.classList.contains("modulo-giro--vuelta"));
        }
      }, SEGUNDOS_CELULAR * 1000);
    }, posicion * 1500);
  }
});
