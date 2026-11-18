# Multimedia privada en S3 y carga adicional de datos

## Crear el bucket y dar acceso a EC2

Crear un bucket S3 de uso general en Ohio (`us-east-2`) con nombre único.
Mantener **Bloquear todo el acceso público**, **ACL deshabilitadas** y cifrado
SSE-S3. Activar versionado si se desea recuperar versiones anteriores.

Crear un rol IAM para el servicio EC2 y adjuntarlo a la instancia desde
Acciones > Seguridad > Modificar rol de IAM. Si la instancia ya tiene rol,
agregar la política al rol existente. No guardar claves de acceso AWS en `.env`.
Política mínima para el bucket dedicado (sustituir NOMBRE_BUCKET):

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": ["s3:ListBucket"],
      "Resource": "arn:aws:s3:::NOMBRE_BUCKET"
    },
    {
      "Effect": "Allow",
      "Action": ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"],
      "Resource": "arn:aws:s3:::NOMBRE_BUCKET/*"
    }
  ]
}
```

## Cargar las ocho recetas existentes

Los ocho PDF de `recetas.7z` coinciden con las rutas del SQL. Se extrajeron
localmente a `privado/carga_s3/recetas/`, excluido de Git. En la consola S3,
subir la carpeta **recetas** a la raíz del bucket, conservando los nombres.
La clave debe ser `recetas/13b0dbd280904d558e10388feb543c0e.pdf`, por ejemplo,
no `recetas/recetas/...` ni solamente el nombre del PDF. No subir el `.7z`
como sustituto de los archivos extraídos. Mantener todos los objetos privados.

## Activar en EC2

Dentro del proyecto y con el entorno virtual activo:

```bash
git pull --ff-only
pip install -r requisitos_produccion.txt
nano .env
```

Agregar (con el nombre real):

```dotenv
USAR_S3=1
S3_BUCKET_MULTIMEDIA=NOMBRE_BUCKET
S3_REGION=us-east-2
```

Los FileField/ImageField del proyecto usarán S3: recetas y fotos de catálogo.
Los estáticos seguirán en Nginx. Las firmas y los pedidos temporales conservan
su almacenamiento actual; esta integración no los convierte en registros RDS.
Las recetas se sirven mediante la vista Django que comprueba el titular o rol
del personal antes de leer S3. No crear un alias Nginx público para recetas.

Comprobar que EC2 puede leer un archivo privado:

```bash
python manage.py check
python manage.py shell -c 'from django.core.files.storage import default_storage; f = default_storage.open("recetas/13b0dbd280904d558e10388feb543c0e.pdf", "rb"); print(f.read(5)); f.close()'
```

Debe imprimir `b'%PDF-'`. Luego:

```bash
sudo systemctl restart optica-amaru
```

Las nuevas subidas van a S3. Los archivos anteriores que ya estuvieran en
`multimedia/` de EC2 no se trasladan automáticamente: copiarlos al bucket
con la misma ruta relativa antes de activar S3. Para revertir el backend,
poner `USAR_S3=0` y reiniciar; los archivos nuevos de S3 no estarán en disco.

## Poblar sin borrar el administrador actual

**No ejecutar el SQL original**: elimina usuarios, sesiones y datos de negocio.
El comando alternativo usa 46 filas derivadas del SQL, genera nuevos IDs y
remapea sus relaciones. No borra ni actualiza filas existentes. Ante un
conflicto de unicidad revierte la carga completa. Realizar una copia de seguridad
de RDS antes de importar.

Primero simular (hace rollback; puede consumir números de autoincremento):

```bash
python manage.py cargar_muestra
```

Si la simulación termina correctamente, aplicar:

```bash
python manage.py cargar_muestra --aplicar
```

Las cuentas de muestra tienen contraseñas inutilizables para no publicar
cuentas con las claves conocidas del SQL. El administrador actual se conserva.
Si necesitas iniciar sesión como una cuenta de prueba, asigna una clave propia:

```bash
python manage.py changepassword '33.333.333-3'
```

No ejecutar `reiniciar_datos_temporales` después: los pedidos de muestra
utilizan IDs fijos del SQL original y no corresponden a esta carga adicional.
La carga incluye las recetas y sus relaciones, no nuevos pedidos persistentes.

Tras importar, comprobar desde el sitio que el personal puede abrir las recetas,
que otro cliente no puede abrirlas y que una nueva receta aparece en S3.
Estas comprobaciones reales requieren el bucket, rol y entorno de EC2.

Referencia: https://django-storages.readthedocs.io/en/latest/backends/amazon-S3.html
