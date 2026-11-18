/* =============================================================================
   RETIRO · Óptica Amaru (pedidos/personal/retiro.html · HU30)
   Leer el QR de la cédula de quien retira:
   1. Con un lector de QR (funciona como teclado): escribe el texto en el campo.
   2. Con la cámara del teléfono o tablet: usa BarcodeDetector, que viene en
      Chrome para Android (sin librerías). Si el navegador no lo tiene, el
      botón de la cámara no se muestra.
   Después muestra el RUN leído y activa "Registrar retiro" (firma_presupuesto.js).
   El backend vuelve a revisar que el RUN sea el de quien retira.
   ============================================================================= */

const bloqueQr = document.querySelector("[data-qr]");

if (bloqueQr) {
  const campoQr = bloqueQr.querySelector("[data-qr-texto]");
  const resultado = bloqueQr.querySelector("[data-qr-resultado]");
  const botonCamara = bloqueQr.querySelector("[data-qr-camara]");
  const video = bloqueQr.querySelector("[data-qr-video]");

  // Saca el RUN del enlace del QR (…docstatus?RUN=15234678-9&type=CEDULA…)
  function leerRun(texto) {
    const busqueda = texto.match(/RUN=([0-9]+-[0-9kK])/);
    return busqueda ? busqueda[1].toUpperCase() : "";
  }

  function mostrarRun() {
    const run = leerRun(campoQr.value);
    resultado.textContent = run ? "RUN leído: " + run : "Con un lector de QR conectado, haz clic aquí y escanea.";
    // Avisa a firma_presupuesto.js para que revise el botón
    campoQr.form.dispatchEvent(new Event("input"));
  }

  campoQr.addEventListener("input", mostrarRun);

  // ----- Cámara (solo si el navegador sabe leer códigos QR) -----
  if ("BarcodeDetector" in window && navigator.mediaDevices) {
    botonCamara.hidden = false;
    const detector = new BarcodeDetector({ formats: ["qr_code"] });

    botonCamara.addEventListener("click", async function () {
      try {
        const camara = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } });
        video.srcObject = camara;
        video.hidden = false;
        await video.play();

        // Revisa la imagen de la cámara cada medio segundo hasta encontrar el QR
        const revisar = setInterval(async function () {
          const codigos = await detector.detect(video);
          if (codigos.length) {
            clearInterval(revisar);
            camara.getTracks().forEach(function (pista) { pista.stop(); });
            video.hidden = true;
            campoQr.value = codigos[0].rawValue;
            mostrarRun();
          }
        }, 500);
      } catch (error) {
        resultado.textContent = "No se pudo abrir la cámara. Usa un lector de QR.";
      }
    });
  }

  mostrarRun();
}
