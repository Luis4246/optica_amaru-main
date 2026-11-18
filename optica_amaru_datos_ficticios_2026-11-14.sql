-- =============================================================================
-- ÓPTICA AMARU · DATOS FICTICIOS (solo los datos de los modelos del proyecto)
-- Actualizado el 16-11-2026 con el código de main (commit 9ae1fcb: áreas del
-- convenio, empresa sin convenio, pago 50/50, modo invitado, graduación de la
-- receta, firma del presupuesto y datos de muestra del Ciclo 3).
--
-- ANTES DE IMPORTAR (cada integrante, en su computador):
--   1. git switch main
--      git pull
--   2. entorno\Scripts\python.exe manage.py makemigrations
--      Debe decir "No changes detected". Si crea archivos, NO los subas a git: avisa al equipo.
--   3. entorno\Scripts\python.exe manage.py migrate
--
-- IMPORTAR:
--   C:\xampp\mysql\bin\mysql.exe -u root optica_amaru < optica_amaru_datos_ficticios_2026-11-14.sql
--   (o en phpMyAdmin: seleccionar la base optica_amaru > Importar)
--
-- DESPUÉS DE IMPORTAR:
--   entorno\Scripts\python.exe manage.py reiniciar_datos_temporales
--   Los pedidos todavía NO están en la base de datos (van en un archivo temporal);
--   este comando deja los pedidos de muestra de las cuentas de prueba
--   (apps/pedidos/datos_muestra.py), que usan las recetas 1, 3, 7 y 8 de aquí.
--
-- ATENCIÓN: primero BORRA los datos que haya en estas tablas (usuarios, datos de
-- empresa, convenios y sus áreas, catálogo, contacto, cuentas para transferencia,
-- beneficiarios, clientes invitados y recetas), para que todos tengan los mismos.
-- Las sesiones abiertas también se borran: hay que volver a iniciar sesión.
--
-- Los PDF de las recetas NO van aquí: copiar la carpeta multimedia\recetas\
-- al proyecto (multimedia\recetas\ junto a manage.py). Ahora son 8 archivos.
--
-- CUENTAS (todas con la misma contraseña de siempre; se entra con el RUT):
--   11.111.111-1  gerente               22.222.222-2  trabajador
--   33.333.333-3  cliente particular    44.444.444-4  empresa sin convenio (factura)
--   55.555.555-5  cliente con convenio  77.777.777-7  cliente con convenio y áreas (NUEVO)
--   66.666.666-6  superusuario
-- Los correos son alias de la cuenta de pruebas del equipo (prueba.amaru+...@gmail.com):
-- todo lo que envíe el sistema llega a esa bandeja y no a direcciones de terceros.
-- =============================================================================

SET NAMES utf8mb4;
SET FOREIGN_KEY_CHECKS = 0;
START TRANSACTION;

-- Datos anteriores (orden: primero lo que depende de otras tablas)
DELETE FROM django_session;
DELETE FROM django_admin_log;
DELETE FROM usuarios_codigoverificacion;
DELETE FROM recetas_receta;
DELETE FROM recetas_beneficiario;
DELETE FROM recetas_clienteinvitado;
DELETE FROM catalogo_armazonvariante;
DELETE FROM catalogo_armazon;
DELETE FROM contacto_datoscontacto;
DELETE FROM pagos_datostransferencia;
DELETE FROM usuarios_datosempresa;
DELETE FROM usuarios_usuario_groups;
DELETE FROM usuarios_usuario_user_permissions;
DELETE FROM usuarios_usuario;
DELETE FROM convenios_areaconvenio;
DELETE FROM convenios_convenio;

