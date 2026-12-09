# Óptica Amaru en EC2 y RDS

## Actualización con las mejoras del equipo (diciembre de 2026)

Pedidos, historiales, órdenes y lotes ahora se guardan en MariaDB. Antes de actualizar,
respaldar la base y los archivos privados; detener `optica-amaru` durante el traslado.
Conservar `.env`, el certificado de RDS, `privado/firmas/` y el bucket privado S3.

```bash
git pull --ff-only
entorno/bin/pip install -r requisitos_produccion.txt
entorno/bin/python manage.py migrate
entorno/bin/python manage.py migrar_datos_temporales --crear-titulares-inactivos
# Revisar la simulación antes de aplicar:
entorno/bin/python manage.py migrar_datos_temporales --crear-titulares-inactivos --aplicar
entorno/bin/python manage.py collectstatic --noinput
sudo cp -a estaticos_produccion/. /var/www/optica-amaru/estaticos/
sudo systemctl restart optica-amaru
```

La importación conserva los números y archiva el JSON completo en `ImportacionTemporal`.
Repetir el mismo archivo no duplica datos; otro archivo o números ocupados detienen la
operación. Titulares de ejemplos sin cuenta quedan inactivos y sin contraseña. Convenios
históricos inexistentes se crean vencidos y sin descuento vigente. Los ejemplos antiguos
sin receta real continúan sin adjunto: no se les asignan recetas ajenas. Los pagos implícitos
de esos ejemplos se identifican como históricos; no se inventan firmas de retiro.

`VISTA_PRUEBA=0` es el valor de producción cuando `MODO_DEPURACION=0`.
No ejecutar el SQL de muestra sobre la base de EC2. Las pruebas MariaDB usan una base
separada `test_...` y archivos temporales locales, sin escribir en S3.

Crear `.env` en la instancia con el formato guardado por el equipo, la IP
elástica `3.149.186.89` y el endpoint RDS de Ohio. Las plantillas se eliminaron
del proyecto. La IP elástica sirve para acceder a la web y se
mantiene mientras conserves su asignación. La conexión a la base usa siempre
el endpoint DNS de RDS, necesario también para verificar su certificado.

## 1. Preparar Ubuntu en la EC2

Después de subir el código a GitHub, clonarlo en la instancia y entrar a la
carpeta que contiene `manage.py`. GitHub es una forma de transferir el código,
no un requisito de Django ni de EC2.

```bash
sudo apt update
sudo apt install -y python3-venv python3-dev build-essential pkg-config default-libmysqlclient-dev curl nginx
python3 -m venv entorno
source entorno/bin/activate
pip install -r requisitos_produccion.txt
mkdir -p /home/ubuntu/.config/optica-amaru
curl -fsSL https://truststore.pki.rds.amazonaws.com/us-east-2/us-east-2-bundle.pem -o /home/ubuntu/.config/optica-amaru/rds-ca.pem
touch .env
chmod 600 .env
python -c 'import secrets; print(secrets.token_urlsafe(64))'
nano .env
```

Pegar el formato guardado en `.env`, poner la clave generada en `CLAVE_SECRETA`
y completar `BD_CLAVE`. Configurar `MODO_DEPURACION=0`, `USAR_SQLITE=0`,
`HOSTS_PERMITIDOS=3.149.186.89,localhost,127.0.0.1`,
`BD_SERVIDOR=optica-amaru-db.c78eiwo4i4ar.us-east-2.rds.amazonaws.com`,
`BD_PUERTO=3306` y `BD_SSL_CA=/home/ubuntu/.config/optica-amaru/rds-ca.pem`.
Confirmar `BD_NOMBRE`: `optica_amaru` es el nombre esperado por el proyecto,
pero no se ha comprobado que exista en RDS. La instancia RDS y la base de datos
son cosas distintas. Crear la base vacía con codificación `utf8mb4` si aún no
existe. `migrate` crea tablas, no la base de datos.

`BD_USUARIO=admin` corresponde a la captura; puede sustituirse por un usuario
dedicado con permisos sobre esta base. Si una contraseña contiene espacios o
`#`, encerrarla entre comillas en el `.env`. Completar también las credenciales
SMTP: sin ellas los códigos se imprimen en los registros y no llegan al cliente.
Si Ubuntu usa otro usuario, ajustar la ruta del certificado.

