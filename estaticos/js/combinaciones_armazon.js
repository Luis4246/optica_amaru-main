/* =============================================================================
   COLOR Y TALLA DEL ARMAZÓN · Óptica Amaru
   (pedidos/solicitar_lente.html, paso 2)

   No todos los colores vienen en todas las tallas. Al elegir un color, las
   tallas que no existen en ese color (o no tienen stock) quedan apagadas y,
   si la talla marcada ya no sirve, se marca la primera que sí hay.

   Los datos vienen de la vista (datos_armazon) en
   <script id="combinaciones-armazon">: {"Negro": ["M", "L"], ...}.
   El servidor vuelve a revisar la combinación al enviar.
   ============================================================================= */

(function iniciarCombinaciones() {
  "use strict";

  const datos = document.getElementById("combinaciones-armazon");
  if (!datos) return;

  const combinaciones = JSON.parse(datos.textContent);
  const colores = document.querySelectorAll("[data-color]");
  const tallas = document.querySelectorAll("[data-talla]");
  const aviso = document.querySelector("[data-tallas-aviso]");

  function actualizar() {
    const color = document.querySelector("[data-color]:checked");
    if (!color) return;
    const disponibles = combinaciones[color.value] || [];
    let marcada = null;

    tallas.forEach(function (talla) {
      const hay = disponibles.includes(talla.value);
      talla.disabled = !hay;
      talla.closest(".ficha").classList.toggle("ficha--agotada", !hay);
      if (!hay) {
        talla.checked = false;
      } else if (talla.checked) {
        marcada = talla;
      }
    });

    // La talla marcada no existe en este color: se marca la primera que sí hay
    if (!marcada) {
      const primera = Array.from(tallas).find(function (talla) { return !talla.disabled; });
      if (primera) primera.checked = true;
    }

    if (aviso) {
      const faltan = tallas.length - disponibles.length;
      aviso.hidden = faltan === 0;
      aviso.textContent = "En " + color.value.toLowerCase() + " hay talla " + disponibles.join(", ") + ".";
    }
  }

  colores.forEach(function (color) {
    color.addEventListener("change", actualizar);
  });
  actualizar();
})();
