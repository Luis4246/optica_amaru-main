/* =============================================================================
   RETIRO · Óptica Amaru (pedidos/personal/retiro.html y garantías · HU30)
   Leer el QR de la cédula de quien retira:
   1. Con un lector de QR (funciona como teclado): escribe el texto en el campo.
   2. Con la cámara del computador, teléfono o tablet: el botón "Escanear con
      la cámara" la abre (en alta resolución) y revisa la imagen hasta
      encontrar el QR. Usa BarcodeDetector si el navegador lo trae (Chrome en
      Android) y, si no, la librería jsQR (js/librerias/jsQR.js). Como el QR
      del carnet es chico y el plástico brilla, jsQR prueba una vez la imagen
      entera y otra vez solo el centro, y también con los colores invertidos.
   3. Con una foto del QR ("Subir o tomar una foto del QR"): en el celular
      deja elegir la cámara de fotos (más resolución que el video) o la galería.
      La foto no se sube a ningún lado: se busca el QR aquí mismo, en varios
      tamaños y en el centro, y se copia su texto al campo.
   Después muestra el RUN leído y activa "Registrar retiro" (firma_presupuesto.js).
   El backend vuelve a revisar que el RUN sea el de quien retira.
   ============================================================================= */

const bloqueQr = document.querySelector("[data-qr]");