-- Convenios: 1 vigente con 50 %, 2 vencido, 3 vigente con monto fijo y áreas (HU43)
INSERT INTO `convenios_convenio` (`id`, `empresa`, `codigo`, `vigente_hasta`, `cuotas_maximo`, `valor_descuento`, `tipo_descuento`) VALUES (1,'Empresa Vigente','PRUEBA-VIGENTE','2027-10-30',6,50,'porcentaje');
INSERT INTO `convenios_convenio` (`id`, `empresa`, `codigo`, `vigente_hasta`, `cuotas_maximo`, `valor_descuento`, `tipo_descuento`) VALUES (2,'Empresa Vencida','PRUEBA-VENCIDO','2026-09-30',6,50,'porcentaje');
INSERT INTO `convenios_convenio` (`id`, `empresa`, `codigo`, `vigente_hasta`, `cuotas_maximo`, `valor_descuento`, `tipo_descuento`) VALUES (3,'Minera Ejemplo','PRUEBA-AREAS','2027-12-31',6,30000,'monto');

-- Áreas del convenio 3: cada una con su propio descuento y cuotas (HU43)
INSERT INTO `convenios_areaconvenio` (`id`, `convenio_id`, `nombre`, `tipo_descuento`, `valor_descuento`, `cuotas_maximo`) VALUES (1,3,'Operaciones mina','porcentaje',70,6);
INSERT INTO `convenios_areaconvenio` (`id`, `convenio_id`, `nombre`, `tipo_descuento`, `valor_descuento`, `cuotas_maximo`) VALUES (2,3,'Planta','monto',40000,4);
INSERT INTO `convenios_areaconvenio` (`id`, `convenio_id`, `nombre`, `tipo_descuento`, `valor_descuento`, `cuotas_maximo`) VALUES (3,3,'Administración','porcentaje',40,3);

