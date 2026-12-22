/* =============================================================================
   PEDIDO DE EMPRESA · Óptica Amaru (lista de trabajadores)

   Qué hace:
   1. "Agregar trabajador": copia la fila vacía (<template>) y le pone un
      número nuevo (t0, t1, t2...) a sus campos.
   2. La × de cada fila la quita con una pequeña animación.
   3. Al elegir el armazón, llena las listas de color y talla de esa fila
      y muestra su foto y precio. Al elegir el color, las tallas que no hay
      en ese color quedan apagadas (no se pueden elegir).
   4. Numera las filas (Trabajador 1, 2, 3...) y cuenta los lentes.
   5. Muestra el nombre del archivo de la receta al elegirlo.
   ============================================================================= */

const formularioEmpresa = document.querySelector("[data-pedido-empresa]");

if (formularioEmpresa) {
  const lista = formularioEmpresa.querySelector("[data-lista-trabajadores]");
  const plantilla = document.getElementById("plantilla-trabajador");
  const contador = formularioEmpresa.querySelector("[data-cantidad-trabajadores]");
  const botonAgregar = formularioEmpresa.querySelector("[data-agregar-trabajador]");
  const maximo = Number(formularioEmpresa.dataset.maximo);
  const armazones = JSON.parse(document.getElementById("datos-armazones").textContent);

  // Número para la próxima fila (no se repite aunque se quiten filas)
  let siguienteIndice = 0;
  lista.querySelectorAll("[data-armazon]").forEach(function (select) {
    const indice = Number(select.name.split("-")[0].slice(1));
    siguienteIndice = Math.max(siguienteIndice, indice + 1);
  });

  /* ---------- Llenar una lista (select) con opciones ----------
     disponibles (opcional): los valores que se pueden elegir; los demás se
     muestran apagados con el texto "no hay en <color>". */
  function llenarLista(select, valores, textoVacio, disponibles, motivo) {
    const elegido = select.value || select.dataset.elegido || "";
    select.innerHTML = "";
    const vacia = document.createElement("option");
    vacia.value = "";
    vacia.textContent = textoVacio;
    select.appendChild(vacia);
    valores.forEach(function (valor) {
      const opcion = document.createElement("option");
      const hay = !disponibles || disponibles.includes(valor);
      opcion.value = valor;
      opcion.textContent = hay ? valor : valor + " · " + motivo;
      opcion.disabled = !hay;
      if (valor === elegido && hay) {
        opcion.selected = true;
      }
      select.appendChild(opcion);
    });
    select.dataset.elegido = "";
  }

  function armazonDeFila(fila) {
    return armazones.find(function (a) {
      return String(a.pk) === fila.querySelector("[data-armazon]").value;
    });
  }

  /* ---------- Tallas según el color elegido ----------
     Se ven todas las tallas del armazón, pero las que no hay en ese color
     quedan apagadas. Si la talla elegida ya no sirve, se marca la primera
     que sí hay (y si hay una sola, queda marcada). */
  function actualizarTallas(fila) {
    const armazon = armazonDeFila(fila);
    const talla = fila.querySelector("[data-talla]");
    if (!armazon) {
      return;
    }
    const color = fila.querySelector("[data-color]").value;
    if (!color) {
      llenarLista(talla, armazon.tallas, "Elige la talla");
      return;
    }
    const disponibles = armazon.combinaciones[color] || [];
    const antes = talla.value || talla.dataset.elegido || "";
    llenarLista(talla, armazon.tallas, "Elige la talla", disponibles, "no hay en " + color.toLowerCase());
    if ((antes && !disponibles.includes(antes)) || disponibles.length === 1) {
      talla.value = disponibles[0] || "";
      talla.dispatchEvent(new Event("change", { bubbles: true }));
    }
  }

  /* ---------- Colores y tallas según el armazón de la fila ---------- */
  function actualizarVariantes(fila) {
    const armazon = armazones.find(function (a) {
      return String(a.pk) === fila.querySelector("[data-armazon]").value;
    });
    const color = fila.querySelector("[data-color]");
    const talla = fila.querySelector("[data-talla]");
    mostrarArmazon(fila, armazon);
    if (!armazon) {
      llenarLista(color, [], "Primero el armazón");
      llenarLista(talla, [], "Primero el armazón");
      return;
    }
    llenarLista(color, armazon.colores, "Elige el color");
    actualizarTallas(fila);
  }

  /* ---------- Foto, modelo y precio del armazón elegido ---------- */
  function mostrarArmazon(fila, armazon) {
    const vista = fila.querySelector("[data-vista-armazon]");
    if (!armazon) {
      vista.hidden = true;
      return;
    }
    const imagen = vista.querySelector("[data-vista-img]");
    const sinFoto = vista.querySelector("[data-vista-sin-foto]");
    // Si el armazón no tiene foto se ve el ícono de lentes
    imagen.hidden = !armazon.foto;
    sinFoto.hidden = Boolean(armazon.foto);
    if (armazon.foto) {
      imagen.src = armazon.foto;
      imagen.alt = "Armazón " + armazon.modelo;
    }
    vista.querySelector("[data-vista-modelo]").textContent = armazon.modelo;
    vista.querySelector("[data-vista-precio]").textContent = armazon.tipo + " · " + armazon.precio_clp;
    vista.hidden = false;
  }

  /* ---------- Numerar filas y contar lentes ---------- */
  function renumerar() {
    const filas = lista.querySelectorAll("[data-trabajador]");
    filas.forEach(function (fila, posicion) {
      fila.querySelector("[data-numero-trabajador]").textContent = posicion + 1;
    });
    contador.textContent = filas.length;
    botonAgregar.disabled = filas.length >= maximo;
  }

  /* ---------- Agregar un trabajador ---------- */
  botonAgregar.addEventListener("click", function () {
    const html = plantilla.innerHTML.replaceAll("__N__", siguienteIndice);
    siguienteIndice += 1;
    lista.insertAdjacentHTML("beforeend", html);
    const nueva = lista.lastElementChild;
    renumerar();
    nueva.querySelector("input").focus();
  });

  /* ---------- Clics dentro de la lista: quitar un trabajador ---------- */
  lista.addEventListener("click", function (evento) {
    const boton = evento.target.closest("[data-quitar-trabajador]");
    if (!boton) {
      return;
    }
    const fila = boton.closest("[data-trabajador]");
    fila.classList.add("trabajador--saliendo");
    setTimeout(function () {
      fila.remove();
      renumerar();
    }, 200);
  });

  /* ---------- Cambios dentro de la lista ---------- */
  lista.addEventListener("change", function (evento) {
    // Armazón elegido: sus colores y tallas
    if (evento.target.matches("[data-armazon]")) {
      actualizarVariantes(evento.target.closest("[data-trabajador]"));
    }
    // Color elegido: se apagan las tallas que no hay en ese color
    if (evento.target.matches("[data-color]")) {
      actualizarTallas(evento.target.closest("[data-trabajador]"));
    }
    // Receta elegida: mostrar el nombre del archivo
    if (evento.target.matches(".subir-archivo__campo") && evento.target.files.length > 0) {
      const etiqueta = lista.querySelector('label[for="' + evento.target.id + '"] strong');
      if (etiqueta) {
        etiqueta.textContent = evento.target.files[0].name;
      }
    }
  });

  /* ---------- Al abrir la página ---------- */
  lista.querySelectorAll("[data-trabajador]").forEach(actualizarVariantes);
  renumerar();
}
