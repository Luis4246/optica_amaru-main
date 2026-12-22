"""
Configuración del proyecto Óptica Amaru (Django 5.2).

Los datos privados (clave secreta y datos de la base de datos) NO se escriben
aquí: se leen del archivo .env de cada integrante con python-dotenv
(ver DESPLIEGUE_EC2.md para la instancia).
"""

import os
from pathlib import Path

from dotenv import load_dotenv
from django.core.exceptions import ImproperlyConfigured

# Carpeta principal del proyecto (donde está manage.py)
BASE_DIR = Path(__file__).resolve().parent.parent

# Cambiar esta versión cuando cambie el contenido del aviso.
VERSION_AVISO_DATOS = "1"

# Lee el archivo .env
load_dotenv(BASE_DIR / ".env")


# =============================================================================
# SEGURIDAD
# =============================================================================
SECRET_KEY = os.getenv("CLAVE_SECRETA", "solo-para-desarrollo-cambiar-en-produccion")
DEBUG = os.getenv("MODO_DEPURACION", "1") == "1"
ALLOWED_HOSTS = [
    host.strip()
    for host in os.getenv("HOSTS_PERMITIDOS", "localhost,127.0.0.1").split(",")
    if host.strip()
]
if not DEBUG and (
    len(SECRET_KEY) < 50
    or SECRET_KEY.startswith(("solo-para-desarrollo", "cambiar-por-"))
):
    raise ImproperlyConfigured("Configura una CLAVE_SECRETA aleatoria de al menos 50 caracteres.")

# Activar cuando el servidor web tenga un certificado HTTPS instalado.
USAR_HTTPS = not DEBUG and os.getenv("USAR_HTTPS", "0") == "1"
SECURE_SSL_REDIRECT = USAR_HTTPS or os.getenv("FORZAR_HTTPS", "0") == "1"
if USAR_HTTPS:
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SESSION_COOKIE_SECURE = SECURE_SSL_REDIRECT
CSRF_COOKIE_SECURE = SECURE_SSL_REDIRECT
# Solo si el proxy controlado por nosotros sobrescribe X-Forwarded-Proto.
if os.getenv("CONFIAR_PROXY_HTTPS", "0") == "1":
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")


# =============================================================================
# APLICACIONES
# =============================================================================
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Aplicaciones del proyecto (una por módulo)
    "apps.nucleo",     # Redirección al inicio según el rol
    "apps.usuarios",   # Usuario, ingreso, registro y Ley 21.719
    "apps.personal",   # Cuentas del personal de la óptica
    "apps.catalogo",   # Catálogo de armazones
    "apps.contacto",   # Sección Contáctanos
    "apps.convenios", # Sección Convenios
    "apps.pedidos",    # Pedidos del cliente (Ciclo 2)
    "apps.recetas",    # Receta del cliente (Ciclo 2)
    "apps.lotes",      # Lotes y autorización de descuento (Ciclo 2)
    "apps.pagos",      # Cuenta para transferencias de la seña del 50 %
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "configuracion.urls"
WSGI_APPLICATION = "configuracion.wsgi.application"


# =============================================================================
# PLANTILLAS (HTML)
# =============================================================================
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "plantillas"],   # carpeta con todas las plantillas
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "apps.nucleo.contexto.version_estaticos",
            ],
        },
    },
]


# =============================================================================
# BASE DE DATOS (MariaDB local o Amazon RDS)
# =============================================================================
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.mysql",
        "NAME": os.getenv("BD_NOMBRE", "optica_amaru"),
        "USER": os.getenv("BD_USUARIO", "root"),
        "PASSWORD": os.getenv("BD_CLAVE", ""),
        "HOST": os.getenv("BD_SERVIDOR", "127.0.0.1"),
        "PORT": os.getenv("BD_PUERTO", "3306"),
        "OPTIONS": {
            "charset": "utf8mb4",
            "init_command": "SET SESSION sql_mode = CONCAT(@@SESSION.sql_mode, ',STRICT_TRANS_TABLES')",
        },
    }
}

# Prueba rápida sin MariaDB: poner USAR_SQLITE=1 en el .env
if os.getenv("USAR_SQLITE") == "1":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "prueba_local.sqlite3",
        }
    }
else:
    ca_rds = os.getenv("BD_SSL_CA", "").strip()
    if ca_rds:
        ruta_ca = Path(ca_rds).expanduser()
        if not ruta_ca.is_file():
            raise ImproperlyConfigured("BD_SSL_CA debe apuntar a un certificado CA existente.")
        DATABASES["default"]["OPTIONS"].update({
            "ssl": {"ca": str(ruta_ca)},
            "ssl_mode": "VERIFY_IDENTITY",
        })
    elif DATABASES["default"]["HOST"].endswith(".rds.amazonaws.com"):
        raise ImproperlyConfigured("La conexión a RDS requiere configurar BD_SSL_CA.")

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"


# =============================================================================
# USUARIOS
# =============================================================================
# Usuario propio con RUT y rol (apps/usuarios/models.py)
AUTH_USER_MODEL = "usuarios.Usuario"

LOGIN_URL = "usuarios:ingresar"

# La sesión termina al cerrar el navegador (y dura como máximo 8 horas).
# Así, al volver a abrir la app se ve otra vez la pantalla de bienvenida.
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
SESSION_COOKIE_AGE = 60 * 60 * 8