-- Usuarios ficticios (gerente, trabajador y clientes de prueba)
INSERT INTO `usuarios_usuario` (`id`, `password`, `last_login`, `is_superuser`, `first_name`, `last_name`, `is_staff`, `is_active`, `date_joined`, `username`, `email`, `telefono`, `domicilio`, `rol`, `tipo_cliente`, `convenio_id`, `datos_personales_leidos_en`, `datos_personales_version`, `correo_verificado_en`) VALUES (1,'pbkdf2_sha256$1000000$2Zx4ShCf5ThjUVCskDdZP3$KThWeEuMiMAMlgyYBBLfoiM7K54R9Nii2LDLxCAsHq4=','2026-11-14 22:18:57.623794',0,'Gerente','Prueba',0,1,'2026-10-30 23:12:24.553367','11.111.111-1','prueba.amaru+gerente@gmail.com','900000001','Calle Ficticia 101','gerente','',NULL,NULL,'',NULL);
INSERT INTO `usuarios_usuario` (`id`, `password`, `last_login`, `is_superuser`, `first_name`, `last_name`, `is_staff`, `is_active`, `date_joined`, `username`, `email`, `telefono`, `domicilio`, `rol`, `tipo_cliente`, `convenio_id`, `datos_personales_leidos_en`, `datos_personales_version`, `correo_verificado_en`) VALUES (2,'pbkdf2_sha256$1000000$2Zx4ShCf5ThjUVCskDdZP3$KThWeEuMiMAMlgyYBBLfoiM7K54R9Nii2LDLxCAsHq4=','2026-11-14 21:50:46.018065',0,'Trabajador','Prueba',0,1,'2026-10-30 23:12:24.553367','22.222.222-2','prueba.amaru+trabajador@gmail.com','900000002','Calle Ficticia 102','trabajador','',NULL,NULL,'',NULL);
INSERT INTO `usuarios_usuario` (`id`, `password`, `last_login`, `is_superuser`, `first_name`, `last_name`, `is_staff`, `is_active`, `date_joined`, `username`, `email`, `telefono`, `domicilio`, `rol`, `tipo_cliente`, `convenio_id`, `datos_personales_leidos_en`, `datos_personales_version`, `correo_verificado_en`) VALUES (3,'pbkdf2_sha256$1000000$2Zx4ShCf5ThjUVCskDdZP3$KThWeEuMiMAMlgyYBBLfoiM7K54R9Nii2LDLxCAsHq4=','2026-11-14 22:01:29.438187',0,'Cliente','Particular',0,1,'2026-10-30 23:12:24.553367','33.333.333-3','prueba.amaru+particular@gmail.com','900000003','Calle Ficticia 103','cliente','particular',NULL,'2026-11-14 20:03:37.034281','1','2026-11-14 20:00:48.335274');
INSERT INTO `usuarios_usuario` (`id`, `password`, `last_login`, `is_superuser`, `first_name`, `last_name`, `is_staff`, `is_active`, `date_joined`, `username`, `email`, `telefono`, `domicilio`, `rol`, `tipo_cliente`, `convenio_id`, `datos_personales_leidos_en`, `datos_personales_version`, `correo_verificado_en`) VALUES (4,'pbkdf2_sha256$1000000$2Zx4ShCf5ThjUVCskDdZP3$KThWeEuMiMAMlgyYBBLfoiM7K54R9Nii2LDLxCAsHq4=','2026-11-14 21:47:03.484650',0,'Cliente','Empresa',0,1,'2026-10-30 23:12:24.553367','44.444.444-4','prueba.amaru+empresa@gmail.com','900000004','Calle Ficticia 104','cliente','empresa',NULL,NULL,'','2026-11-14 20:00:48.335274');
INSERT INTO `usuarios_usuario` (`id`, `password`, `last_login`, `is_superuser`, `first_name`, `last_name`, `is_staff`, `is_active`, `date_joined`, `username`, `email`, `telefono`, `domicilio`, `rol`, `tipo_cliente`, `convenio_id`, `datos_personales_leidos_en`, `datos_personales_version`, `correo_verificado_en`) VALUES (5,'pbkdf2_sha256$1000000$2Zx4ShCf5ThjUVCskDdZP3$KThWeEuMiMAMlgyYBBLfoiM7K54R9Nii2LDLxCAsHq4=','2026-11-14 20:23:19.571238',0,'Cliente','Convenio',0,1,'2026-10-30 23:12:24.553367','55.555.555-5','prueba.amaru+convenio@gmail.com','900000005','Calle Ficticia 105','cliente','convenio',1,'2026-11-14 20:22:01.905872','1','2026-11-14 20:00:48.335274');
INSERT INTO `usuarios_usuario` (`id`, `password`, `last_login`, `is_superuser`, `first_name`, `last_name`, `is_staff`, `is_active`, `date_joined`, `username`, `email`, `telefono`, `domicilio`, `rol`, `tipo_cliente`, `convenio_id`, `datos_personales_leidos_en`, `datos_personales_version`, `correo_verificado_en`) VALUES (6,'pbkdf2_sha256$1000000$n7jq3EOMn1QzFGeQWcwds1$NFp+UNn0H+gpk7AJNIMo/QcBHqSGMrbojUOPAKhljpU=','2026-11-14 21:05:51.134579',1,'Administrador','Sistema',1,1,'2026-10-30 23:22:16.691830','66.666.666-6','prueba.amaru+admin@gmail.com','','','gerente','',NULL,NULL,'',NULL);
INSERT INTO `usuarios_usuario` (`id`, `password`, `last_login`, `is_superuser`, `first_name`, `last_name`, `is_staff`, `is_active`, `date_joined`, `username`, `email`, `telefono`, `domicilio`, `rol`, `tipo_cliente`, `convenio_id`, `datos_personales_leidos_en`, `datos_personales_version`, `correo_verificado_en`) VALUES (7,'pbkdf2_sha256$1000000$2Zx4ShCf5ThjUVCskDdZP3$KThWeEuMiMAMlgyYBBLfoiM7K54R9Nii2LDLxCAsHq4=',NULL,0,'Cliente','Áreas',0,1,'2026-11-16 18:00:00.000000','77.777.777-7','prueba.amaru+areas@gmail.com','900000007','Calle Ficticia 107','cliente','convenio',3,'2026-11-16 18:00:00.000000','1','2026-11-16 18:00:00.000000');

