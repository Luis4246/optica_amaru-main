/* =============================================================================
   ARCHIVO ELEGIDO · Óptica Amaru
   Al elegir un archivo (receta), muestra su nombre en el botón de subir en
   vez de "Elegir foto o PDF". Sirve para cualquier .subir-archivo__campo.
   ============================================================================= */

document.querySelectorAll(".subir-archivo__campo").forEach(function (campo) {
  campo.addEventListener("change", function () {
    const boton = document.querySelector('label[for="' + campo.id + '"]');
    const texto = boton ? boton.querySelector("strong") : null;
    if (texto && campo.files.length > 0) {
      texto.textContent = campo.files.length > 1 ? campo.files.length + " archivos elegidos" : campo.files[0].name;
    }
  });
});