## 2. Comprobar RDS y preparar Django

```bash
python manage.py check
python manage.py showmigrations
python manage.py shell -c 'from django.db import connection; c = connection.cursor(); c.execute("SHOW SESSION STATUS LIKE '\''Ssl_cipher'\''"); print(c.fetchone()); c.close()'
python manage.py migrate
python manage.py collectstatic --noinput
python manage.py createsuperuser
```

`showmigrations` comprueba la conexión desde EC2. `Ssl_cipher` debe mostrar
un cifrado no vacío. La configuración usa la CA de AWS y `VERIFY_IDENTITY`,
conservando `charset` y el modo SQL estricto. No desactivar TLS para resolver
un error de conexión. Revisar certificado, credenciales y reglas de red.

En el grupo de seguridad **de RDS**, permitir TCP 3306 desde el grupo de
seguridad **de EC2**. Abrir 3306 de entrada en EC2 no permite por sí solo
que EC2 se conecte a RDS. Verificar que ambas tengan conectividad privada.
Para la web, permitir 80 y, cuando se configure HTTPS, 443 en EC2;
restringir SSH 22 a las IP de administración.

## 3. Servir la aplicación

La configuración queda preparada para Gunicorn detrás de Nginx:

```bash
gunicorn configuracion.wsgi:application --bind 127.0.0.1:8000 --workers 2
```

Este comando sirve para comprobar el arranque; configurar un servicio systemd
para mantenerlo activo tras cerrar SSH o reiniciar. Su `WorkingDirectory`
debe ser la carpeta del proyecto, y `ExecStart` debe usar el ejecutable
`entorno/bin/gunicorn` de esa carpeta. El usuario del servicio debe poder leer
el `.env` y el certificado, y escribir en `multimedia/`.

Configurar Nginx con `server_name 3.149.186.89`, un proxy a
`http://127.0.0.1:8000` y las cabeceras `Host $host` y
`X-Forwarded-Proto $scheme`. Servir `/estaticos/` desde la ruta absoluta de
`estaticos_produccion/`, generada por `collectstatic`. Nginx debe tener permiso
de lectura y acceso a esa ruta. Django no sirve estáticos con `DEBUG=False`.
La entrega de archivos de `multimedia/` también necesita configuración en
producción: las recetas y otros archivos privados deben mantener controles
de acceso, no exponerse mediante un alias público general.

El acceso inicial previsto es `http://3.149.186.89`. TLS de RDS cifra la conexión
EC2–base de datos; HTTPS del navegador se configura por separado. Antes de
utilizar datos reales, instalar un certificado web y configurar Nginx para HTTPS.
Entonces activar `FORZAR_HTTPS=1` y `CONFIAR_PROXY_HTTPS=1`, manteniendo Gunicorn
accesible solo por el proxy que sobrescribe `X-Forwarded-Proto`. Si se utiliza
un dominio, agregarlo a `HOSTS_PERMITIDOS`.

```bash
python manage.py check --deploy
```

Revisar las advertencias de HTTPS/cookies/HSTS según la configuración final.
No activar HSTS hasta comprobar que HTTPS funciona correctamente.

## 4. Antes de subir a GitHub

No subir el `.env` real, claves SSH, credenciales ni archivos de usuarios.
Las plantillas `.env` se eliminaron a petición del equipo. `.gitignore` excluye estos
archivos. Revisar los archivos preparados con `git diff --cached` antes de
confirmar. Esta carpeta no tenía un repositorio Git al preparar estos cambios.

## Referencias

- [AWS: TLS obligatorio en RDS MariaDB 11.8](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/mariadb-ssl-connections.require-ssl.html)
- [mysqlclient: opciones de conexión y TLS](https://github.com/PyMySQL/mysqlclient/blob/main/doc/user_guide.rst)

La conectividad real, el nombre de la base y las credenciales deben verificarse
en EC2; no se han ejecutado migraciones ni conexiones contra tu RDS desde el PC.