-- Empresa sin convenio: datos para la factura de la cuenta 44.444.444-4
INSERT INTO `usuarios_datosempresa` (`id`, `usuario_id`, `rut`, `razon_social`, `giro`, `direccion`, `cargo`) VALUES (1,4,'76.123.456-0','Constructora Ejemplo SpA','Construcción de obras civiles','Av. Ficticia 2040, Calama','Encargada de prevención de riesgos');

-- Catálogo
INSERT INTO `catalogo_armazon` (`id`, `modelo`, `tipo_uso`, `certificacion`, `precio`, `foto`, `activo`) VALUES (1,'Andes','seguridad','ANSI Z87.1',32990,'',1);
INSERT INTO `catalogo_armazon` (`id`, `modelo`, `tipo_uso`, `certificacion`, `precio`, `foto`, `activo`) VALUES (2,'Atacama','seguridad','ANSI Z87.1',28990,'',1);
INSERT INTO `catalogo_armazon` (`id`, `modelo`, `tipo_uso`, `certificacion`, `precio`, `foto`, `activo`) VALUES (3,'Pacífico','optico','',45990,'',1);
INSERT INTO `catalogo_armazon` (`id`, `modelo`, `tipo_uso`, `certificacion`, `precio`, `foto`, `activo`) VALUES (4,'Austral','optico','',39990,'',1);
INSERT INTO `catalogo_armazon` (`id`, `modelo`, `tipo_uso`, `certificacion`, `precio`, `foto`, `activo`) VALUES (5,'Patagonia','optico','',52990,'',0);
INSERT INTO `catalogo_armazon` (`id`, `modelo`, `tipo_uso`, `certificacion`, `precio`, `foto`, `activo`) VALUES (6,'XAZ','seguridad','Nose',20000,'',1);
INSERT INTO `catalogo_armazonvariante` (`id`, `color`, `talla`, `stock`, `armazon_id`) VALUES (1,'Negro','M',10,1);
INSERT INTO `catalogo_armazonvariante` (`id`, `color`, `talla`, `stock`, `armazon_id`) VALUES (2,'Negro','L',6,1);
INSERT INTO `catalogo_armazonvariante` (`id`, `color`, `talla`, `stock`, `armazon_id`) VALUES (3,'Gris','M',4,1);
INSERT INTO `catalogo_armazonvariante` (`id`, `color`, `talla`, `stock`, `armazon_id`) VALUES (4,'Azul','S',5,2);
INSERT INTO `catalogo_armazonvariante` (`id`, `color`, `talla`, `stock`, `armazon_id`) VALUES (5,'Azul','M',0,2);
INSERT INTO `catalogo_armazonvariante` (`id`, `color`, `talla`, `stock`, `armazon_id`) VALUES (6,'Café','M',8,3);
INSERT INTO `catalogo_armazonvariante` (`id`, `color`, `talla`, `stock`, `armazon_id`) VALUES (7,'Negro','S',3,3);
INSERT INTO `catalogo_armazonvariante` (`id`, `color`, `talla`, `stock`, `armazon_id`) VALUES (8,'Rojo','M',0,4);
INSERT INTO `catalogo_armazonvariante` (`id`, `color`, `talla`, `stock`, `armazon_id`) VALUES (9,'Negro','L',7,5);
INSERT INTO `catalogo_armazonvariante` (`id`, `color`, `talla`, `stock`, `armazon_id`) VALUES (10,'Azul','M',20,6);

-- Datos de contacto de la óptica (HU33)
INSERT INTO `contacto_datoscontacto` (`id`, `whatsapp`, `telefono`, `telefono_2`, `instagram_usuario`, `facebook_nombre`, `facebook_enlace`, `linktree_enlace`, `direccion`, `horario_semana`, `horario_sabado`, `horario_domingo`, `actualizado_en`) VALUES (1,'+56 9 9876 1823','+56 9 9876 1823','+56 55 212 3456','opticaamaru','Óptica Amaru','https://www.facebook.com/share/19gta8rFZ4/','https://linktr.ee/amaruoptica','Calle Ficticia 500, Calama, Región de Antofagasta','10:00 a 19:00','10:00 a 14:00','Cerrado','2026-11-16 18:00:00.000000');

