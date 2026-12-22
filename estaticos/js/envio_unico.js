/* =============================================================================
   ENVÍO ÚNICO · Óptica Amaru
   (que un formulario importante se envíe una sola vez, aunque se pulse
   el botón varias veces con internet lento)

   Cómo se usa: el botón que envía lleva data-cargando con el texto que se
   muestra mientras se espera, por ejemplo:

     <button type="submit" data-cargando="Estamos creando tu pedido…">

   Al pulsarlo:
   - El botón queda deshabilitado y un segundo clic ya no envía nada.
   - Se cubre la pantalla con el aviso "Estamos creando tu pedido…" y una
     animación, para que no parezca que la página se congeló.
   - Si el botón tiene name y value (por ejemplo accion=confirmar), se
     copian a un campo oculto para que lleguen igual al servidor.

   Los otros botones del mismo formulario (por ejemplo "Enviar código")
   no muestran el aviso. El servidor también revisa los envíos repetidos
   (guardar_pedido en apps/pedidos/views.py): esto es solo la ayuda visual.
   ============================================================================= */

(function iniciarEnvioUnico() {
  "use strict";

  let pantalla = null;

  /* ---------- Pantalla de espera ---------- */
  function mostrarEspera(texto) {
    if (!pantalla) {
      pantalla = document.createElement("div");
      pantalla.className = "espera";
      pantalla.setAttribute("role", "status");
      pantalla.setAttribute("aria-live", "assertive");
      pantalla.innerHTML =
        '<div class="espera__tarjeta">' +
          '<span class="espera__animacion" aria-hidden="true"><span></span><span></span><span></span></span>' +
          '<p class="espera__texto"></p>' +
          '<p class="espera__ayuda">No cierres ni recargues esta página.</p>' +
        "</div>";
      document.body.appendChild(pantalla);
    }
    pantalla.querySelector(".espera__texto").textContent = texto;
    pantalla.classList.add("espera--visible");
  }

  function ocultarEspera() {
    if (pantalla) {
      pantalla.classList.remove("espera--visible");
    }
  }

  /* ---------- Un solo envío por formulario ---------- */
  document.addEventListener("submit", function (evento) {
    const formulario = evento.target;
    const boton = evento.submitter;

    if (formulario.dataset.enviando === "1") {
      evento.preventDefault();               // ya se está enviando: no repetir
      return;
    }
    if (!boton || !boton.dataset.cargando) {
      return;                                // este botón no necesita el aviso
    }

    formulario.dataset.enviando = "1";

    // El botón deshabilitado ya no viaja en el formulario: se copia su valor
    if (boton.name) {
      const campo = document.createElement("input");
      campo.type = "hidden";
      campo.name = boton.name;
      campo.value = boton.value;
      formulario.appendChild(campo);
    }

    formulario.querySelectorAll("button[type=submit], input[type=submit]").forEach(function (otro) {
      otro.disabled = true;
    });
    boton.classList.add("boton--cargando");
    mostrarEspera(boton.dataset.cargando);
  });

  /* ---------- Volver atrás con el navegador ----------
     Si el navegador muestra la página guardada (botón Atrás), se quita el
     aviso y se vuelven a habilitar los botones. */
  window.addEventListener("pageshow", function (evento) {
    if (!evento.persisted) {
      return;
    }
    ocultarEspera();
    document.querySelectorAll("form[data-enviando='1']").forEach(function (formulario) {
      delete formulario.dataset.enviando;
      formulario.querySelectorAll(".boton--cargando").forEach(function (boton) {
        boton.classList.remove("boton--cargando");
        boton.disabled = false;
      });
    });
  });
})();
