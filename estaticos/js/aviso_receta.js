/* =============================================================================
   AVISO DE RECETA VENCIDA · Óptica Amaru (inicio del cliente, HU06)

   Cómo funciona:
   - Al apretar la × el aviso se oculta y se guarda en el navegador
     (localStorage) a quiénes avisaba y cuándo se cerró.
   - Vuelve a aparecer a los 7 días, o antes si vence la receta de otra
     persona (cambia la "clave" que manda la plantilla en data-clave).
   - Si el navegador no deja guardar (modo privado, etc.), el aviso
     simplemente se sigue mostrando.
   ============================================================================= */

const avisoReceta = document.querySelector("[data-aviso-receta]");

const CLAVE_GUARDADO = "aviso-receta-cerrado";
const DIAS_OCULTO = 7;
const MS_POR_DIA = 24 * 60 * 60 * 1000;

if (avisoReceta) {
  const claveActual = avisoReceta.dataset.clave;

  /* ---------- 1. Al abrir la página: ¿lo cerró hace poco? ---------- */
  try {
    const guardado = JSON.parse(localStorage.getItem(CLAVE_GUARDADO));
    if (guardado && guardado.clave === claveActual) {
      const diasPasados = (Date.now() - guardado.fecha) / MS_POR_DIA;
      if (diasPasados < DIAS_OCULTO) {
        avisoReceta.hidden = true;
      }
    }
  } catch (error) {
    // No se pudo leer: se deja el aviso a la vista
  }

  /* ---------- 2. Botón ×: ocultar y recordar ---------- */
  const botonCerrar = avisoReceta.querySelector("[data-cerrar-aviso]");
  botonCerrar.addEventListener("click", function () {
    avisoReceta.hidden = true;
    try {
      localStorage.setItem(CLAVE_GUARDADO, JSON.stringify({
        clave: claveActual,
        fecha: Date.now(),
      }));
    } catch (error) {
      // No se pudo guardar: solo se oculta por esta vez
    }
  });
}
