/* =============================================================================
   VER EN CELULAR / VER EN COMPUTADOR (parciales/_vista_prueba.html)
   Un solo botón que cambia la vista al tocarlo:
     - "Ver en celular": abre la misma página dentro de un celular.
     - "Ver en computador": vuelve a la página normal. Si dentro del celular
       se abrió otra página, el computador muestra esa misma.
   Esc también vuelve al computador.
   ============================================================================= */

const vistaPrueba = document.querySelector("[data-vista-prueba]");

if (vistaPrueba && window.self !== window.top) {
  // Dentro del celular no se muestra otro botón
  vistaPrueba.remove();
} else if (vistaPrueba) {
  const botonVista = vistaPrueba.querySelector(".vista-prueba__boton");
  const textoBoton = vistaPrueba.querySelector("[data-vista-texto]");
  const capa = vistaPrueba.querySelector(".vista-prueba__capa");
  const pantalla = vistaPrueba.querySelector(".vista-prueba__pantalla");

  /* ---------- Ver en celular ---------- */
  function verEnCelular() {
    capa.hidden = false;
    botonVista.setAttribute("aria-expanded", "true");
    textoBoton.textContent = "Ver en computador";
    document.body.style.overflow = "hidden";
    pantalla.src = window.location.href;
  }

  /* ---------- Ver en computador ---------- */
  function verEnComputador() {
    // La página que quedó abierta dentro del celular
    let paginaCelular = "";
    try {
      paginaCelular = pantalla.contentWindow.location.href;
    } catch (error) {
      paginaCelular = "";
    }

    capa.hidden = true;
    botonVista.setAttribute("aria-expanded", "false");
    textoBoton.textContent = "Ver en celular";
    document.body.style.overflow = "";
    pantalla.src = "about:blank";

    // Si se navegó dentro del celular, se abre esa página en el computador
    if (paginaCelular && paginaCelular !== "about:blank" && paginaCelular !== window.location.href) {
      window.location.href = paginaCelular;
    }
  }

  botonVista.addEventListener("click", function () {
    if (capa.hidden) {
      verEnCelular();
    } else {
      verEnComputador();
    }
  });

  document.addEventListener("keydown", function (evento) {
    if (evento.key === "Escape" && !capa.hidden) {
      verEnComputador();
    }
  });
}
