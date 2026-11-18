# Íconos del sitio

Íconos SVG de línea (24 × 24, color heredado con `currentColor`).
Se insertan en las plantillas con:

```django
{% include "iconos/gafas.svg" %}
```

Para agregar uno nuevo: copiar la primera línea (`<svg class="icono" ...>`) y cambiar solo los trazos de adentro.

Cada archivo lleva `xmlns="http://www.w3.org/2000/svg"` para que también se pueda abrir solo (en VS Code o el navegador). Como usan `currentColor`, al abrirlos solos se ven negros.
