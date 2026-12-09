/* =============================================================================
   BANNERS · Óptica Amaru
   Mosaico de publicidad (parciales/_banners.html): un recuadro grande y dos
   chicos. Cada 5 segundos los banners avanzan un lugar: el del primer chico
   pasa al grande, y así. Cambia un recuadro tras otro (con medio segundo de
   diferencia) y la imagen nueva aparece encima de la anterior de a poco
   (fundido cruzado), sin parpadear: las imágenes se cargan antes.
   Se detiene con el mouse encima o con el foco del teclado, y no se mueve si
   la persona pidió menos movimiento en su equipo.
   ============================================================================= */

document.querySelectorAll("[data-banners]").forEach(function (mosaico) {
  const lista = mosaico.querySelector("[data-banners-lista]");
  if (!lista) {
    return;
  }
  const banners = Array.from(lista.children).map(function (li) { return li.dataset; });
  const casillas = Array.from(mosaico.querySelectorAll("[data-casilla]"));
  let primero = 0;
  let pausado = false;

  // Carga todas las imágenes antes, para que al cambiar ya estén listas
  banners.forEach(function (datos) {
    const imagen = new Image();
    imagen.src = datos.src;
  });

  // Pone el banner "datos" en una casilla: una capa nueva encima que aparece
  // de a poco; cuando ya se ve, se quita la de abajo
  function poner(casilla, datos) {
    const anterior = casilla.querySelector("[data-capa]:last-of-type");
    const capa = anterior.cloneNode(true);
    const fondo = capa.querySelector("[data-fondo]");
    const imagen = capa.querySelector("[data-imagen]");
    fondo.src = datos.src;
    imagen.src = datos.src;
    imagen.alt = datos.alt;
    imagen.className = "mosaico__imagen " + datos.clase;
    capa.classList.add("mosaico__capa--entrando");
    casilla.appendChild(capa);
    // Que el navegador la dibuje transparente primero; si no, aparece de golpe sin fundido
    capa.getBoundingClientRect();

    if (casilla.tagName === "A") {
      if (datos.href) {
        casilla.href = datos.href;
      } else {
        casilla.removeAttribute("href");
      }
    }

    // Espera a que la imagen esté lista y recién ahí la muestra
    const preparada = imagen.decode ? imagen.decode().catch(function () {}) : Promise.resolve();
    preparada.then(function () {
      requestAnimationFrame(function () {
        capa.classList.remove("mosaico__capa--entrando");
      });
      // Quita solo las capas de abajo (las anteriores): si se apretó la flecha
      // varias veces seguidas, las más nuevas quedan
      window.setTimeout(function () {
        while (capa.previousElementSibling && capa.previousElementSibling.matches("[data-capa]")) {
          capa.previousElementSibling.remove();
        }
      }, 1000);
    });
  }

  // paso: 1 = siguiente, -1 = anterior
  function avanzar(paso) {
    primero = (primero + paso + banners.length) % banners.length;
    casillas.forEach(function (casilla, n) {
      // Uno tras otro: el grande primero y luego los chicos
      window.setTimeout(function () {
        poner(casilla, banners[(primero + n) % banners.length]);
      }, n * 500);
    });
  }

  mosaico.addEventListener("mouseenter", function () { pausado = true; });
  mosaico.addEventListener("mouseleave", function () { pausado = false; });
  mosaico.addEventListener("focusin", function () { pausado = true; });
  mosaico.addEventListener("focusout", function () { pausado = false; });
  // Flechas a los lados (funcionan aunque la persona pida menos movimiento)
  mosaico.querySelectorAll("[data-banners-paso]").forEach(function (flecha) {
    flecha.hidden = false;
    flecha.addEventListener("click", function () {
      avanzar(Number(flecha.dataset.bannersPaso));
    });
  });

  // Solo rota sola si la persona no pidió menos movimiento en su equipo
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    return;
  }
  window.setInterval(function () {
    if (!pausado && !document.hidden) {
      avanzar(1);
    }
  }, 5000);
});
