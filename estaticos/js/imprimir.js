/* =============================================================================
   IMPRIMIR Y DESCARGAR PDF · Óptica Amaru
   Botones de la barra de las hojas (parciales/_barra_documento.html):
   - data-imprimir: abre el diálogo de impresión del navegador.
   - data-descargar-pdf: descarga la hoja (o las hojas, .hoja) como un PDF
     tamaño carta, sin pasar por la impresora. Usa html2pdf.js (licencia MIT,
     js/librerias/), que se carga recién al tocar el botón: pesa casi 1 MB y
     así no hace más lentas las páginas.
   ============================================================================= */

document.querySelectorAll("[data-imprimir]").forEach(function (boton) {
  boton.addEventListener("click", function () {
    window.print();
  });
});

// ----- Carga la librería una sola vez -----
let cargando = null;
function cargarLibreria(ruta) {
  if (window.html2pdf) {
    return Promise.resolve();
  }
  if (!cargando) {
    cargando = new Promise(function (listo, error) {
      const script = document.createElement("script");
      script.src = ruta;
      script.onload = listo;
      script.onerror = error;
      document.head.appendChild(script);
    });
  }
  return cargando;
}

// ----- Nombre del archivo: el indicado, o el título de la página -----
function nombreArchivo(boton) {
  const base = (boton.dataset.archivo || document.title.split("·")[0]).replace(/\(pdf\)/i, "");
  return base.trim().toLowerCase()
    .normalize("NFD").replace(/[̀-ͯ]/g, "")   // sin tildes
    .replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") + ".pdf";
}

// ----- Medidas de la página (mm, tamaño carta) -----
const ANCHO = 215.9;
const ALTO = 279.4;
const MARGEN = 6;                                    // arriba y abajo
const ALTO_UTIL = ALTO - 2 * MARGEN;

// Pone una hoja (ya dibujada en un canvas) en el PDF:
// - si cabe a lo ancho en una página, así va;
// - si le falta poco (hasta un 25 % más alta), se achica un poco para que
//   quepa en una página y no quede otra casi vacía;
// - si es mucho más larga (un informe), se corta en varias páginas.
function agregarHoja(pdf, canvas, cortes) {
  const proporcion = canvas.height / canvas.width;
  const alto = ANCHO * proporcion;
  if (alto <= ALTO_UTIL * 1.25) {
    const h = Math.min(alto, ALTO_UTIL);
    const w = h / proporcion;
    pdf.addPage();
    pdf.addImage(canvas.toDataURL("image/jpeg", 0.95), "JPEG", (ANCHO - w) / 2, MARGEN, w, h);
    return;
  }
  const porPagina = Math.floor(canvas.width * ALTO_UTIL / ANCHO);   // píxeles de canvas por página
  let y = 0;
  while (y < canvas.height - 2) {
    // Corta en el último fin de fila o párrafo que cabe (no a mitad de una fila)
    let fin = Math.min(y + porPagina, canvas.height);
    if (fin < canvas.height) {
      const posibles = cortes.filter(function (c) { return c > y + porPagina * 0.5 && c <= fin; });
      if (posibles.length) {
        fin = posibles[posibles.length - 1];
      }
    }
    const trozo = document.createElement("canvas");
    trozo.width = canvas.width;
    trozo.height = fin - y;
    const ctx = trozo.getContext("2d");
    ctx.fillStyle = "#FFFFFF";
    ctx.fillRect(0, 0, trozo.width, trozo.height);
    ctx.drawImage(canvas, 0, -y);
    pdf.addPage();
    pdf.addImage(trozo.toDataURL("image/jpeg", 0.95), "JPEG", 0, MARGEN, ANCHO, ANCHO * trozo.height / trozo.width);
    y = fin;
  }
}

// Dónde se puede cortar una hoja larga entre páginas: el final de cada fila
// de tabla, título o párrafo, en píxeles CSS desde el borde de arriba.
function puntosDeCorte(hoja) {
  const caja = hoja.getBoundingClientRect();
  return Array.from(hoja.querySelectorAll("tr, h2, h3, p, dl > div"))
    .map(function (e) { return e.getBoundingClientRect().bottom - caja.top; })
    .sort(function (a, b) { return a - b; });
}

// Dibuja una hoja con html2canvas (dentro de html2pdf). windowWidth: siempre
// el diseño de computador, aunque se descargue desde el celular. Los puntos
// de corte se miden en esa copia (onclone), que tiene el mismo diseño.
async function dibujar(hoja) {
  let medidas = { cortes: [], ancho: 1 };
  hoja.setAttribute("data-hoja-pdf", "");
  const canvas = await window.html2pdf().set({
    html2canvas: {
      scale: 2, useCORS: true, backgroundColor: "#FFFFFF", windowWidth: 1000, logging: false,
      onclone: function (copia) {
        // La última: la copia que arma html2pdf para dibujar (la primera es la de la página)
        const copias = copia.querySelectorAll("[data-hoja-pdf]");
        const igual = copias[copias.length - 1];
        if (igual) {
          medidas = { cortes: puntosDeCorte(igual), ancho: igual.getBoundingClientRect().width };
        }
      },
    },
  }).from(hoja).toCanvas().get("canvas");
  hoja.removeAttribute("data-hoja-pdf");
  const escala = canvas.width / medidas.ancho;
  return { canvas: canvas, cortes: medidas.cortes.map(function (c) { return Math.round(c * escala); }) };
}

document.querySelectorAll("[data-descargar-pdf]").forEach(function (boton) {
  const texto = boton.querySelector("[data-descargar-texto]");

  boton.addEventListener("click", async function () {
    const hojas = Array.from(document.querySelectorAll(".hoja"));
    if (!hojas.length) {
      return;
    }
    boton.disabled = true;
    texto.textContent = "Generando PDF…";
    try {
      await cargarLibreria(boton.dataset.libreria);
      // jsPDF viene dentro de html2pdf: se pide un PDF vacío, tamaño carta,
      // y se le quita su página en blanco; cada hoja agrega las suyas
      const pdf = await window.html2pdf().set({
        jsPDF: { unit: "mm", format: "letter", orientation: "portrait" },
        html2canvas: { logging: false },
      }).from("<div></div>").toPdf().get("pdf");
      for (let n = 0; n < hojas.length; n++) {
        const dibujo = await dibujar(hojas[n]);
        agregarHoja(pdf, dibujo.canvas, dibujo.cortes);
      }
      pdf.deletePage(1);
      pdf.save(nombreArchivo(boton));
    } catch (error) {
      console.error(error);
      // Aviso con el diseño del sitio (no la ventanita del navegador)
      window.mostrarMensaje("No se pudo generar el PDF. Usa Imprimir y elige \"Guardar como PDF\".", "error");
    } finally {
      boton.disabled = false;
      texto.textContent = "Descargar PDF";
    }
  });
});
