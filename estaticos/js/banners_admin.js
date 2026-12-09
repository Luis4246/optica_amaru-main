/* =============================================================================
   BANNERS (gerencia) · Óptica Amaru
   Vista previa del recuadro del mosaico en el formulario de cada banner
   (catalogo/_ajuste_banner.html): muestra la imagen elegida y cambia al
   elegir "cómo se ve la imagen" (llenar o completa) y "al recortar, mostrar"
   (arriba, al centro o abajo). Usa las mismas clases que ve el cliente.
   ============================================================================= */

document.querySelectorAll("[data-ajuste-banner]").forEach(function (ajuste) {
  const formulario = ajuste.closest("form");
  const imagen = ajuste.querySelector("[data-vista-imagen]");
  const fondo = ajuste.querySelector("[data-vista-fondo]");
  const vacio = ajuste.querySelector("[data-vista-vacio]");
  const archivo = formulario.querySelector('input[type="file"]');
  const modo = formulario.querySelector('select[name$="ajuste"]');
  const enfoque = formulario.querySelector('select[name$="enfoque"]');

  function actualizar() {
    imagen.className = "mosaico__imagen banners__imagen--" + modo.value + " banners__imagen--" + enfoque.value;
    // Con la imagen completa no se recorta nada: el enfoque no cambia nada
    enfoque.disabled = modo.value === "completa";
  }

  // Imagen recién elegida: se muestra sin subirla todavía
  archivo.addEventListener("change", function () {
    if (archivo.files.length) {
      imagen.src = fondo.src = URL.createObjectURL(archivo.files[0]);
      imagen.hidden = fondo.hidden = false;
      vacio.hidden = true;
    }
  });
  modo.addEventListener("change", actualizar);
  enfoque.addEventListener("change", actualizar);
  // Un campo deshabilitado no se envía: se habilita antes de guardar
  formulario.addEventListener("submit", function () { enfoque.disabled = false; });
  actualizar();
});
