/* =============================================================================
   LISTAS DESPLEGABLES PROPIAS · Óptica Amaru
   La lista que abre el navegador en un <select> es una ventana del sistema:
   sale gris, con otra letra y distinta en cada navegador (en Chrome nuevo se
   podía pintar con CSS, pero en Firefox, Safari o un Chrome antiguo no).
   Este archivo cambia cada <select class="formulario__control"> por una lista
   con el diseño del sitio (componentes.css, .lista-desplegable):
   - la opción elegida en naranja con un check,
   - las opciones deshabilitadas (ej.: tallas que no hay en ese color) se ven
     en gris tachado y no se pueden elegir,
   - se abre hacia arriba si abajo no cabe,
   - con teclado: flechas, Inicio/Fin, Enter o Espacio para elegir, Esc para
     cerrar y una letra para saltar a la opción que empieza con ella.
   El <select> sigue en la página (oculto) con el mismo name e id: el
   formulario envía lo mismo y el resto del JavaScript no cambia. Si otro JS
   cambia sus opciones (ej.: los colores al elegir un armazón), la lista se
   actualiza sola. Para dejar un select normal: data-sin-lista.
   ============================================================================= */

(function () {
  "use strict";

  const SELECTOR = "select.formulario__control:not([multiple]):not([data-sin-lista])";
  const FLECHA = '<svg xmlns="http://www.w3.org/2000/svg" class="lista-desplegable__flecha" width="20" height="20" ' +
    'viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" ' +
    'stroke-linejoin="round" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg>';
  let contador = 0;
  let abierta = null;          // la lista que está a la vista (solo una)

  // ----- Texto del botón y estado (lo que muestra la lista cerrada) -----
  function pintarBoton(estado) {
    const { select, boton } = estado;
    const opcion = select.options[select.selectedIndex];
    boton.querySelector(".lista-desplegable__texto").textContent = opcion ? opcion.textContent.trim() : "";
    // Sin elegir (opción vacía tipo "Elige el color"): texto en gris
    boton.classList.toggle("lista-desplegable__boton--vacio", !opcion || opcion.value === "");
    boton.disabled = select.disabled;
    // Mismas clases y avisos de error que tenía el select
    boton.className = boton.className.split(" ").filter(function (c) {
      return c.indexOf("lista-desplegable") === 0;
    }).concat(Array.from(select.classList).filter(function (c) {
      return c !== "lista-desplegable__nativo";
    })).join(" ");
    ["aria-invalid", "aria-describedby", "aria-required"].forEach(function (atributo) {
      if (select.hasAttribute(atributo)) {
        boton.setAttribute(atributo, select.getAttribute(atributo));
      } else {
        boton.removeAttribute(atributo);
      }
    });
  }

  function cerrar(devolverFoco) {
    if (!abierta) {
      return;
    }
    const estado = abierta;
    abierta = null;
    estado.panel.remove();
    estado.boton.setAttribute("aria-expanded", "false");
    estado.boton.removeAttribute("aria-activedescendant");
    if (devolverFoco) {
      estado.boton.focus({ preventScroll: true });
    }
  }

  function elegir(estado, indice) {
    const { select } = estado;
    const opcion = select.options[indice];
    if (!opcion || opcion.disabled) {
      return;
    }
    const cambio = select.selectedIndex !== indice;
    select.selectedIndex = indice;
    cerrar(true);
    pintarBoton(estado);
    if (cambio) {
      // Avisa al resto del JavaScript (ej.: área del convenio, colores del armazón)
      select.dispatchEvent(new Event("input", { bubbles: true }));
      select.dispatchEvent(new Event("change", { bubbles: true }));
    }
  }

  // ----- La opción resaltada (con el teclado o el mouse) -----
  function resaltar(estado, indice) {
    estado.activa = indice;
    estado.panel.querySelectorAll(".lista-desplegable__opcion").forEach(function (item) {
      const es = Number(item.dataset.indice) === indice;
      item.classList.toggle("lista-desplegable__opcion--activa", es);
      if (es) {
        estado.boton.setAttribute("aria-activedescendant", item.id);
        item.scrollIntoView({ block: "nearest" });
      }
    });
  }

  // Siguiente opción que se puede elegir (paso +1 o -1)
  function siguiente(estado, desde, paso) {
    const opciones = estado.select.options;
    for (let i = desde + paso; i >= 0 && i < opciones.length; i += paso) {
      if (!opciones[i].disabled && !opciones[i].hidden) {
        return i;
      }
    }
    return desde;
  }

  // ----- Dónde se abre: abajo, o arriba si abajo no cabe -----
  function ubicar(estado) {
    const caja = estado.envoltura.getBoundingClientRect();
    const alto = estado.panel.offsetHeight;
    const cabecera = document.querySelector(".cabecera, header");
    const tope = cabecera ? cabecera.getBoundingClientRect().bottom : 0;
    const abajo = window.innerHeight - caja.bottom;
    const arriba = caja.top - tope;
    estado.panel.classList.toggle("lista-desplegable__panel--arriba", abajo < alto + 12 && arriba > abajo);
  }

  function abrir(estado) {
    cerrar(false);
    const { select, boton, envoltura } = estado;
    const panel = document.createElement("ul");
    panel.className = "lista-desplegable__panel";
    panel.id = estado.id + "-opciones";
    panel.setAttribute("role", "listbox");
    const etiqueta = document.querySelector('label[for="' + boton.id + '"]');
    if (etiqueta) {
      panel.setAttribute("aria-label", etiqueta.textContent.trim());
    }

    Array.from(select.options).forEach(function (opcion, indice) {
      if (opcion.hidden) {
        return;
      }
      const item = document.createElement("li");
      item.className = "lista-desplegable__opcion";
      item.id = estado.id + "-op" + indice;
      item.dataset.indice = indice;
      item.setAttribute("role", "option");
      item.textContent = opcion.textContent.trim();
      if (opcion.value === "") {
        item.classList.add("lista-desplegable__opcion--vacia");
      }
      if (indice === select.selectedIndex) {
        item.classList.add("lista-desplegable__opcion--elegida");
        item.setAttribute("aria-selected", "true");
      } else {
        item.setAttribute("aria-selected", "false");
      }
      if (opcion.disabled) {
        item.classList.add("lista-desplegable__opcion--apagada");
        item.setAttribute("aria-disabled", "true");
      }
      panel.appendChild(item);
    });

    envoltura.appendChild(panel);
    boton.setAttribute("aria-expanded", "true");
    boton.setAttribute("aria-controls", panel.id);
    estado.panel = panel;
    abierta = estado;
    ubicar(estado);
    const inicial = select.options[select.selectedIndex] && !select.options[select.selectedIndex].disabled
      ? select.selectedIndex : siguiente(estado, -1, 1);
    resaltar(estado, inicial);

    // mousedown (y no click): así el botón no pierde el foco antes de elegir
    panel.addEventListener("mousedown", function (evento) {
      evento.preventDefault();
      const item = evento.target.closest(".lista-desplegable__opcion");
      if (item && !item.classList.contains("lista-desplegable__opcion--apagada")) {
        elegir(estado, Number(item.dataset.indice));
      }
    });
    panel.addEventListener("mousemove", function (evento) {
      const item = evento.target.closest(".lista-desplegable__opcion");
      if (item && !item.classList.contains("lista-desplegable__opcion--apagada") &&
          Number(item.dataset.indice) !== estado.activa) {
        resaltar(estado, Number(item.dataset.indice));
      }
    });
  }

  // ----- Teclado sobre el botón (la lista se maneja sin quitarle el foco) -----
  function teclado(estado, evento) {
    const abiertaAqui = abierta === estado;
    const tecla = evento.key;

    if (!abiertaAqui) {
      if (["ArrowDown", "ArrowUp", "Enter", " "].includes(tecla)) {
        evento.preventDefault();
        abrir(estado);
      }
      return;
    }
    if (tecla === "Escape") {
      evento.preventDefault();
      cerrar(true);
    } else if (tecla === "Tab") {
      cerrar(false);
    } else if (tecla === "Enter" || tecla === " ") {
      evento.preventDefault();
      elegir(estado, estado.activa);
    } else if (tecla === "ArrowDown" || tecla === "ArrowUp") {
      evento.preventDefault();
      resaltar(estado, siguiente(estado, estado.activa, tecla === "ArrowDown" ? 1 : -1));
    } else if (tecla === "Home" || tecla === "End") {
      evento.preventDefault();
      const n = estado.select.options.length;
      resaltar(estado, tecla === "Home" ? siguiente(estado, -1, 1) : siguiente(estado, n, -1));
    } else if (tecla.length === 1) {
      // Una letra: salta a la próxima opción que empieza con ella
      const letra = tecla.toLowerCase();
      const opciones = Array.from(estado.select.options);
      for (let paso = 1; paso <= opciones.length; paso++) {
        const i = (estado.activa + paso) % opciones.length;
        if (!opciones[i].disabled && opciones[i].textContent.trim().toLowerCase().startsWith(letra)) {
          resaltar(estado, i);
          break;
        }
      }
    }
  }

  // ----- Prepara un select -----
  function preparar(select) {
    if (select.dataset.listaPropia) {
      return;
    }
    select.dataset.listaPropia = "1";
    contador += 1;
    const id = "lista-" + (select.id || select.name || "campo") + "-" + contador;

    const envoltura = document.createElement("span");
    envoltura.className = "lista-desplegable";
    select.parentNode.insertBefore(envoltura, select);
    envoltura.appendChild(select);
    select.classList.add("lista-desplegable__nativo");
    select.tabIndex = -1;
    select.setAttribute("aria-hidden", "true");

    const boton = document.createElement("button");
    boton.type = "button";
    boton.id = id + "-boton";
    boton.className = "lista-desplegable__boton";
    boton.setAttribute("role", "combobox");
    boton.setAttribute("aria-haspopup", "listbox");
    boton.setAttribute("aria-expanded", "false");
    boton.innerHTML = '<span class="lista-desplegable__texto"></span>' + FLECHA;
    envoltura.appendChild(boton);

    // La etiqueta del campo ahora apunta al botón (clic en "Color" abre la lista)
    if (select.id) {
      document.querySelectorAll('label[for="' + select.id + '"]').forEach(function (etiqueta) {
        etiqueta.htmlFor = boton.id;
      });
    }

    const estado = { id: id, select: select, boton: boton, envoltura: envoltura, panel: null, activa: -1 };
    pintarBoton(estado);

    boton.addEventListener("click", function () {
      if (abierta === estado) {
        cerrar(true);
      } else {
        abrir(estado);
      }
    });
    boton.addEventListener("keydown", function (evento) { teclado(estado, evento); });
    boton.addEventListener("blur", function () {
      if (abierta === estado) {
        cerrar(false);
      }
    });
    // Si algo enfoca el select oculto (ej.: un error), el foco pasa al botón
    select.addEventListener("focus", function () { boton.focus(); });
    select.addEventListener("change", function () { pintarBoton(estado); });
    if (select.form) {
      select.form.addEventListener("reset", function () { setTimeout(function () { pintarBoton(estado); }); });
    }
    // Otro JS cambió las opciones, la elegida o el estado: se vuelve a pintar
    new MutationObserver(function () {
      pintarBoton(estado);
      if (abierta === estado) {
        abrir(estado);
      }
    }).observe(select, { childList: true, subtree: true, attributes: true, characterData: true,
      attributeFilter: ["disabled", "selected", "class", "aria-invalid", "label"] });
  }

  document.querySelectorAll(SELECTOR).forEach(preparar);

  // Selects que aparecen después (ej.: "Agregar trabajador" en el pedido de empresa)
  new MutationObserver(function (cambios) {
    cambios.forEach(function (cambio) {
      cambio.addedNodes.forEach(function (nodo) {
        if (nodo.nodeType !== 1) {
          return;
        }
        if (nodo.matches(SELECTOR)) {
          preparar(nodo);
        }
        nodo.querySelectorAll(SELECTOR).forEach(preparar);
      });
    });
  }).observe(document.body, { childList: true, subtree: true });

  // Clic fuera de la lista: se cierra
  document.addEventListener("mousedown", function (evento) {
    if (abierta && !abierta.envoltura.contains(evento.target)) {
      cerrar(false);
    }
  });
  // Al hacer scroll o cambiar el tamaño, se vuelve a ubicar
  window.addEventListener("resize", function () { if (abierta) { ubicar(abierta); } });
})();