# Reglas de las contraseñas (mínimo 8 caracteres, no muy común, no solo números)
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]


# =============================================================================
# IDIOMA Y ZONA HORARIA
# =============================================================================
LANGUAGE_CODE = "es-cl"
TIME_ZONE = "America/Santiago"
USE_I18N = True
USE_TZ = True


# =============================================================================
# ARCHIVOS ESTÁTICOS (CSS, JS e imágenes del sitio)
# =============================================================================
STATIC_URL = "estaticos/"
STATICFILES_DIRS = [BASE_DIR / "estaticos"]
STATIC_ROOT = BASE_DIR / "estaticos_produccion"

# Archivos que suben los usuarios (recetas, fotos de garantía)
MEDIA_URL = "multimedia/"
MEDIA_ROOT = BASE_DIR / "multimedia"

# S3 es opcional en desarrollo. En EC2 se autentica con el rol IAM de la instancia.
USAR_S3 = os.getenv("USAR_S3", "0") == "1"
if USAR_S3:
    bucket_multimedia = os.getenv("S3_BUCKET_MULTIMEDIA", "").strip()
    if not bucket_multimedia:
        raise ImproperlyConfigured("Configura S3_BUCKET_MULTIMEDIA al activar USAR_S3.")
    STORAGES = {
        "default": {
            "BACKEND": "storages.backends.s3.S3Storage",
            "OPTIONS": {
                "bucket_name": bucket_multimedia,
                "region_name": os.getenv("S3_REGION", "us-east-2"),
                "default_acl": None,
                "querystring_auth": True,
                "querystring_expire": 300,
                "file_overwrite": False,
                "signature_version": "s3v4",
                "object_parameters": {"ServerSideEncryption": "AES256"},
            },
        },
        "staticfiles": {
            "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
        },
    }


# =============================================================================
# VERSIÓN DE LOS ARCHIVOS CSS Y JS
# Se agrega al final de cada enlace (ej.: componentes.css?v=1) para que el
# navegador descargue el archivo nuevo y no use uno viejo guardado en caché.
# Cuando se cambien estilos o scripts, subir este número (1, 2, 3...).
# =============================================================================
VERSION_ESTATICOS = "133"

# =============================================================================
# ENVÍO DE CORREOS (códigos de verificación y de recuperación de contraseña)
# La cuenta de Gmail y su contraseña de aplicación van en el .env:
#   EMAIL_HOST_USER=correo@gmail.com
#   EMAIL_HOST_PASSWORD=contraseña-de-aplicación (16 letras, sin espacios)
# Si un computador no las tiene, los correos NO se envían: se muestran en la
# terminal donde corre el servidor (ahí se puede leer el código).
# =============================================================================
EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD", "")

if EMAIL_HOST_USER and EMAIL_HOST_PASSWORD:
    EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
else:
    EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"

EMAIL_HOST = "smtp.gmail.com"
EMAIL_PORT = 587
EMAIL_USE_TLS = True
EMAIL_USE_SSL = False
EMAIL_TIMEOUT = 20

# Remitente: la cuenta de Gmail, o una dirección de ejemplo si no hay cuenta
DEFAULT_FROM_EMAIL = f"Óptica Amaru <{EMAIL_HOST_USER or 'no-responder@opticaamaru.cl'}>"

# Funciones incorporadas en diciembre de 2026.
MOSTRAR_VISTA_PRUEBA = os.getenv("VISTA_PRUEBA", "1" if DEBUG else "0") == "1"
X_FRAME_OPTIONS = "SAMEORIGIN" if MOSTRAR_VISTA_PRUEBA else "DENY"
CARPETA_FIRMAS = BASE_DIR / "privado" / "firmas"
TEST_RUNNER = "apps.nucleo.pruebas.EjecutorPruebas"
EQUIPO_DESARROLLO = "Grupo JEG"

CARPETA_PRIVADA = BASE_DIR / "privado" / "archivos"
# REGISTRO DE EVENTOS (Evaluación 4; ISO/IEC 27002 8.15)
# Los errores 500 (con la página y el usuario), las acciones simultáneas sobre
# un pedido o una receta, los archivos alterados y los correos que no salieron
# quedan en registros/optica_amaru.log con fecha y hora, además de la terminal.
# El archivo crece hasta 1 MB y guarda 5 anteriores (optica_amaru.log.1 ...).
# =============================================================================
CARPETA_REGISTROS = BASE_DIR / "registros"
CARPETA_REGISTROS.mkdir(exist_ok=True)
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "detalle": {"format": "{asctime} {levelname} {name}: {message}", "style": "{"},
    },
    "handlers": {
        "consola": {"class": "logging.StreamHandler"},
        "archivo": {
            "class": "logging.handlers.RotatingFileHandler",
            "filename": CARPETA_REGISTROS / "optica_amaru.log",
            "maxBytes": 1024 * 1024,
            "backupCount": 5,
            "encoding": "utf-8",
            "formatter": "detalle",
            "level": "INFO",
        },
    },
    "loggers": {
        "apps": {"handlers": ["consola", "archivo"], "level": "INFO"},
        "django.request": {"handlers": ["archivo"], "level": "ERROR"},
    },
}


# =============================================================================
