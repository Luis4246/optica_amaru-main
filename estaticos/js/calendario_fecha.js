/* =============================================================================
   CALENDARIO DE FECHAS · Óptica Amaru
   El calendario que abre el navegador en los campos de fecha (<input
   type="date">) no se puede pintar con CSS y sale en inglés y en azul.
   Este archivo le pone a cada campo de fecha un botón con un calendario
   propio, con los colores del sitio (componentes.css, .selector-fecha):
   - semana de lunes a domingo, meses en español,
   - el día elegido en naranja y hoy con borde,
   - respeta min y max del campo (los días fuera van en gris),
   - "Borrar" y "Hoy" abajo,
   - con teclado: flechas para moverse, Enter para elegir, Esc para cerrar.
   El campo sigue siendo el mismo <input type="date"> (mismo name e id, valor
   AAAA-MM-DD), así que los formularios y el resto del JavaScript no cambian.
   Se puede seguir escribiendo la fecha a mano. En el celular (pantalla
   táctil) se deja el calendario del teléfono, que ya es cómodo.
   Para no usarlo en un campo: data-sin-calendario.
   ============================================================================= */

(function () {
  // En pantallas táctiles queda el selector del teléfono
  if (window.matchMedia("(pointer: coarse)").matches) {
    return;
  }

  const MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
    "agosto", "septiembre", "octubre", "noviembre", "diciembre"];
  const DIAS = ["Lu", "Ma", "Mi", "Ju", "Vi", "Sá", "Do"];
  const ICONO = '<svg xmlns="http://www.w3.org/2000/svg" class="icono" width="24" height="24" viewBox="0 0 24 24" ' +
    'fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
    '<rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/></svg>';

  // ----- Fechas como texto AAAA-MM-DD (sin problemas de zona horaria) -----
  function aTexto(fecha) {
    const mes = String(fecha.getMonth() + 1).padStart(2, "0");
    const dia = String(fecha.getDate()).padStart(2, "0");
    return fecha.getFullYear() + "-" + mes + "-" + dia;
  }

  function deTexto(texto) {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(texto || "")) {
      return null;
    }
    const partes = texto.split("-").map(Number);
    return new Date(partes[0], partes[1] - 1, partes[2]);
  }

  let abierto = null;          // el calendario que está a la vista (solo uno)

  function cerrar(devolverFoco) {
    if (!abierto) {
      return;
    }
    abierto.panel.remove();
    abierto.boton.setAttribute("aria-expanded", "false");
    if (devolverFoco) {
      abierto.boton.focus();
    }
    abierto = null;
  }

  // ----- Arma el calendario de un mes -----
  function dibujar(estado) {
    const { panel, campo } = estado;
    const hoy = aTexto(new Date());
    const elegido = campo.value;
    const minimo = campo.min || "";
    const maximo = campo.max || "";
    const anio = estado.mes.getFullYear();
    const mes = estado.mes.getMonth();

    panel.querySelector(".selector-fecha__mes").textContent = MESES[mes] + " " + anio;

    const grilla = panel.querySelector(".selector-fecha__dias");
    grilla.innerHTML = "";
    // Casillas vacías hasta el primer día (lunes = 0)
    const primero = (new Date(anio, mes, 1).getDay() + 6) % 7;
    for (let i = 0; i < primero; i++) {
      grilla.appendChild(document.createElement("span"));
    }
    const total = new Date(anio, mes + 1, 0).getDate();
    for (let dia = 1; dia <= total; dia++) {
      const valor = aTexto(new Date(anio, mes, dia));
      const boton = document.createElement("button");
      boton.type = "button";
      boton.className = "selector-fecha__dia";
      boton.textContent = dia;
      boton.dataset.valor = valor;
      boton.setAttribute("aria-label", dia + " de " + MESES[mes] + " de " + anio);
      boton.tabIndex = -1;
      if (valor === hoy) {
        boton.classList.add("selector-fecha__dia--hoy");
      }
      if (valor === elegido) {
        boton.classList.add("selector-fecha__dia--elegido");
        boton.setAttribute("aria-pressed", "true");
      }
      if ((minimo && valor < minimo) || (maximo && valor > maximo)) {
        boton.disabled = true;
      }
      grilla.appendChild(boton);
    }
    // El día con foco: el enfocado, el elegido, hoy o el primero del mes
    const enfocar = grilla.querySelector('[data-valor="' + estado.foco + '"]:not(:disabled)') ||
      grilla.querySelector(".selector-fecha__dia--elegido:not(:disabled)") ||
      grilla.querySelector(".selector-fecha__dia--hoy:not(:disabled)") ||
      grilla.querySelector(".selector-fecha__dia:not(:disabled)");
    if (enfocar) {
      enfocar.tabIndex = 0;
    }
    return enfocar;
  }

  function elegir(estado, valor) {
    estado.campo.value = valor;
    // Avisa al resto del JavaScript y a la validación del formulario
    estado.campo.dispatchEvent(new Event("input", { bubbles: true }));
    estado.campo.dispatchEvent(new Event("change", { bubbles: true }));
    cerrar(true);
  }

  // ----- Dónde se abre: debajo del campo, o arriba si abajo no cabe -----
  // (así la página no salta). Si no cabe a la derecha, se alinea al borde
  // derecho del campo.
  function ubicar(panel, envoltura) {
    const campo = envoltura.getBoundingClientRect();
    const alto = panel.offsetHeight;
    const cabecera = document.querySelector(".cabecera, header");
    const tope = cabecera ? cabecera.getBoundingClientRect().bottom : 0;
    const abajo = window.innerHeight - campo.bottom;
    const arriba = campo.top - tope;
    panel.classList.toggle("selector-fecha--arriba", abajo < alto + 12 && arriba > abajo);
    panel.classList.toggle("selector-fecha--derecha",
      campo.left + panel.offsetWidth > document.documentElement.clientWidth);
  }

  function abrir(campo, boton, envoltura) {
    cerrar(false);
    const panel = document.createElement("div");
    panel.className = "selector-fecha";
    panel.setAttribute("role", "dialog");
    panel.setAttribute("aria-label", "Elegir fecha");
    panel.innerHTML =
      '<div class="selector-fecha__cabecera">' +
      '  <button type="button" class="selector-fecha__flecha" data-mover="-1" aria-label="Mes anterior">‹</button>' +
      '  <span class="selector-fecha__mes" aria-live="polite"></span>' +
      '  <button type="button" class="selector-fecha__flecha" data-mover="1" aria-label="Mes siguiente">›</button>' +
      "</div>" +
      '<div class="selector-fecha__semana" aria-hidden="true">' +
      DIAS.map(function (d) { return "<span>" + d + "</span>"; }).join("") + "</div>" +
      '<div class="selector-fecha__dias"></div>' +
      '<div class="selector-fecha__pie">' +
      '  <button type="button" class="selector-fecha__accion" data-borrar>Borrar</button>' +
      '  <button type="button" class="selector-fecha__accion selector-fecha__accion--hoy" data-hoy>Hoy</button>' +
      "</div>";
    envoltura.appendChild(panel);

    const base = deTexto(campo.value) || new Date();
    const estado = {
      campo: campo, boton: boton, panel: panel,
      mes: new Date(base.getFullYear(), base.getMonth(), 1),
      foco: aTexto(base),
    };
    abierto = estado;
    boton.setAttribute("aria-expanded", "true");

    const primero = dibujar(estado);
    ubicar(panel, envoltura);
    if (primero) {
      primero.focus({ preventScroll: true });       // sin mover la página
    }

    // "Hoy" solo si hoy se puede elegir
    const hoy = aTexto(new Date());
    if ((campo.min && hoy < campo.min) || (campo.max && hoy > campo.max)) {
      panel.querySelector("[data-hoy]").disabled = true;
    }

    panel.addEventListener("click", function (evento) {
      const objetivo = evento.target.closest("button");
      if (!objetivo || objetivo.disabled) {
        return;
      }
      if (objetivo.dataset.mover) {
        estado.mes.setMonth(estado.mes.getMonth() + Number(objetivo.dataset.mover));
        estado.foco = "";
        dibujar(estado);
      } else if (objetivo.dataset.valor) {
        elegir(estado, objetivo.dataset.valor);
      } else if (objetivo.hasAttribute("data-hoy")) {
        elegir(estado, hoy);
      } else if (objetivo.hasAttribute("data-borrar")) {
        elegir(estado, "");
      }
    });

    // Teclado: flechas (un día o una semana), Inicio/Fin de semana, Esc
    panel.addEventListener("keydown", function (evento) {
      if (evento.key === "Escape") {
        evento.preventDefault();
        cerrar(true);
        return;
      }
      const actual = evento.target.dataset ? evento.target.dataset.valor : null;
      const pasos = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 }[evento.key];
      if (!actual || !pasos) {
        return;
      }
      evento.preventDefault();
      const nueva = deTexto(actual);
      nueva.setDate(nueva.getDate() + pasos);
      estado.mes = new Date(nueva.getFullYear(), nueva.getMonth(), 1);
      estado.foco = aTexto(nueva);
      const enfocado = dibujar(estado);
      if (enfocado) {
        enfocado.focus({ preventScroll: true });
      }
    });
  }

  // ----- Prepara cada campo de fecha -----
  document.querySelectorAll('input[type="date"]:not([data-sin-calendario])').forEach(function (campo) {
    const envoltura = document.createElement("span");
    envoltura.className = "campo-fecha";
    campo.parentNode.insertBefore(envoltura, campo);
    envoltura.appendChild(campo);

    const boton = document.createElement("button");
    boton.type = "button";
    boton.className = "campo-fecha__boton";
    boton.setAttribute("aria-label", "Abrir calendario");
    boton.setAttribute("aria-haspopup", "dialog");
    boton.setAttribute("aria-expanded", "false");
    boton.innerHTML = ICONO;
    envoltura.appendChild(boton);

    boton.addEventListener("click", function () {
      if (abierto && abierto.campo === campo) {
        cerrar(true);
      } else {
        abrir(campo, boton, envoltura);
      }
    });
    // El atajo del navegador (Alt + flecha abajo) abre este calendario
    campo.addEventListener("keydown", function (evento) {
      if (evento.altKey && evento.key === "ArrowDown") {
        evento.preventDefault();
        abrir(campo, boton, envoltura);
      }
    });
    // Al tocar el campo, Chrome abre su propio calendario: se cambia por este
    campo.addEventListener("click", function (evento) {
      evento.preventDefault();
    });
  });

  // Clic fuera del calendario: se cierra
  document.addEventListener("mousedown", function (evento) {
    if (abierto && !evento.target.closest(".campo-fecha")) {
      cerrar(false);
    }
  });
})();
