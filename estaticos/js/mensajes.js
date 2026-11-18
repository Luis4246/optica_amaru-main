/* =============================================================================
   MENSAJES DEL SISTEMA · Óptica Amaru
   (los avisos verdes, rojos o naranjas de arriba: "Quedó revisada", etc.)

   Cómo funciona:
   - Cada mensaje tiene una × para cerrarlo.
   - Los de éxito e información se cierran solos a los 8 segundos. Si el
     mouse está encima, el tiempo se detiene para alcanzar a leerlo.
   - Los de error y advertencia NO se van solos: hay que leerlos.
   - Al irse no desaparecen de golpe: se deslizan a la derecha mientras se
     desvanecen, y después se cierra el espacio que ocupaban.
   ============================================================================= */

const SEGUNDOS_EN_PANTALLA = 8;

/* ---------- Cerrar un mensaje con animación ---------- */
function cerrarMensaje(mensaje) {
  if (mensaje.dataset.cerrando) {
    return;                                   // ya se está yendo
  }
  mensaje.dataset.cerrando = "1";

  // Paso 1: deslizar a la derecha y desvanecer (transición del CSS)
  mensaje.classList.add("mensaje--saliendo");

  setTimeout(function () {
    // Paso 2: cerrar el espacio de a poco (de su alto actual a 0)
    mensaje.style.height = mensaje.offsetHeight + "px";
    mensaje.offsetHeight;                     // obliga al navegador a tomar ese alto
    mensaje.classList.add("mensaje--cerrando");
    mensaje.style.height = "0px";

    // Paso 3: quitarlo de la página (y la lista si quedó vacía)
    setTimeout(function () {
      const lista = mensaje.parentElement;
      mensaje.remove();
      if (lista && lista.children.length === 0) {
        lista.remove();
      }
    }, 260);
  }, 350);
}

/* ---------- Preparar cada mensaje de la página ---------- */
document.querySelectorAll("[data-mensaje]").forEach(function (mensaje) {
  // Botón ×
  mensaje.querySelector("[data-cerrar-mensaje]").addEventListener("click", function () {
    cerrarMensaje(mensaje);
  });

  if (!mensaje.hasAttribute("data-se-cierra-solo")) {
    return;                                   // error o advertencia: se queda
  }

  // Cuenta regresiva que se detiene con el mouse encima
  let restante = SEGUNDOS_EN_PANTALLA * 1000;
  let inicio = Date.now();
  let temporizador = setTimeout(function () { cerrarMensaje(mensaje); }, restante);

  function pausar() {
    clearTimeout(temporizador);
    restante -= Date.now() - inicio;
  }

  function seguir() {
    inicio = Date.now();
    temporizador = setTimeout(function () { cerrarMensaje(mensaje); }, restante);
  }

  mensaje.addEventListener("mouseenter", pausar);
  mensaje.addEventListener("mouseleave", seguir);
});
