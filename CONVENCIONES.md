# Convenciones de código · Óptica Amaru

Reglas que seguimos **todos** para que el código se vea como escrito por una sola persona.

## 1. Idioma

- Todo lo que **nosotros** nombramos va en **español**: variables, funciones, clases, campos, rutas, plantillas, clases de CSS, archivos e imágenes.
- **Sin tildes ni ñ** en nombres de código y de archivos (Python, CSS y Git las manejan mal):
  `contrasena`, `anio`, `numero_seguimiento`, `catalogo.html`.
- En los **textos que ve el usuario** sí se usan tildes y ñ: "Contraseña", "Catálogo".

### Excepciones (las exige Django o las herramientas)

No se traducen: `manage.py`, `settings.py`, `urls.py`, `models.py`, `views.py`, `admin.py`, `apps.py`, `tests.py`, `migrations/`, `__init__.py`, `README.md`, `.gitignore`, `404.html`, y los atributos propios de Django (`template_name`, `Meta`, `objects`, `verbose_name`, `email`, `is_active`, `first_name`, etc.).

## 2. Python

| Elemento | Formato | Ejemplo |
|---|---|---|
| Variables y funciones | minúsculas_con_guion_bajo | `monto_cubierto`, `calcular_cobertura()` |
| Clases y modelos | MayusculaInicial | `Pedido`, `LoteAutorizacion` |
| Vistas | funciones en minúsculas, como en clases | `def inicio_cliente(request):` |
| Constantes | MAYUSCULAS | `MAXIMO_INTENTOS = 3` |
| Pruebas | métodos `test_...` (Django lo exige) | `test_rut_invalido` |

- Cada archivo, clase y función lleva un **docstring** (`"""..."""`) que explica para qué sirve.
- Las secciones largas se separan con comentarios de bloque:
  ```python
  # -----------------------------------------------------------------------------
  # Inicio de sesión y registro (HU01, HU02)
  # -----------------------------------------------------------------------------
  ```
- Lo que falta hacer se marca con `# PENDIENTE (backend|frontend · Nombre): ...` para encontrarlo fácil. Al terminarlo, se borra o se cambia el comentario para que diga lo que hace ahora.

## 3. Rutas (URLs)

- Ruta en minúsculas con guion: `/datos-personales/`, `/cliente/inicio/`.
- Nombre de la ruta con guion bajo y con su `app_name`: `{% url 'usuarios:inicio_cliente' %}`.
- **Nunca** escribir rutas a mano en el HTML: siempre `{% url %}`.

## 4. Plantillas HTML

- Todas heredan de `base.html` con `{% extends "base.html" %}`.
- Una carpeta por módulo: `plantillas/usuarios/ingresar.html`.
- Las piezas repetidas van en `plantillas/parciales/` y empiezan con guion bajo: `_encabezado.html`.
- Comentarios de Django (`{# ... #}`), que no llegan al navegador.
- Todo formulario con `method="post"` lleva `{% csrf_token %}`.
- **Prohibido** el atributo `style="..."` y el JavaScript dentro del HTML: todo va en `estaticos/`.

## 5. CSS

- Siempre en archivos aparte dentro de `estaticos/css/`:
  - `variables.css`: colores, tipografía y espaciados (**los colores solo se cambian aquí**).
  - `base.css`: reglas generales.
  - `componentes.css`: botones, formularios, tarjetas, mensajes.
  - `utilidades.css`: clases pequeñas de apoyo.
  - Si una página necesita estilos propios: `estaticos/css/paginas/<pagina>.css` y se carga en `{% block estilos %}`.
- Los enlaces a CSS y JS llevan `?v={{ version }}` (ej.: `{% static 'css/base.css' %}?v={{ version }}`). Al cambiar estilos o scripts, subir `VERSION_ESTATICOS` en `settings.py` para que el navegador no use la versión vieja guardada en caché.
- Clases en español con el formato **bloque__elemento--variante**:
  `.tarjeta`, `.tarjeta__titulo`, `.tarjeta--destacada`.
- Usar las variables: `color: var(--color-texto);` en vez de `#1A1A1A`.
- Diseño **mobile-first**: primero el celular y luego `@media (min-width: ...)` para pantallas grandes.

## 6. JavaScript

- Archivos en `estaticos/js/`, en español y camelCase: `cambiarModoNocturno()`, `const botonAbrirMenu`.
- **JavaScript básico**: funciones con `function`, `if`, `getElementById`, `addEventListener`, `classList` y `localStorage`. Si algo se puede hacer solo con CSS o HTML, se hace sin JavaScript.
- Comentarios por sección que expliquen qué hace cada función.

## 7. Imágenes y archivos

- Minúsculas, sin tildes ni ñ, con guion bajo: `logo_optica.svg`, `icono_receta.svg`.
- Lo que suben los usuarios (recetas, fotos) va en `multimedia/` y **no** se sube a Git.

## 8. Seguridad (resumen de las reglas PS de la Evaluación 2)

- Nunca escribir claves ni datos de la base de datos en el código: van en `.env`.
- Validar siempre en el servidor, aunque el formulario ya valide en el navegador.
- Filtrar los datos por el usuario que inició sesión (un cliente nunca ve datos de otro).
- Proteger cada vista según el rol (cliente, trabajador o gerente).

## 9. Git

- Ramas por cambio: `Feature/<Nombre>/<fecha>/<descripcion>`, por ejemplo `Feature/EConde/2026-11-24/datos-garantias-citas`.
- Commits en español e infinitivo: "Agregar validación del RUT".
- Revisar el *pull request* de otro integrante antes de unirlo a `main`.