-- Cuentas para transferir la seña del 50 % (una activa y una desactivada)
INSERT INTO `pagos_datostransferencia` (`id`, `titular`, `rut`, `banco`, `tipo_cuenta`, `numero_cuenta`, `correo`, `activa`, `actualizado_en`) VALUES (1,'Óptica Amaru SpA','76.086.428-5','BancoEstado','Cuenta corriente','00012345678','prueba.amaru+pagos@gmail.com',1,'2026-11-16 18:00:00.000000');
INSERT INTO `pagos_datostransferencia` (`id`, `titular`, `rut`, `banco`, `tipo_cuenta`, `numero_cuenta`, `correo`, `activa`, `actualizado_en`) VALUES (2,'Óptica Amaru SpA','76.086.428-5','Banco de ejemplo','Cuenta vista','00087654321','prueba.amaru+pagos@gmail.com',0,'2026-11-16 18:00:00.000000');

-- Beneficiarios (cargas familiares, HU08)
INSERT INTO `recetas_beneficiario` (`id`, `nombre`, `rut`, `parentesco`, `titular_id`) VALUES (1,'Sofía Rojas Pérez','22.345.678-2','hijo',3);
INSERT INTO `recetas_beneficiario` (`id`, `nombre`, `rut`, `parentesco`, `titular_id`) VALUES (2,'Martín Soto Díaz','21.111.111-9','hijo',3);
INSERT INTO `recetas_beneficiario` (`id`, `nombre`, `rut`, `parentesco`, `titular_id`) VALUES (3,'Carla Vega Muñoz','18.222.222-4','conyuge',4);
INSERT INTO `recetas_beneficiario` (`id`, `nombre`, `rut`, `parentesco`, `titular_id`) VALUES (4,'Rosa Pinto Lagos','9.333.333-0','padre',5);

-- Cliente invitado: pidió sin cuenta (HU32)
INSERT INTO `recetas_clienteinvitado` (`id`, `nombres`, `apellidos`, `rut`, `correo`, `telefono`, `correo_verificado_en`, `datos_personales_version`, `datos_personales_leidos_en`, `creado_en`) VALUES (1,'Rosa','Mamani Quispe','18.765.432-7','prueba.amaru+invitada@gmail.com','+56912345678','2026-11-16 18:00:00.000000','1','2026-11-16 18:00:00.000000','2026-11-16 18:00:00.000000');

