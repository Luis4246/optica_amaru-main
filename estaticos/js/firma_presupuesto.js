/* =============================================================================
   FIRMA DEL PRESUPUESTO · Óptica Amaru

   Se usa en pedidos/firmar_presupuesto.html (cliente e invitado) y en
   pedidos/personal/retiro.html (conformidad del retiro).

   - Permite elegir firma dibujada, código por correo o (en el retiro)
     el QR de la cédula.
   - Guarda el dibujo como PNG en el campo oculto.
   - Permite borrar la firma.
   - Activa el envío cuando se acepta el presupuesto y:
       * existe una firma dibujada, o
       * hay seis dígitos y el código no está marcado como vencido.

   El envío del correo y los contadores se gestionan por separado.
   La validación definitiva siempre corresponde al servidor.
   ============================================================================= */

(function iniciarFirmaPresupuesto() {
  "use strict";

  const formulario = document.querySelector("[data-firma]");
  if (!formulario) return;

  const lienzo = formulario.querySelector("[data-firma-lienzo]");
  const campoImagen = formulario.querySelector("[data-firma-imagen]");
  const botonBorrar = formulario.querySelector("[data-firma-borrar]");
  const casillaAcepto = formulario.querySelector("[data-firma-acepto]");
  const botonEnviar = formulario.querySelector("[data-firma-enviar]");
  const campoCodigo = formulario.querySelector("[data-codigo-valor]");
  const bloqueCodigo = formulario.querySelector("[data-codigo]");
  const opcionesMetodo = formulario.querySelectorAll("[data-firma-metodo]");

  if (!casillaAcepto || !botonEnviar) return;

  const pincel = lienzo ? lienzo.getContext("2d") : null;

  let dibujando = false;
  let hayFirma = false;
  let punteroActivo = null;

  function metodoElegido() {
    const seleccionado = formulario.querySelector(
      "[data-firma-metodo]:checked"
    );

    return seleccionado ? seleccionado.value : "";
  }

  function revisarBoton() {
    const metodo = metodoElegido();
    let firmado = false;

    if (metodo === "dibujo") {
      firmado = Boolean(
        hayFirma &&
        campoImagen &&
        campoImagen.value
      );
    } else if (metodo === "codigo") {
      firmado = Boolean(
        campoCodigo &&
        bloqueCodigo &&
        /^[0-9]{6}$/.test(campoCodigo.value) &&
        bloqueCodigo.dataset.vencido !== "1"
      );
    } else if (metodo === "qr") {
      // Retiro con el QR de la cédula (pedidos/personal/retiro.html):
      // js/retiro.js deja el texto leído en este campo.
      const campoQr = formulario.querySelector("[data-qr-texto]");
      firmado = Boolean(campoQr && campoQr.value.includes("RUN="));
    }

    botonEnviar.disabled = !(firmado && casillaAcepto.checked);
  }

  /* ---------- Dibujo de la firma ---------- */

  if (lienzo && pincel && campoImagen) {
    // Evita desplazar la página mientras se firma con el dedo.
    lienzo.style.touchAction = "none";

    pincel.lineWidth = 4;
    pincel.lineCap = "round";
    pincel.lineJoin = "round";
    pincel.strokeStyle = "#1A1A1A";

    function posicion(evento) {
      const medidas = lienzo.getBoundingClientRect();

      if (!medidas.width || !medidas.height) return null;

      return {
        x: (evento.clientX - medidas.left) *
          (lienzo.width / medidas.width),
        y: (evento.clientY - medidas.top) *
          (lienzo.height / medidas.height),
      };
    }

    lienzo.addEventListener("pointerdown", function (evento) {
      if (metodoElegido() !== "dibujo") return;
      if (dibujando || !evento.isPrimary) return;
      if (evento.pointerType === "mouse" && evento.button !== 0) return;

      const punto = posicion(evento);
      if (!punto) return;

      evento.preventDefault();

      dibujando = true;
      punteroActivo = evento.pointerId;

      lienzo.setPointerCapture(evento.pointerId);
      pincel.beginPath();
      pincel.moveTo(punto.x, punto.y);
    });

    lienzo.addEventListener("pointermove", function (evento) {
      if (!dibujando || evento.pointerId !== punteroActivo) return;

      const punto = posicion(evento);
      if (!punto) return;

      evento.preventDefault();

      pincel.lineTo(punto.x, punto.y);
      pincel.stroke();
      hayFirma = true;
    });

    function terminarTrazo(evento) {
      if (!dibujando) return;

      if (evento && evento.pointerId !== punteroActivo) return;

      const identificador = punteroActivo;

      dibujando = false;
      punteroActivo = null;

      if (
        identificador !== null &&
        lienzo.hasPointerCapture(identificador)
      ) {
        lienzo.releasePointerCapture(identificador);
      }

      if (hayFirma) {
        campoImagen.value = lienzo.toDataURL("image/png");
      }

      revisarBoton();
    }

    lienzo.addEventListener("pointerup", terminarTrazo);
    lienzo.addEventListener("pointercancel", terminarTrazo);
    lienzo.addEventListener("lostpointercapture", terminarTrazo);

    if (botonBorrar) {
      botonBorrar.addEventListener("click", function () {
        terminarTrazo();

        pincel.clearRect(0, 0, lienzo.width, lienzo.height);
        pincel.beginPath();

        hayFirma = false;
        campoImagen.value = "";

        revisarBoton();
      });
    }

    opcionesMetodo.forEach(function (opcion) {
      opcion.addEventListener("change", function () {
        terminarTrazo();
        revisarBoton();
      });
    });
  } else {
    opcionesMetodo.forEach(function (opcion) {
      opcion.addEventListener("change", revisarBoton);
    });
  }

  /* ---------- Aceptación y escritura del código ---------- */

  casillaAcepto.addEventListener("change", revisarBoton);

  formulario.addEventListener("input", function () {
    // Espera a que codigo_verificacion.js actualice el campo oculto.
    queueMicrotask(revisarBoton);
  });

  /* ---------- Vencimiento del código ---------- */

  if (bloqueCodigo) {
    const observadorCodigo = new MutationObserver(revisarBoton);

    observadorCodigo.observe(bloqueCodigo, {
      attributes: true,
      attributeFilter: ["data-vencido"],
    });
  }

  /* ---------- Comprobación antes de enviar ---------- */

  formulario.addEventListener("submit", function (evento) {
    const botonPulsado = evento.submitter;

    // Solicitar un código no requiere firma ni aceptación.
    if (
      botonPulsado &&
      botonPulsado.name === "accion" &&
      botonPulsado.value === "reenviar"
    ) {
      return;
    }

    revisarBoton();

    if (botonEnviar.disabled) {
      evento.preventDefault();
    }
  });

  revisarBoton();
})();