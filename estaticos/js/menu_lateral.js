/* =============================================================================
   MENÚ LATERAL · Óptica Amaru
   Abre y cierra el menú lateral del cliente
   (plantillas/parciales/_menu_lateral_cliente.html).

   Cómo funciona:
   - Abrir: se agrega la clase "menu-abierto" a la etiqueta <html> y el CSS
     (componentes.css) hace entrar el panel desde la izquierda.
   - Cerrar: con la X, tocando el fondo oscuro o con la tecla Escape.
   ============================================================================= */

const botonAbrirMenu = document.getElementById("boton-abrir-menu");
const botonCerrarMenu = document.getElementById("boton-cerrar-menu");
const fondoMenu = document.getElementById("fondo-menu");

function abrirMenu() {
  document.documentElement.classList.add("menu-abierto");
  botonAbrirMenu.setAttribute("aria-expanded", "true");   // para lectores de pantalla
}

function cerrarMenu() {
  document.documentElement.classList.remove("menu-abierto");
  botonAbrirMenu.setAttribute("aria-expanded", "false");
}

// Solo se conecta en las páginas que tienen el menú
if (botonAbrirMenu) {
  botonAbrirMenu.addEventListener("click", abrirMenu);
  botonCerrarMenu.addEventListener("click", cerrarMenu);
  fondoMenu.addEventListener("click", cerrarMenu);

  // Tecla Escape: cierra el menú
  document.addEventListener("keydown", function (evento) {
    if (evento.key === "Escape") {
      cerrarMenu();
    }
  });
}