if (bloqueQr) {
  const campoQr = bloqueQr.querySelector("[data-qr-texto]");
  const resultado = bloqueQr.querySelector("[data-qr-resultado]");
  const botonCamara = bloqueQr.querySelector("[data-qr-camara]");
  const textoBoton = bloqueQr.querySelector("[data-qr-camara-texto]");
  const video = bloqueQr.querySelector("[data-qr-video]");
  const campoFoto = bloqueQr.querySelector("[data-qr-foto]");
  const AYUDA = "Con un lector de QR conectado, haz clic aquí y escanea. También puedes pegar el texto del QR (por ejemplo, copiado desde Google Lens en el celular).";

  let camara = null;          // la cámara abierta (para poder apagarla)
  let revisar = null;         // el temporizador que busca el QR

  // Saca el RUN del enlace del QR (…docstatus?RUN=15234678-9&type=CEDULA…).
  // También acepta run= o rut= y, si no, un RUN suelto en el texto (con o sin
  // puntos). El backend comprueba el dígito verificador.
  function leerRun(texto) {
    const enlace = texto.match(/[?&](?:RUN|RUT)=([0-9.]+-[0-9kK])/i);
    const suelto = texto.match(/(?:^|[^\d.])(\d{1,2}\.?\d{3}\.?\d{3}-[\dkK])(?![\dkK])/);
    const run = enlace ? enlace[1] : (suelto ? suelto[1] : "");
    return run.replace(/\./g, "").toUpperCase();
  }

  function mostrarRun() {
    const run = leerRun(campoQr.value);
    if (run) {
      resultado.textContent = "RUN leído: " + run;
    } else if (campoQr.value.trim()) {
      // Muestra lo que se leyó, para saber qué trae ese QR
      resultado.textContent = "Ese código no trae un RUN. Se leyó: «" + campoQr.value.trim().slice(0, 80) + "». Prueba otra vez.";
    } else {
      resultado.textContent = AYUDA;
    }
    // Avisa a firma_presupuesto.js para que revise el botón
    campoQr.form.dispatchEvent(new Event("input"));
  }

  campoQr.addEventListener("input", mostrarRun);

  /* ---------- Leer el QR de la imagen de la cámara ---------- */
  // Devuelve una función que mira el video y entrega el texto del QR (o "")
  async function crearLector() {
    if ("BarcodeDetector" in window) {
      try {
        const formatos = await BarcodeDetector.getSupportedFormats();
        if (formatos.includes("qr_code")) {
          // También el código de barras PDF417 de los carnet antiguos, si el navegador lo lee
          const detector = new BarcodeDetector({
            formats: formatos.includes("pdf417") ? ["qr_code", "pdf417"] : ["qr_code"],
          });
          return async function () {
            const codigos = await detector.detect(video);
            return codigos.length ? codigos[0].rawValue : "";
          };
        }
      } catch (error) {
        // Sigue con jsQR
      }
    }
    if (window.jsQR) {
      const lienzo = document.createElement("canvas");
      const contexto = lienzo.getContext("2d", { willReadFrequently: true });
      let vuelta = 0;
      return async function () {
        const ancho = video.videoWidth;
        const alto = video.videoHeight;
        if (!ancho) {
          return "";
        }
        // Una vuelta la imagen entera; la otra, solo el centro (60 %), sin
        // achicar: con menos fondo alrededor, un QR chico se distingue mejor
        vuelta += 1;
        let x = 0, y = 0, w = ancho, h = alto;
        if (vuelta % 2 === 0) {
          w = Math.round(ancho * 0.6);
          h = Math.round(alto * 0.6);
          x = Math.round((ancho - w) / 2);
          y = Math.round((alto - h) / 2);
        }
        lienzo.width = w;
        lienzo.height = h;
        contexto.drawImage(video, x, y, w, h, 0, 0, lienzo.width, lienzo.height);
        const imagen = contexto.getImageData(0, 0, lienzo.width, lienzo.height);
        const codigo = window.jsQR(imagen.data, imagen.width, imagen.height, { inversionAttempts: "attemptBoth" });
        return codigo ? codigo.data : "";
      };
    }
    return null;
  }

  /* ---------- Abrir y apagar la cámara ---------- */
  function apagarCamara() {
    clearInterval(revisar);
    revisar = null;
    if (camara) {
      camara.getTracks().forEach(function (pista) { pista.stop(); });
      camara = null;
    }
    video.hidden = true;
    video.srcObject = null;
    textoBoton.textContent = "Escanear con la cámara";
  }

  // Un mensaje claro según por qué no se abrió la cámara
  function mensajeError(error) {
    if (error.name === "NotAllowedError") {
      return "No hay permiso para usar la cámara. Actívalo en el candado junto a la dirección de la página, o usa un lector de QR.";
    }
    if (error.name === "NotFoundError" || error.name === "OverconstrainedError") {
      return "No encontramos una cámara en este equipo. Usa un lector de QR.";
    }
    if (error.name === "NotReadableError") {
      return "Otro programa está usando la cámara. Ciérralo y prueba de nuevo.";
    }
    return "No se pudo abrir la cámara. Usa un lector de QR.";
  }

  async function abrirCamara() {
    const leer = await crearLector();
    if (!leer) {
      resultado.textContent = "Este navegador no puede leer QR con la cámara. Usa un lector de QR.";
      return;
    }
    resultado.textContent = "Abriendo la cámara… Si el navegador pregunta, permite usarla.";
    try {
      // Alta resolución y enfoque automático: el QR del carnet es chico
      camara = await navigator.mediaDevices.getUserMedia({
        video: {
          facingMode: { ideal: "environment" },
          width: { ideal: 1920 },
          height: { ideal: 1080 },
          advanced: [{ focusMode: "continuous" }],
        },
      });
    } catch (error) {
      resultado.textContent = mensajeError(error);
      return;
    }
    video.srcObject = camara;
    video.hidden = false;
    await video.play();
    textoBoton.textContent = "Detener cámara";
    resultado.textContent = "Apunta la cámara al QR de atrás de la cédula: acércala hasta que el QR se vea grande y nítido, sin reflejos de luz.";

    // Revisa la imagen cada 0,4 s hasta encontrar el QR
    revisar = setInterval(async function () {
      let texto = "";
      try {
        texto = await leer();
      } catch (error) {
        texto = "";
      }
      if (texto) {
        apagarCamara();
        campoQr.value = texto;
        mostrarRun();
      }
    }, 250);
  }

  /* ---------- Leer el QR de una foto ---------- */
  // Busca el QR en la foto: primero con BarcodeDetector (si está) y luego con
  // jsQR en varios tamaños, la foto entera y su centro. Devuelve el texto o "".
  async function leerFoto(archivo) {
    const foto = await createImageBitmap(archivo);
    if ("BarcodeDetector" in window) {
      try {
        const codigos = await new BarcodeDetector({ formats: ["qr_code"] }).detect(foto);
        if (codigos.length) {
          return codigos[0].rawValue;
        }
      } catch (error) {
        // Sigue con jsQR
      }
    }
    if (!window.jsQR) {
      return "";
    }
    const lienzo = document.createElement("canvas");
    const contexto = lienzo.getContext("2d", { willReadFrequently: true });
    const intentos = [];
    [1600, 1100, 2400, 800].forEach(function (lado) {
      intentos.push({ recorte: 1, lado: lado });        // la foto entera
      intentos.push({ recorte: 0.5, lado: lado });      // solo el centro
    });
    for (const intento of intentos) {
      const w = foto.width * intento.recorte;
      const h = foto.height * intento.recorte;
      const escala = Math.min(1, intento.lado / Math.max(w, h));
      lienzo.width = Math.round(w * escala);
      lienzo.height = Math.round(h * escala);
      contexto.drawImage(foto, (foto.width - w) / 2, (foto.height - h) / 2, w, h, 0, 0, lienzo.width, lienzo.height);
      const imagen = contexto.getImageData(0, 0, lienzo.width, lienzo.height);
      const codigo = window.jsQR(imagen.data, imagen.width, imagen.height, { inversionAttempts: "attemptBoth" });
      if (codigo) {
        return codigo.data;
      }
      // Deja respirar a la página entre un intento y otro
      await new Promise(function (listo) { setTimeout(listo, 0); });
    }
    return "";
  }

  if (campoFoto) {
    campoFoto.addEventListener("change", async function () {
      if (!campoFoto.files.length) {
        return;
      }
      apagarCamara();
      resultado.textContent = "Buscando el QR en la foto…";
      let texto = "";
      try {
        texto = await leerFoto(campoFoto.files[0]);
      } catch (error) {
        texto = "";
      }
      campoFoto.value = "";                 // así se puede elegir la misma foto otra vez
      if (texto) {
        campoQr.value = texto;
        mostrarRun();
      } else {
        resultado.textContent = "No encontramos el QR en la foto. Toma otra más de cerca, con el QR derecho, nítido y sin reflejos.";
      }
    });
  }

  // La cámara solo funciona en una página segura (https o el mismo computador)
  if (navigator.mediaDevices && navigator.mediaDevices.getUserMedia) {
    botonCamara.hidden = false;
    botonCamara.addEventListener("click", function () {
      if (camara) {
        apagarCamara();
        resultado.textContent = AYUDA;
      } else {
        abrirCamara();
      }
    });
  }

  mostrarRun();
}