-- Recetas (HU05, HU06). La 5 ya pasó un año y sigue "por revisar": sirve para
-- probar "Marcar vencida" y su aviso por correo.
INSERT INTO `recetas_receta` (`id`, `archivo`, `nombre_original`, `fecha_emision`, `subida_en`, `estado`, `revisada_en`, `beneficiario_id`, `revisada_por_id`, `titular_id`) VALUES (1,'recetas/13b0dbd280904d558e10388feb543c0e.pdf','receta_prueba_hu05.pdf','2026-10-15','2026-11-14 21:37:59.166128','revisada','2026-11-14 21:37:59.235133',NULL,2,3);
INSERT INTO `recetas_receta` (`id`, `archivo`, `nombre_original`, `fecha_emision`, `subida_en`, `estado`, `revisada_en`, `beneficiario_id`, `revisada_por_id`, `titular_id`) VALUES (2,'recetas/88f4d6dbf81648b09c0cfbe31ecb00c9.pdf','receta_dra_morales.pdf','2026-10-05','2026-11-14 21:50:35.973370','por_revisar',NULL,NULL,NULL,4);
INSERT INTO `recetas_receta` (`id`, `archivo`, `nombre_original`, `fecha_emision`, `subida_en`, `estado`, `revisada_en`, `beneficiario_id`, `revisada_por_id`, `titular_id`) VALUES (3,'recetas/c90a70041d9d4d12b40d5b72382aa200.pdf','receta_dr_vargas.pdf','2025-12-19','2026-11-14 21:50:35.978471','por_revisar',NULL,NULL,NULL,5);
INSERT INTO `recetas_receta` (`id`, `archivo`, `nombre_original`, `fecha_emision`, `subida_en`, `estado`, `revisada_en`, `beneficiario_id`, `revisada_por_id`, `titular_id`) VALUES (4,'recetas/6c5f1b12b00c4eb8a36b4ea7eba64a76.pdf','receta_carla_vega.pdf','2026-07-17','2026-11-14 21:50:35.984232','por_revisar',NULL,3,NULL,4);
INSERT INTO `recetas_receta` (`id`, `archivo`, `nombre_original`, `fecha_emision`, `subida_en`, `estado`, `revisada_en`, `beneficiario_id`, `revisada_por_id`, `titular_id`) VALUES (5,'recetas/6d2d64a5f3d14b3286687f2c7cbd4f3f.pdf','receta_martin_soto.pdf','2025-10-10','2026-11-14 21:50:35.990745','por_revisar',NULL,2,NULL,3);
INSERT INTO `recetas_receta` (`id`, `archivo`, `nombre_original`, `fecha_emision`, `subida_en`, `estado`, `revisada_en`, `beneficiario_id`, `revisada_por_id`, `titular_id`) VALUES (6,'recetas/705baff5d9e34e0d915c05d5d12a27af.pdf','receta_rosa_pinto_2024.pdf','2025-07-02','2026-11-14 21:50:35.998414','vencida',NULL,4,NULL,5);
-- Receta de la invitada (sin titular)
INSERT INTO `recetas_receta` (`id`, `archivo`, `nombre_original`, `fecha_emision`, `subida_en`, `estado`, `revisada_en`, `beneficiario_id`, `revisada_por_id`, `titular_id`, `invitado_id`) VALUES (7,'recetas/4e1f0a9c7b2d4c6e8a3f5d7b9c1e2a40.pdf','receta_rosa_mamani.pdf','2026-09-20','2026-11-16 18:00:00.000000','por_revisar',NULL,NULL,NULL,NULL,1);
-- Receta de la cuenta con áreas (77.777.777-7), ya revisada: la usan sus pedidos
-- de muestra OA-0002 y OA-0012 (datos_muestra.py, RECETA_AREAS)
INSERT INTO `recetas_receta` (`id`, `archivo`, `nombre_original`, `fecha_emision`, `subida_en`, `estado`, `revisada_en`, `beneficiario_id`, `revisada_por_id`, `titular_id`, `invitado_id`) VALUES (8,'recetas/8a3c5e7f9b1d4f2a6c8e0b2d4f6a8c11.pdf','receta_cliente_areas.pdf','2026-04-10','2026-11-16 18:00:00.000000','revisada','2026-11-16 18:00:00.000000',NULL,2,7,NULL);
-- Graduación de las recetas 1 y 8 (ya revisadas): sale en la orden de trabajo (HU12)
UPDATE `recetas_receta` SET `od_esfera` = -1.75, `od_cilindro` = -0.50, `od_eje` = 90, `oi_esfera` = -1.25, `oi_cilindro` = -0.75, `oi_eje` = 85, `distancia_pupilar` = 62.0 WHERE `id` = 1;
UPDATE `recetas_receta` SET `od_esfera` = -0.75, `od_cilindro` = -0.25, `od_eje` = 180, `oi_esfera` = -1.00, `oi_cilindro` = NULL, `oi_eje` = NULL, `distancia_pupilar` = 64.0 WHERE `id` = 8;

COMMIT;
SET FOREIGN_KEY_CHECKS = 1;
