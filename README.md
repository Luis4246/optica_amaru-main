# Óptica Amaru · Sistema de pedidos de lentes

Aplicación web (mobile-first) para gestionar pedidos, convenios y entregas de lentes de Óptica Amaru.
Proyecto Integrado · INACAP Calama · Equipo: Elizabeth Conde, Guido Cortes y Jorge González.

- **Tecnología:** Python 3.12 o 3.13 · Django 5.2 LTS (patrón MVT) · MariaDB 10.5 o superior (el equipo usa 11.4)
- **Metodología:** Scrumban · tablero en Trello: https://trello.com/b/0xcJCM69/proyecto-integrado
- **Convenciones de código:** ver [CONVENCIONES.md](CONVENCIONES.md) (todo en español)

---

## 1. Requisitos previos

Para la instancia AWS con IP elástica y MariaDB RDS, ver [Despliegue en EC2](DESPLIEGUE_EC2.md) y crear `.env` con el formato guardado por el equipo.

Para almacenar recetas en S3 y agregar datos ficticios conservando los existentes,
ver [S3 y datos de muestra](S3_Y_DATOS_DE_MUESTRA.md). No importar el SQL original
sobre una base con datos que deban conservarse.

1. **Python 3.12 o 3.13** (al instalar, marcar "Add Python to PATH").
2. **XAMPP** con MariaDB **10.5 o superior** encendido (en phpMyAdmin → "Servidor de base de datos" se ve la versión; el XAMPP original trae 10.4 y hay que actualizarlo).
3. **Git** y **Visual Studio Code**.

> Guarden el proyecto **fuera de OneDrive** (por ejemplo `C:\Proyectos\optica_amaru`). OneDrive sincroniza la carpeta `.git` y el entorno virtual y produce conflictos.

## 2. Instalación (primera vez)

```bash
# 1. Clonar el repositorio
git clone <link-del-repositorio>
cd optica_amaru

# 2. Crear y activar el entorno virtual
python -m venv entorno
entorno\Scripts\activate          # Windows
# source entorno/bin/activate     # Mac o Linux

# 3. Instalar las dependencias
pip install -r requisitos.txt

# 4. Crear el archivo de configuración local
# Crear .env con el formato guardado por el equipo; las plantillas se eliminaron.
```

5. En **phpMyAdmin** crear la base de datos `optica_amaru` con cotejamiento `utf8mb4_general_ci`.
6. Revisar en `.env` el usuario y la clave de MariaDB (en XAMPP suele ser `root` sin clave).

```bash
# 7. Crear las tablas
python manage.py migrate

# 8. Crear un usuario administrador (pide RUT, correo y contraseña)
python manage.py createsuperuser

# 9. Levantar el servidor
python manage.py runserver
```

Abrir http://127.0.0.1:8000/

## 3. Páginas disponibles

| Ruta | Página |
|---|---|
| `/` | Ingreso del cliente |
| `/ingresar/personal/` | Ingreso del personal |
| `/registro/` | Crear cuenta |
| `/datos-personales/` | Toma de conocimiento Ley N° 21.719 |
| `/cliente/inicio/` | Menú inicial del cliente |
| `/trabajador/inicio/` | Panel del trabajador |
| `/gerencia/inicio/` | Panel de gerencia |
| `/personal/cuentas/` | Cuentas del personal |
| `/catalogo/` | Catálogo |
| `/contacto/` | Contáctanos |
| `/administracion/` | Panel de administración de Django |

## 4. Estructura del proyecto

```
optica_amaru/
├── configuracion/        Configuración general (settings.py, urls.py)
├── apps/                 Un módulo por área del sistema
│   ├── nucleo/           Plantilla base y redirección según el rol
│   ├── usuarios/         Usuario (RUT y rol), ingreso, registro y Ley 21.719
│   ├── personal/         Cuentas del personal (solo gerencia)
│   ├── catalogo/         Catálogo de armazones
│   └── contacto/         Sección Contáctanos
├── plantillas/           HTML (base.html, parciales y una carpeta por módulo)
├── estaticos/            CSS, JavaScript e imágenes del sitio
│   ├── css/              variables.css · base.css · componentes.css · utilidades.css
│   ├── js/               principal · modo_vista · menu_lateral · codigo_verificacion
│   └── imagenes/
├── requisitos.txt        Dependencias
├── DESPLIEGUE_EC2.md     Instrucciones para EC2 y RDS
└── manage.py
```

Los módulos de los ciclos 2 y 3 (pedidos, recetas, convenios, entregas, historial) se agregan en su ciclo con `python manage.py startapp <nombre> apps/<nombre>`.

## 5. Cómo trabajamos con Git

1. La rama `main` siempre funciona. **Nadie sube cambios directo a `main`.**
2. Antes de empezar: `git checkout main` y `git pull`.
3. Crear una rama por historia: `git checkout -b hu02-inicio-sesion`.
4. Commits pequeños, en español y en infinitivo: `git commit -m "Agregar formulario de ingreso del cliente"`.
5. Subir la rama (`git push -u origin hu02-inicio-sesion`) y abrir un *pull request* en GitHub.
6. Otro integrante revisa y aprueba el *pull request* antes de unirlo a `main` (definición de terminado).
7. Al cambiar modelos: `python manage.py makemigrations` y subir también la migración generada.

## 6. Pruebas

```bash
python manage.py test
```

## 7. Problemas comunes

- **Error al instalar `mysqlclient`:** usar Python 3.12 o 3.13 (traen instalador listo). Si sigue fallando, instalar "Microsoft C++ Build Tools".
- **`MariaDB 10.5 or later is required`:** el MariaDB de XAMPP es el antiguo (10.4); hay que actualizarlo.
- **`Access denied for user 'root'`:** revisar `BD_USUARIO` y `BD_CLAVE` en `.env`.
- **`Unknown database 'optica_amaru'`:** falta crear la base de datos en phpMyAdmin (paso 5).
