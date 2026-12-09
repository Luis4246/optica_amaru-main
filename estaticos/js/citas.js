/* =============================================================================
   AGENDAR CITA · Óptica Amaru (citas/nueva.html · HU07)
   1. Al tocar un día del calendario se abre una ventana emergente (<dialog>)
      con las horas libres de ese día. Al cambiar de día se desmarca la hora
      elegida antes (para no enviar la hora de otro día).
   2. Al elegir la hora se cierra la ventana y queda el resumen
      ("Martes 17 de noviembre · 10:30") con el botón "Cambiar".
   3. La ventana se cierra con la X, con Escape o tocando el fondo.
   ============================================================================= */

const formularioCita = document.querySelector("[data-agendar]");

if (formularioCita) {
  const ventana = formularioCita.querySelector("[data-ventana-horas]");
  const textoDia = formularioCita.querySelector("[data-dia-elegido]");
  const resumen = formularioCita.querySelector("[data-resumen-hora]");
  const botonCambiar = formularioCita.querySelector("[data-cambiar-hora]");

  function diaElegido() {
    return formularioCita.querySelector("[data-dia]:checked");
  }

  function bloqueDelDia(dia) {
    return formularioCita.querySelector("[data-horas-de='" + dia.value + "']");
  }

  /* ---------- Deja visibles solo las horas del día elegido ---------- */
  function mostrarHoras() {
    const dia = diaElegido();
    formularioCita.querySelectorAll("[data-horas-de]").forEach(function (bloque) {
      bloque.hidden = !dia || bloque.dataset.horasDe !== dia.value;
    });
    if (dia) {
      textoDia.textContent = bloqueDelDia(dia).dataset.texto;
    }
  }

  /* ---------- 2. Resumen bajo "Hora" ---------- */
  function actualizarResumen() {
    const dia = diaElegido();
    const hora = formularioCita.querySelector("input[name='hora']:checked");
    if (dia && hora) {
      resumen.innerHTML = "<strong>" + bloqueDelDia(dia).dataset.texto + " · " + hora.value + "</strong>";
    } else if (dia) {
      resumen.textContent = "Falta elegir la hora del " + bloqueDelDia(dia).dataset.texto.toLowerCase() + ".";
    } else {
      resumen.textContent = "Elige un día en el calendario y luego la hora.";
    }
    botonCambiar.hidden = !dia;
    botonCambiar.textContent = hora ? "Cambiar" : "Elegir hora";
  }

  function abrirVentana() {
    mostrarHoras();
    ventana.showModal();
  }

  /* ---------- 1. Tocar un día: abre la ventana con sus horas ---------- */
  formularioCita.querySelectorAll("[data-dia]").forEach(function (dia) {
    dia.addEventListener("change", function () {
      formularioCita.querySelectorAll("input[name='hora']:checked").forEach(function (hora) {
        hora.checked = false;
      });
      actualizarResumen();
      abrirVentana();
    });
  });

  /* Tocar de nuevo el mismo día también abre la ventana */
  formularioCita.querySelectorAll(".calendario__dia").forEach(function (casilla) {
    casilla.addEventListener("click", function () {
      const radio = casilla.querySelector("[data-dia]");
      if (radio.checked && !ventana.open) {
        abrirVentana();
      }
    });
  });

  /* ---------- Elegir la hora: cierra la ventana ---------- */
  formularioCita.querySelectorAll("input[name='hora']").forEach(function (hora) {
    hora.addEventListener("change", function () {
      actualizarResumen();
      ventana.close();
    });
  });

  /* ---------- 3. Cerrar ---------- */
  formularioCita.querySelector("[data-cerrar-horas]").addEventListener("click", function () {
    ventana.close();
  });

  // Tocar el fondo oscuro (fuera del recuadro) también cierra
  ventana.addEventListener("click", function (evento) {
    if (evento.target === ventana) {
      ventana.close();
    }
  });

  botonCambiar.addEventListener("click", abrirVentana);

  /* ---------- 4. Un solo envío ----------
     Mientras sale el correo de la cita la página tarda: un segundo clic en
     "Agendar" enviaba la misma hora otra vez (y salía "ya no está disponible"). */
  formularioCita.addEventListener("submit", function () {
    const boton = formularioCita.querySelector("button[type='submit']");
    boton.disabled = true;
    boton.textContent = "Agendando…";
  });

  // Al volver con un error: muestra lo que ya había elegido
  mostrarHoras();
  actualizarResumen();
}
