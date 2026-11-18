/* =============================================================================
   FOTO DEL ARMAZÓN · Óptica Amaru
   (plantillas/catalogo/formulario_armazon.html)

   Al elegir una foto:
   - el botón pasa a decir "Cambiar foto" y muestra el nombre del archivo;
   - la muestra en el recuadro de la izquierda antes de guardar.
   ============================================================================= */

const campoFoto = document.getElementById("id_foto");
const accionFoto = document.getElementById("accion-foto");
const nombreFoto = document.getElementById("nombre-foto");
const vistaFoto = document.getElementById("vista-foto");
const vistaFotoVacia = document.getElementById("vista-foto-vacia");

// Solo se conecta si la página tiene el campo de la foto
if (campoFoto) {
  campoFoto.addEventListener("change", function () {
    // Si cancela la ventana para elegir, no hay archivo y no se cambia nada
    if (campoFoto.files.length === 0) {
      return;
    }

    const archivo = campoFoto.files[0];
    accionFoto.textContent = "Cambiar foto";
    nombreFoto.textContent = archivo.name;

    // Crea una dirección temporal para ver la foto sin subirla todavía
    vistaFoto.src = URL.createObjectURL(archivo);
    vistaFoto.hidden = false;
    vistaFotoVacia.hidden = true;
    vistaFoto.parentElement.classList.remove("campo-foto__vista--vacia");
  });
}
