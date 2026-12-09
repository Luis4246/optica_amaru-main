-- =============================================================================
-- ÓPTICA AMARU · DATOS FICTICIOS (solo los datos de los modelos del proyecto)
-- Actualizado el 16-11-2026 con el código de main (commit 9ae1fcb: áreas del
-- convenio, empresa sin convenio, pago 50/50, modo invitado, graduación de la
-- receta, firma del presupuesto y datos de muestra del Ciclo 3).
-- Actualizado el 20-11-2026: los 13 pedidos de muestra ya están en la base de
-- datos (modelos Pedido, LineaPedido e HistorialPedido, migraciones 0001 y 0002
-- de apps/pedidos).
-- Actualizado el 23-11-2026: agrega la columna tipo_cliente si falta (error
-- #1054 "No se reconoce la columna 'tipo_cliente'").
-- Actualizado el 24-11-2026: con las garantías en la base de datos (rama de
-- Jorge, migraciones 0003 a 0005 de apps/pedidos) agrega la garantía de muestra
-- G-0001 con su historial, el contador de pedidos, una cita de hoy, un
-- operativo en terreno con una cita y una hora bloqueada (citas de Guido).
-- Actualizado el 24-11-2026 (modelos OrdenTrabajo, Pago, Retiro y Lote, migración
-- 0006 de apps/pedidos): temporal.py y reiniciar_datos_temporales ya no existen.
-- Las órdenes de trabajo, la seña y el saldo, los lotes, los retiros y la cita de
-- mañana de 33.333.333-3 que dejaba ese comando ahora están aquí.
-- Actualizado el 24-11-2026 (noche; archivo renombrado a ..._2026-11-24.sql): incluye
-- todos los modelos de main. Agrega los cristales y tratamientos (OpcionLente), los
-- laboratorios y las garantías de la óptica (PoliticaGarantia), que edita la gerente
-- en "Opciones de la óptica" (migraciones 0007 y 0008 de apps/pedidos), y los datos
-- de la factura del pedido grupal OA-0010 (migración 0009). Las notificaciones vistas
-- (usuarios 0008) quedan vacías: al importar, todos los avisos salen como nuevos.
-- Actualizado el 25-11-2026 (archivo renombrado a ..._2026-11-25.sql; migraciones
-- convenios 0005 y pedidos 0010 y 0011): el convenio de Minera Ejemplo trae el formato
-- de su sindicato con huella (HU37), el retiro de OA-0003 se hizo con el QR de la
-- cédula y guarda su N° de serie (HU30), y hay 4 garantías, una en cada etapa del
-- seguimiento con el laboratorio (HU38): G-0001 en revisión, G-0002 en el
-- laboratorio, G-0003 lista para entregar y G-0004 entregada.
-- Actualizado el 28-11-2026: el armazón de prueba "XAZ" pasa a ser "Toconao"
-- (seguridad, ANSI Z87.1) y las citas, el operativo y la hora bloqueada de muestra
-- nunca caen en sábado ni domingo (si caen, pasan al lunes).
-- Actualizado el 27-11-2026 (archivo renombrado a ..._2026-11-27.sql; migración
-- usuarios 0010): la cuenta de la empresa sin convenio es de la empresa y se entra
-- con el RUT de la empresa, 76.123.456-0 (antes 44.444.444-4). El RUT de la
-- encargada (44.444.444-4) queda en usuarios_datosempresa.encargado_rut.
-- Actualizado el 30-11-2026 (migración catalogo 0002): las certificaciones de los
-- armazones (ANSI Z87.1 e ISO 12312-1), que la gerente edita en Catálogo >
-- Certificaciones y se eligen de una lista al crear un armazón.
-- Actualizado el 30-11-2026 (migración recetas 0008): el operativo en terreno
-- tiene "a dónde va" (texto libre: empresa, jardín, feria...) y el convenio es
-- opcional.
-- Actualizado el 30-11-2026 (tarde; migraciones catalogo 0003 a 0006, contacto
-- 0002): cubre TODOS los modelos y campos. Agrega los 3 banners de publicidad
-- (catalogo_banner), el documento de muestra de cada certificación, la hora en
-- que abre y cierra la óptica de lunes a viernes (define las horas de las citas)
-- y las firmas dibujadas ficticias de los pedidos y retiros (con su huella), así
-- la autorización en PDF y la conformidad muestran la firma.
-- Actualizado el 30-11-2026 (noche): segunda trabajadora, Camila Rojas (88.888.888-8),
-- que atendió el pedido OA-0009: así el Registro de actividad muestra quién hizo qué.
--
-- ANTES DE IMPORTAR (cada integrante, en su computador):
--   1. git switch main
--      git pull
--   2. entorno\Scripts\python.exe manage.py makemigrations
--      Debe decir "No changes detected". Si crea archivos, NO los subas a git: avisa al equipo.
--   3. entorno\Scripts\python.exe manage.py migrate
--
-- IMPORTAR:
--   C:\xampp\mysql\bin\mysql.exe -u root optica_amaru < optica_amaru_datos_ficticios_2026-11-27.sql
--   (o en phpMyAdmin: seleccionar la base optica_amaru > Importar)
--
-- DESPUÉS DE IMPORTAR: nada más. Ya no hay que correr reiniciar_datos_temporales
-- (se borró): todos los pedidos de muestra (OA-0001 a OA-0013) están aquí. Las
-- fechas se cuentan desde el día en que se importa.
--
-- ATENCIÓN: primero BORRA los datos que haya en estas tablas (pedidos, usuarios,
-- datos de empresa, convenios y sus áreas, catálogo, contacto, cuentas para
-- transferencia, beneficiarios, clientes invitados, recetas, garantías, citas,
-- horas bloqueadas, operativos, órdenes de trabajo, pagos, retiros, lotes,
-- cristales y tratamientos, laboratorios y garantías de la óptica), para que todos
-- tengan los mismos.
-- Las fotos de garantías que se hayan subido antes quedan en multimedia\garantias\
-- pero ya no se usan.
-- Las sesiones abiertas también se borran: hay que volver a iniciar sesión.
--
-- LOS ARCHIVOS NO VAN AQUÍ: viene una carpeta comprimida con dos carpetas para
-- copiar en el proyecto (junto a manage.py; si Windows pregunta, reemplazar):
--   multimedia\  recetas\ (8 PDF), banners\ (3 imágenes) y certificaciones\ (2 PDF)
--   privado\firmas\  5 firmas dibujadas ficticias (PNG)
-- Sin esas carpetas la app funciona igual, pero las imágenes salen rotas.
--
-- CUENTAS (todas con la misma contraseña de siempre; se entra con el RUT):
--   11.111.111-1  gerente               22.222.222-2  trabajador
--   33.333.333-3  cliente particular    76.123.456-0  empresa sin convenio (factura; entra con el RUT
--                                                     de la empresa, encargado 44.444.444-4)
--   55.555.555-5  cliente con convenio  77.777.777-7  cliente con convenio y áreas (NUEVO)
--   66.666.666-6  superusuario       88.888.888-8  trabajadora Camila Rojas (atiende OA-0009)
-- Los correos son alias de la cuenta de pruebas del equipo (prueba.amaru+...@gmail.com):
-- todo lo que envíe el sistema llega a esa bandeja y no a direcciones de terceros.
-- =============================================================================

SET NAMES utf8mb4;
SET FOREIGN_KEY_CHECKS = 0;

-- Bases que migraron con la primera versión de pedidos/0001_initial (commit
-- 4b715e1) no tienen la columna tipo_cliente. Si ya existe, no hace nada.
-- Va antes de START TRANSACTION porque un ALTER TABLE confirma la transacción.
ALTER TABLE pedidos_pedido
  ADD COLUMN IF NOT EXISTS tipo_cliente varchar(10) NOT NULL DEFAULT '' AFTER id;

START TRANSACTION;

-- Datos anteriores (orden: primero lo que depende de otras tablas)
DELETE FROM django_session;
DELETE FROM django_admin_log;
DELETE FROM pedidos_archivogarantia;
DELETE FROM pedidos_historialgarantia;
DELETE FROM pedidos_garantia;
DELETE FROM pedidos_contadorpedido;
DELETE FROM recetas_cita;
DELETE FROM recetas_horabloqueada;
DELETE FROM recetas_operativo;
DELETE FROM pedidos_pago;
DELETE FROM pedidos_retiro;
DELETE FROM pedidos_ordentrabajo;
DELETE FROM pedidos_historialpedido;
DELETE FROM pedidos_lineapedido;
DELETE FROM pedidos_pedido;
DELETE FROM pedidos_lote;
DELETE FROM usuarios_codigoverificacion;
DELETE FROM recetas_receta;
DELETE FROM recetas_beneficiario;
DELETE FROM recetas_clienteinvitado;
DELETE FROM catalogo_armazonvariante;
DELETE FROM catalogo_armazon;
DELETE FROM catalogo_certificacion;
DELETE FROM catalogo_banner;
DELETE FROM contacto_datoscontacto;
DELETE FROM pagos_datostransferencia;
DELETE FROM usuarios_datosempresa;
DELETE FROM usuarios_usuario_groups;
DELETE FROM usuarios_usuario_user_permissions;
DELETE FROM usuarios_usuario;
DELETE FROM convenios_areaconvenio;
DELETE FROM convenios_convenio;
DELETE FROM pedidos_opcionlente;
DELETE FROM pedidos_laboratorio;
DELETE FROM pedidos_politicagarantia;

-- Opciones de la óptica (las edita la gerente): los mismos valores que cargan las
-- migraciones 0007 y 0008. Los pedidos guardan el "valor" del cristal (monofocal...).
INSERT INTO `pedidos_opcionlente` (`id`, `tipo`, `valor`, `nombre`, `detalle`, `precio`, `plazo`, `dias_plazo`, `activo`) VALUES
  (1,'cristal','monofocal','Monofocal','Una sola graduación',29990,'1 día hábil',1,1),
  (2,'cristal','bifocal','Bifocal','Lejos y cerca, con línea',49990,'3 días hábiles',3,1),
  (3,'cristal','multifocal','Multifocal','Todas las distancias, sin línea',89990,'7 a 10 días hábiles',10,1),
  (4,'tratamiento','antirreflejo','Antirreflejo','Menos brillo y reflejos',14990,'',0,1),
  (5,'tratamiento','antiempanante','Antiempañante','Para trabajo con cambios de temperatura',9990,'',0,1),
  (6,'tratamiento','filtro_azul','Filtro de luz azul','Para pantallas',12990,'',0,1),
  (7,'tratamiento','fotocromatico','Fotocromático','Se oscurece con el sol',24990,'',0,1);
INSERT INTO `pedidos_laboratorio` (`id`, `nombre`, `activo`) VALUES
  (1,'Taller de la óptica (Calama)',1),
  (2,'Laboratorio Óptico Antofagasta',1),
  (3,'Laboratorio Visión Norte (Santiago)',1);
INSERT INTO `pedidos_politicagarantia` (`id`, `nombre`, `cobertura`, `meses`, `activa`) VALUES
  (1,'Garantía de los lentes','Defectos de fabricación de los cristales, tratamientos y armazón, error de graduación o de montaje. No cubre golpes, caídas ni mal uso. La óptica revisa cada caso.',6,1);

-- Convenios: 1 vigente con 50 %, 2 vencido, 3 vigente con monto fijo y áreas (HU43)
INSERT INTO `convenios_convenio` (`id`, `empresa`, `codigo`, `vigente_hasta`, `cuotas_maximo`, `valor_descuento`, `tipo_descuento`, `sindicato`, `texto_autorizacion`, `pide_huella`) VALUES (1,'Empresa Vigente','PRUEBA-VIGENTE','2027-10-30',6,50,'porcentaje','','',0);
INSERT INTO `convenios_convenio` (`id`, `empresa`, `codigo`, `vigente_hasta`, `cuotas_maximo`, `valor_descuento`, `tipo_descuento`, `sindicato`, `texto_autorizacion`, `pide_huella`) VALUES (2,'Empresa Vencida','PRUEBA-VENCIDO','2026-09-30',6,50,'porcentaje','','',0);
-- Minera Ejemplo usa el formato de su sindicato y pide la huella (HU37); los otros, el de la óptica.
INSERT INTO `convenios_convenio` (`id`, `empresa`, `codigo`, `vigente_hasta`, `cuotas_maximo`, `valor_descuento`, `tipo_descuento`, `sindicato`, `texto_autorizacion`, `pide_huella`) VALUES (3,'Minera Ejemplo','PRUEBA-AREAS','2027-12-31',6,30000,'monto','Sindicato N°1 de Trabajadores Minera Ejemplo','Yo, {nombre}, RUT {rut}, con domicilio en {domicilio}, socio del Sindicato N°1 de Trabajadores de {empresa}, autorizo a la empresa a descontar de mi liquidación de sueldo la suma de {monto} en {cuotas} cuotas mensuales de {valor_cuota}, a partir de {mes_inicio}, por la compra de lentes para {carga} en Óptica Amaru (boleta N° {boleta}, folio {folio}).',1);

-- Áreas del convenio 3: cada una con su propio descuento y cuotas (HU43)
INSERT INTO `convenios_areaconvenio` (`id`, `convenio_id`, `nombre`, `tipo_descuento`, `valor_descuento`, `cuotas_maximo`) VALUES (1,3,'Operaciones mina','porcentaje',70,6);
INSERT INTO `convenios_areaconvenio` (`id`, `convenio_id`, `nombre`, `tipo_descuento`, `valor_descuento`, `cuotas_maximo`) VALUES (2,3,'Planta','monto',40000,4);
INSERT INTO `convenios_areaconvenio` (`id`, `convenio_id`, `nombre`, `tipo_descuento`, `valor_descuento`, `cuotas_maximo`) VALUES (3,3,'Administración','porcentaje',40,3);

-- Usuarios ficticios (gerente, trabajador y clientes de prueba)
INSERT INTO `usuarios_usuario` (`id`, `password`, `last_login`, `is_superuser`, `first_name`, `last_name`, `is_staff`, `is_active`, `date_joined`, `username`, `email`, `telefono`, `domicilio`, `rol`, `tipo_cliente`, `convenio_id`, `datos_personales_leidos_en`, `datos_personales_version`, `correo_verificado_en`) VALUES (1,'pbkdf2_sha256$1000000$2Zx4ShCf5ThjUVCskDdZP3$KThWeEuMiMAMlgyYBBLfoiM7K54R9Nii2LDLxCAsHq4=','2026-11-14 22:18:57.623794',0,'Gerente','Prueba',0,1,'2026-10-30 23:12:24.553367','11.111.111-1','prueba.amaru+gerente@gmail.com','900000001','Calle Ficticia 101','gerente','',NULL,NULL,'',NULL);
INSERT INTO `usuarios_usuario` (`id`, `password`, `last_login`, `is_superuser`, `first_name`, `last_name`, `is_staff`, `is_active`, `date_joined`, `username`, `email`, `telefono`, `domicilio`, `rol`, `tipo_cliente`, `convenio_id`, `datos_personales_leidos_en`, `datos_personales_version`, `correo_verificado_en`) VALUES (2,'pbkdf2_sha256$1000000$2Zx4ShCf5ThjUVCskDdZP3$KThWeEuMiMAMlgyYBBLfoiM7K54R9Nii2LDLxCAsHq4=','2026-11-14 21:50:46.018065',0,'Trabajador','Prueba',0,1,'2026-10-30 23:12:24.553367','22.222.222-2','prueba.amaru+trabajador@gmail.com','900000002','Calle Ficticia 102','trabajador','',NULL,NULL,'',NULL);
-- Segunda trabajadora: para ver en el Registro de actividad quién hizo cada cosa
INSERT INTO `usuarios_usuario` (`id`, `password`, `last_login`, `is_superuser`, `first_name`, `last_name`, `is_staff`, `is_active`, `date_joined`, `username`, `email`, `telefono`, `domicilio`, `rol`, `tipo_cliente`, `convenio_id`, `datos_personales_leidos_en`, `datos_personales_version`, `correo_verificado_en`) VALUES (8,'pbkdf2_sha256$1000000$2Zx4ShCf5ThjUVCskDdZP3$KThWeEuMiMAMlgyYBBLfoiM7K54R9Nii2LDLxCAsHq4=','2026-11-14 21:50:46.018065',0,'Camila','Rojas',0,1,'2026-10-30 23:12:24.553367','88.888.888-8','prueba.amaru+trabajadora2@gmail.com','900000008','Calle Ficticia 108','trabajador','',NULL,NULL,'',NULL);
INSERT INTO `usuarios_usuario` (`id`, `password`, `last_login`, `is_superuser`, `first_name`, `last_name`, `is_staff`, `is_active`, `date_joined`, `username`, `email`, `telefono`, `domicilio`, `rol`, `tipo_cliente`, `convenio_id`, `datos_personales_leidos_en`, `datos_personales_version`, `correo_verificado_en`) VALUES (3,'pbkdf2_sha256$1000000$2Zx4ShCf5ThjUVCskDdZP3$KThWeEuMiMAMlgyYBBLfoiM7K54R9Nii2LDLxCAsHq4=','2026-11-14 22:01:29.438187',0,'Cliente','Particular',0,1,'2026-10-30 23:12:24.553367','33.333.333-3','prueba.amaru+particular@gmail.com','900000003','Calle Ficticia 103','cliente','particular',NULL,'2026-11-14 20:03:37.034281','1','2026-11-14 20:00:48.335274');
INSERT INTO `usuarios_usuario` (`id`, `password`, `last_login`, `is_superuser`, `first_name`, `last_name`, `is_staff`, `is_active`, `date_joined`, `username`, `email`, `telefono`, `domicilio`, `rol`, `tipo_cliente`, `convenio_id`, `datos_personales_leidos_en`, `datos_personales_version`, `correo_verificado_en`) VALUES (4,'pbkdf2_sha256$1000000$2Zx4ShCf5ThjUVCskDdZP3$KThWeEuMiMAMlgyYBBLfoiM7K54R9Nii2LDLxCAsHq4=','2026-11-14 21:47:03.484650',0,'Cliente','Empresa',0,1,'2026-10-30 23:12:24.553367','76.123.456-0','prueba.amaru+empresa@gmail.com','900000004','Calle Ficticia 104','cliente','empresa',NULL,NULL,'','2026-11-14 20:00:48.335274');
INSERT INTO `usuarios_usuario` (`id`, `password`, `last_login`, `is_superuser`, `first_name`, `last_name`, `is_staff`, `is_active`, `date_joined`, `username`, `email`, `telefono`, `domicilio`, `rol`, `tipo_cliente`, `convenio_id`, `datos_personales_leidos_en`, `datos_personales_version`, `correo_verificado_en`) VALUES (5,'pbkdf2_sha256$1000000$2Zx4ShCf5ThjUVCskDdZP3$KThWeEuMiMAMlgyYBBLfoiM7K54R9Nii2LDLxCAsHq4=','2026-11-14 20:23:19.571238',0,'Cliente','Convenio',0,1,'2026-10-30 23:12:24.553367','55.555.555-5','prueba.amaru+convenio@gmail.com','900000005','Calle Ficticia 105','cliente','convenio',1,'2026-11-14 20:22:01.905872','1','2026-11-14 20:00:48.335274');
INSERT INTO `usuarios_usuario` (`id`, `password`, `last_login`, `is_superuser`, `first_name`, `last_name`, `is_staff`, `is_active`, `date_joined`, `username`, `email`, `telefono`, `domicilio`, `rol`, `tipo_cliente`, `convenio_id`, `datos_personales_leidos_en`, `datos_personales_version`, `correo_verificado_en`) VALUES (6,'pbkdf2_sha256$1000000$n7jq3EOMn1QzFGeQWcwds1$NFp+UNn0H+gpk7AJNIMo/QcBHqSGMrbojUOPAKhljpU=','2026-11-14 21:05:51.134579',1,'Administrador','Sistema',1,1,'2026-10-30 23:22:16.691830','66.666.666-6','prueba.amaru+admin@gmail.com','','','gerente','',NULL,NULL,'',NULL);
INSERT INTO `usuarios_usuario` (`id`, `password`, `last_login`, `is_superuser`, `first_name`, `last_name`, `is_staff`, `is_active`, `date_joined`, `username`, `email`, `telefono`, `domicilio`, `rol`, `tipo_cliente`, `convenio_id`, `datos_personales_leidos_en`, `datos_personales_version`, `correo_verificado_en`) VALUES (7,'pbkdf2_sha256$1000000$2Zx4ShCf5ThjUVCskDdZP3$KThWeEuMiMAMlgyYBBLfoiM7K54R9Nii2LDLxCAsHq4=',NULL,0,'Cliente','Áreas',0,1,'2026-11-16 18:00:00.000000','77.777.777-7','prueba.amaru+areas@gmail.com','900000007','Calle Ficticia 107','cliente','convenio',3,'2026-11-16 18:00:00.000000','1','2026-11-16 18:00:00.000000');

-- Empresa sin convenio: datos para la factura de la cuenta 76.123.456-0 (encargado 44.444.444-4)
INSERT INTO `usuarios_datosempresa` (`id`, `usuario_id`, `rut`, `razon_social`, `giro`, `direccion`, `cargo`, `encargado_rut`) VALUES (1,4,'76.123.456-0','Constructora Ejemplo SpA','Construcción de obras civiles','Av. Ficticia 2040, Calama','Encargada de prevención de riesgos','44.444.444-4');

-- Certificaciones de los armazones (Catálogo > Certificaciones)
INSERT INTO `catalogo_certificacion` (`id`, `nombre`, `detalle`, `archivo`, `activa`) VALUES (1,'ANSI Z87.1','Lentes de seguridad: resistencia a impactos (norma de Estados Unidos)','certificaciones/ficha_ansi_z87_1_muestra.pdf',1);
INSERT INTO `catalogo_certificacion` (`id`, `nombre`, `detalle`, `archivo`, `activa`) VALUES (2,'ISO 12312-1','Lentes de sol: filtro UV y transmisión de luz','certificaciones/ficha_iso_12312_1_muestra.pdf',1);

-- Banners de publicidad (máximo 5) que ven los clientes en su Inicio y el personal en su
-- panel: un mosaico de uno grande y dos chicos que cambian cada 5 segundos. Imágenes
-- horizontales (1200 × 540) en multimedia\banners\.
-- ajuste: "completa" (con fondo difuminado) o "llenar" (recorta); enfoque: arriba, centro o abajo.
INSERT INTO `catalogo_banner` (`id`, `imagen`, `texto`, `destino`, `ajuste`, `enfoque`, `desde`, `hasta`, `orden`, `activo`, `creado`) VALUES
  (1, 'banners/lentes_de_sol.jpg', '20% de descuento en lentes de sol, solo en diciembre', 'catalogo', 'completa', 'centro', NULL, NULL, 1, 1, TIMESTAMP(CURDATE() - INTERVAL 2 DAY, '10:00:00') + INTERVAL 3 HOUR),
  (2, 'banners/examen_visual.jpg', 'Agenda tu examen visual de lunes a viernes desde la app', 'cita', 'completa', 'centro', NULL, NULL, 2, 1, TIMESTAMP(CURDATE() - INTERVAL 2 DAY, '10:05:00') + INTERVAL 3 HOUR),
  (3, 'banners/operativos_empresa.jpg', 'Operativos en tu empresa: examen y lentes de seguridad', 'contacto', 'completa', 'centro', NULL, CURDATE() + INTERVAL 30 DAY, 3, 1, TIMESTAMP(CURDATE() - INTERVAL 1 DAY, '09:00:00') + INTERVAL 3 HOUR);

-- Catálogo
INSERT INTO `catalogo_armazon` (`id`, `modelo`, `tipo_uso`, `certificacion`, `precio`, `foto`, `activo`) VALUES (1,'Andes','seguridad','ANSI Z87.1',32990,'',1);
INSERT INTO `catalogo_armazon` (`id`, `modelo`, `tipo_uso`, `certificacion`, `precio`, `foto`, `activo`) VALUES (2,'Atacama','seguridad','ANSI Z87.1',28990,'',1);
INSERT INTO `catalogo_armazon` (`id`, `modelo`, `tipo_uso`, `certificacion`, `precio`, `foto`, `activo`) VALUES (3,'Pacífico','optico','',45990,'',1);
INSERT INTO `catalogo_armazon` (`id`, `modelo`, `tipo_uso`, `certificacion`, `precio`, `foto`, `activo`) VALUES (4,'Austral','optico','',39990,'',1);
INSERT INTO `catalogo_armazon` (`id`, `modelo`, `tipo_uso`, `certificacion`, `precio`, `foto`, `activo`) VALUES (5,'Patagonia','optico','',52990,'',0);
INSERT INTO `catalogo_armazon` (`id`, `modelo`, `tipo_uso`, `certificacion`, `precio`, `foto`, `activo`) VALUES (6,'Toconao','seguridad','ANSI Z87.1',30990,'',1);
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
INSERT INTO `contacto_datoscontacto` (`id`, `whatsapp`, `telefono`, `telefono_2`, `instagram_usuario`, `facebook_nombre`, `facebook_enlace`, `linktree_enlace`, `direccion`, `abre_semana`, `cierra_semana`, `horario_semana`, `horario_sabado`, `horario_domingo`, `actualizado_en`) VALUES (1,'+56 9 9876 1823','+56 9 9876 1823','+56 55 212 3456','opticaamaru','Óptica Amaru','https://www.facebook.com/share/19gta8rFZ4/','https://linktr.ee/amaruoptica','Calle Ficticia 500, Calama, Región de Antofagasta','10:00:00','19:00:00','10:00 a 19:00','10:00 a 14:00','Cerrado','2026-11-16 18:00:00.000000');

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
-- de muestra OA-0002 y OA-0012
INSERT INTO `recetas_receta` (`id`, `archivo`, `nombre_original`, `fecha_emision`, `subida_en`, `estado`, `revisada_en`, `beneficiario_id`, `revisada_por_id`, `titular_id`, `invitado_id`) VALUES (8,'recetas/8a3c5e7f9b1d4f2a6c8e0b2d4f6a8c11.pdf','receta_cliente_areas.pdf','2026-04-10','2026-11-16 18:00:00.000000','revisada','2026-11-16 18:00:00.000000',NULL,2,7,NULL);
-- Graduación de las recetas 1 y 8 (ya revisadas): sale en la orden de trabajo (HU12)
UPDATE `recetas_receta` SET `od_esfera` = -1.75, `od_cilindro` = -0.50, `od_eje` = 90, `oi_esfera` = -1.25, `oi_cilindro` = -0.75, `oi_eje` = 85, `distancia_pupilar` = 62.0 WHERE `id` = 1;
UPDATE `recetas_receta` SET `od_esfera` = -0.75, `od_cilindro` = -0.25, `od_eje` = 180, `oi_esfera` = -1.00, `oi_cilindro` = NULL, `oi_eje` = NULL, `distancia_pupilar` = 64.0 WHERE `id` = 8;

-- Pedidos de muestra (OA-0001 a OA-0013).
-- Hora de Chile guardada en UTC (+3 horas), como la guarda Django. variante_id
-- queda en NULL cuando ese color y talla no están en el catálogo de arriba.
INSERT INTO `pedidos_pedido` (`id`, `cliente_id`, `invitado_id`, `tipo_cliente`, `beneficiario_id`, `receta_id`, `variante_id`, `cristal`, `plazo`, `total`, `convenio_id`, `area`, `descuento_texto`, `cubre`, `cuotas`, `mes_inicio`, `estado`, `metodo_firma`, `firma_archivo`, `codigo_firma_id`, `presupuesto_huella`, `aceptado_en`, `boleta`, `notas`, `lote_id`, `folio`, `respuesta_empresa`) VALUES (1, 3, NULL, 'particular', NULL, 1, 1, 'monofocal', '1 día hábil', 62980, NULL, '', '', 0, 0, '', 'retirado', 'dibujo', 'sha256-61dfb9f8dbd527b3456828f811e3.png', NULL, '0a058711e992691bfcd0574461104fe54723bd789e47bcdb1a354a8b77be9419', TIMESTAMP(CURDATE() - INTERVAL 270 DAY, '10:15:00') + INTERVAL 3 HOUR, '', '', NULL, '', '');
INSERT INTO `pedidos_pedido` (`id`, `cliente_id`, `invitado_id`, `tipo_cliente`, `beneficiario_id`, `receta_id`, `variante_id`, `cristal`, `plazo`, `total`, `convenio_id`, `area`, `descuento_texto`, `cubre`, `cuotas`, `mes_inicio`, `estado`, `metodo_firma`, `firma_archivo`, `codigo_firma_id`, `presupuesto_huella`, `aceptado_en`, `boleta`, `notas`, `lote_id`, `folio`, `respuesta_empresa`) VALUES (2, 7, NULL, 'convenio', NULL, 8, NULL, 'monofocal', '1 día hábil', 68970, 3, 'Planta', 'Planta · $40.000', 40000, 4, 'Diciembre 2026', 'retirado', 'dibujo', 'sha256-caaa5ef1977ff8c0a93d54577ce0.png', NULL, '37cc15374ff8a4b9ec66aabd9d9f585d55ba0d4f36353df92402440ea4b8a239', TIMESTAMP(CURDATE() - INTERVAL 200 DAY, '10:15:00') + INTERVAL 3 HOUR, '', '', 1, 'L-0001/01', 'autorizado');
INSERT INTO `pedidos_pedido` (`id`, `cliente_id`, `invitado_id`, `tipo_cliente`, `beneficiario_id`, `receta_id`, `variante_id`, `cristal`, `plazo`, `total`, `convenio_id`, `area`, `descuento_texto`, `cubre`, `cuotas`, `mes_inicio`, `estado`, `metodo_firma`, `firma_archivo`, `codigo_firma_id`, `presupuesto_huella`, `aceptado_en`, `boleta`, `notas`, `lote_id`, `folio`, `respuesta_empresa`) VALUES (3, 5, NULL, 'convenio', NULL, 3, 3, 'bifocal', '3 días hábiles', 82980, 1, '', '50 %', 41490, 3, 'Diciembre 2026', 'retirado', 'dibujo', 'sha256-1cff86c612a12f2bbeafb4e8caea.png', NULL, '28da684915a6e784aca10631135023493403d9f064f3d0c851a608681e221f17', TIMESTAMP(CURDATE() - INTERVAL 150 DAY, '10:15:00') + INTERVAL 3 HOUR, '', '', 2, 'L-0002/01', 'autorizado');
INSERT INTO `pedidos_pedido` (`id`, `cliente_id`, `invitado_id`, `tipo_cliente`, `beneficiario_id`, `receta_id`, `variante_id`, `cristal`, `plazo`, `total`, `convenio_id`, `area`, `descuento_texto`, `cubre`, `cuotas`, `mes_inicio`, `estado`, `metodo_firma`, `firma_archivo`, `codigo_firma_id`, `presupuesto_huella`, `aceptado_en`, `boleta`, `notas`, `lote_id`, `folio`, `respuesta_empresa`) VALUES (4, 3, NULL, 'particular', NULL, 1, NULL, 'bifocal', '3 días hábiles', 104970, NULL, '', '', 0, 0, '', 'retirado', 'dibujo', 'sha256-61dfb9f8dbd527b3456828f811e3.png', NULL, 'd32de89a090d09705e7b37984295eddd39c28d103e4a8973d97900fe9c6f9b9a', TIMESTAMP(CURDATE() - INTERVAL 95 DAY, '10:15:00') + INTERVAL 3 HOUR, '', '', NULL, '', '');
INSERT INTO `pedidos_pedido` (`id`, `cliente_id`, `invitado_id`, `tipo_cliente`, `beneficiario_id`, `receta_id`, `variante_id`, `cristal`, `plazo`, `total`, `convenio_id`, `area`, `descuento_texto`, `cubre`, `cuotas`, `mes_inicio`, `estado`, `metodo_firma`, `firma_archivo`, `codigo_firma_id`, `presupuesto_huella`, `aceptado_en`, `boleta`, `notas`, `lote_id`, `folio`, `respuesta_empresa`) VALUES (5, 3, NULL, 'particular', NULL, 1, NULL, 'multifocal', '7 a 10 días hábiles', 150970, NULL, '', '', 0, 0, '', 'retirado', 'dibujo', 'sha256-61dfb9f8dbd527b3456828f811e3.png', NULL, '2fe7ed5645c675612633b2206d7f8b7ac394950aa8f4f94dfd872fa7484c1f68', TIMESTAMP(CURDATE() - INTERVAL 40 DAY, '10:15:00') + INTERVAL 3 HOUR, '', '', NULL, '', '');
INSERT INTO `pedidos_pedido` (`id`, `cliente_id`, `invitado_id`, `tipo_cliente`, `beneficiario_id`, `receta_id`, `variante_id`, `cristal`, `plazo`, `total`, `convenio_id`, `area`, `descuento_texto`, `cubre`, `cuotas`, `mes_inicio`, `estado`, `metodo_firma`, `firma_archivo`, `codigo_firma_id`, `presupuesto_huella`, `aceptado_en`, `boleta`, `notas`, `lote_id`, `folio`, `respuesta_empresa`) VALUES (6, 5, NULL, 'convenio', NULL, 3, NULL, 'monofocal', '1 día hábil', 58980, 1, '', '50 %', 29490, 6, 'Diciembre 2026', 'rechazado', 'dibujo', 'sha256-1cff86c612a12f2bbeafb4e8caea.png', NULL, 'd5a4f6b09cb2ada8ba22146ee2f47df3b985e68fc24c4e42e441e07ae2307039', TIMESTAMP(CURDATE() - INTERVAL 12 DAY, '10:15:00') + INTERVAL 3 HOUR, '', '', 3, 'L-0003/01', 'rechazado');
INSERT INTO `pedidos_pedido` (`id`, `cliente_id`, `invitado_id`, `tipo_cliente`, `beneficiario_id`, `receta_id`, `variante_id`, `cristal`, `plazo`, `total`, `convenio_id`, `area`, `descuento_texto`, `cubre`, `cuotas`, `mes_inicio`, `estado`, `metodo_firma`, `firma_archivo`, `codigo_firma_id`, `presupuesto_huella`, `aceptado_en`, `boleta`, `notas`, `lote_id`, `folio`, `respuesta_empresa`) VALUES (7, NULL, 1, 'invitado', NULL, 7, NULL, 'monofocal', '1 día hábil', 69980, NULL, '', '', 0, 0, '', 'en_laboratorio', 'dibujo', 'sha256-860a7289de8636547d147407ebc3.png', NULL, '06c70f91a01856bc969eb3616c01f2d9117f8589bc636ea810b32494f113a962', TIMESTAMP(CURDATE() - INTERVAL 6 DAY, '10:15:00') + INTERVAL 3 HOUR, '', '', NULL, '', '');
INSERT INTO `pedidos_pedido` (`id`, `cliente_id`, `invitado_id`, `tipo_cliente`, `beneficiario_id`, `receta_id`, `variante_id`, `cristal`, `plazo`, `total`, `convenio_id`, `area`, `descuento_texto`, `cubre`, `cuotas`, `mes_inicio`, `estado`, `metodo_firma`, `firma_archivo`, `codigo_firma_id`, `presupuesto_huella`, `aceptado_en`, `boleta`, `notas`, `lote_id`, `folio`, `respuesta_empresa`) VALUES (8, 3, NULL, 'particular', NULL, 1, NULL, 'monofocal', '1 día hábil', 82970, NULL, '', '', 0, 0, '', 'listo', 'dibujo', 'sha256-61dfb9f8dbd527b3456828f811e3.png', NULL, '696da2a61c8d5bbd5a8b720f155b77e0f941d6993aac59bc7bc7723f68a0cd0b', TIMESTAMP(CURDATE() - INTERVAL 8 DAY, '10:15:00') + INTERVAL 3 HOUR, '', '', NULL, '', '');
INSERT INTO `pedidos_pedido` (`id`, `cliente_id`, `invitado_id`, `tipo_cliente`, `beneficiario_id`, `receta_id`, `variante_id`, `cristal`, `plazo`, `total`, `convenio_id`, `area`, `descuento_texto`, `cubre`, `cuotas`, `mes_inicio`, `estado`, `metodo_firma`, `firma_archivo`, `codigo_firma_id`, `presupuesto_huella`, `aceptado_en`, `boleta`, `notas`, `lote_id`, `folio`, `respuesta_empresa`) VALUES (9, 3, NULL, 'particular', NULL, 1, 2, 'bifocal', '3 días hábiles', 82980, NULL, '', '', 0, 0, '', 'en_laboratorio', 'dibujo', 'sha256-61dfb9f8dbd527b3456828f811e3.png', NULL, '0f1323cec2fa28d63d316f7f8f05a7c9ffa48859c6c77ce5dbf4da5dc5dd99f6', TIMESTAMP(CURDATE() - INTERVAL 4 DAY, '10:15:00') + INTERVAL 3 HOUR, '', '', NULL, '', '');
INSERT INTO `pedidos_pedido` (`id`, `cliente_id`, `invitado_id`, `tipo_cliente`, `beneficiario_id`, `receta_id`, `variante_id`, `cristal`, `plazo`, `total`, `convenio_id`, `area`, `descuento_texto`, `cubre`, `cuotas`, `mes_inicio`, `estado`, `metodo_firma`, `firma_archivo`, `codigo_firma_id`, `presupuesto_huella`, `aceptado_en`, `boleta`, `notas`, `lote_id`, `folio`, `respuesta_empresa`) VALUES (10, 4, NULL, 'empresa', NULL, NULL, NULL, '', '1 día hábil', 150950, NULL, '', '', 0, 0, '', 'recibido', 'casilla', '', NULL, 'db6311e469cd4891805102be3be7eb603820c08814611b6bf61ec46a50c7ef07', TIMESTAMP(CURDATE() - INTERVAL 3 DAY, '09:35:00') + INTERVAL 3 HOUR, '', '', NULL, '', '');
INSERT INTO `pedidos_pedido` (`id`, `cliente_id`, `invitado_id`, `tipo_cliente`, `beneficiario_id`, `receta_id`, `variante_id`, `cristal`, `plazo`, `total`, `convenio_id`, `area`, `descuento_texto`, `cubre`, `cuotas`, `mes_inicio`, `estado`, `metodo_firma`, `firma_archivo`, `codigo_firma_id`, `presupuesto_huella`, `aceptado_en`, `boleta`, `notas`, `lote_id`, `folio`, `respuesta_empresa`) VALUES (11, 5, NULL, 'convenio', NULL, 3, 1, 'monofocal', '1 día hábil', 72970, 1, '', '50 %', 36485, 3, 'Diciembre 2026', 'por_autorizar', 'dibujo', 'sha256-1cff86c612a12f2bbeafb4e8caea.png', NULL, 'a0d37000318057aa4a8651e38ef6dd44db93fb3e719a04f58dd8724144d25964', TIMESTAMP(CURDATE() - INTERVAL 2 DAY, '10:15:00') + INTERVAL 3 HOUR, '', '', NULL, '', '');
INSERT INTO `pedidos_pedido` (`id`, `cliente_id`, `invitado_id`, `tipo_cliente`, `beneficiario_id`, `receta_id`, `variante_id`, `cristal`, `plazo`, `total`, `convenio_id`, `area`, `descuento_texto`, `cubre`, `cuotas`, `mes_inicio`, `estado`, `metodo_firma`, `firma_archivo`, `codigo_firma_id`, `presupuesto_huella`, `aceptado_en`, `boleta`, `notas`, `lote_id`, `folio`, `respuesta_empresa`) VALUES (12, 7, NULL, 'convenio', NULL, 8, 2, 'bifocal', '3 días hábiles', 82980, 3, 'Operaciones mina', 'Operaciones mina · 70 %', 58086, 6, 'Diciembre 2026', 'por_autorizar', 'dibujo', 'sha256-caaa5ef1977ff8c0a93d54577ce0.png', NULL, 'ecbbf20a284ecd474c891311d2c8cb16f47aa7b3d734cd7ff67719f9026e2667', TIMESTAMP(CURDATE() - INTERVAL 1 DAY, '10:15:00') + INTERVAL 3 HOUR, '', '', NULL, '', '');
INSERT INTO `pedidos_pedido` (`id`, `cliente_id`, `invitado_id`, `tipo_cliente`, `beneficiario_id`, `receta_id`, `variante_id`, `cristal`, `plazo`, `total`, `convenio_id`, `area`, `descuento_texto`, `cubre`, `cuotas`, `mes_inicio`, `estado`, `metodo_firma`, `firma_archivo`, `codigo_firma_id`, `presupuesto_huella`, `aceptado_en`, `boleta`, `notas`, `lote_id`, `folio`, `respuesta_empresa`) VALUES (13, 3, NULL, 'particular', NULL, 1, NULL, 'monofocal', '1 día hábil', 103960, NULL, '', '', 0, 0, '', 'recibido', 'dibujo', 'sha256-61dfb9f8dbd527b3456828f811e3.png', NULL, 'e8c3d71a2f37710b859e9d0a20a86b9607013c15c29189f310285447c2c95788', TIMESTAMP(CURDATE() - INTERVAL 0 DAY, '10:15:00') + INTERVAL 3 HOUR, '', '', NULL, '', '');
INSERT INTO `pedidos_lineapedido` (`pedido_id`, `descripcion`, `monto`, `trabajador_nombre`, `trabajador_rut`, `receta_id`) VALUES
  (1,'Armazón Andes · Negro · M',32990,'','',NULL),
  (1,'Cristales monofocal',29990,'','',NULL),
  (2,'Armazón Atacama · Negro · M',28990,'','',NULL),
  (2,'Cristales monofocal',29990,'','',NULL),
  (2,'Antiempañante',9990,'','',NULL),
  (3,'Armazón Andes · Gris · M',32990,'','',NULL),
  (3,'Cristales bifocal',49990,'','',NULL),
  (4,'Armazón Austral · Negro · M',39990,'','',NULL),
  (4,'Cristales bifocal',49990,'','',NULL),
  (4,'Antirreflejo',14990,'','',NULL),
  (5,'Armazón Pacífico · Negro · M',45990,'','',NULL),
  (5,'Cristales multifocal',89990,'','',NULL),
  (5,'Antirreflejo',14990,'','',NULL),
  (6,'Armazón Atacama · Negro · M',28990,'','',NULL),
  (6,'Cristales monofocal',29990,'','',NULL),
  (7,'Armazón Austral · Negro · M',39990,'','',NULL),
  (7,'Cristales monofocal',29990,'','',NULL),
  (8,'Armazón Austral · Negro · M',39990,'','',NULL),
  (8,'Cristales monofocal',29990,'','',NULL),
  (8,'Filtro de luz azul',12990,'','',NULL),
  (9,'Armazón Andes · Negro · L',32990,'','',NULL),
  (9,'Cristales bifocal',49990,'','',NULL),
  (10,'Cliente Empresa · Andes · Negro · talla M · cristal monofocal',62980,'Cliente Empresa','44.444.444-4',2),
  (10,'Carla Vega Muñoz · Atacama · Negro · talla M · cristal monofocal',58980,'Carla Vega Muñoz','18.222.222-4',4),
  (10,'Héctor Ramos Cortés · Atacama · Negro · talla L · sin graduación',28990,'Héctor Ramos Cortés','15.111.111-6',NULL),
  (11,'Armazón Andes · Negro · M',32990,'','',NULL),
  (11,'Cristales monofocal',29990,'','',NULL),
  (11,'Antiempañante',9990,'','',NULL),
  (12,'Armazón Andes · Negro · L',32990,'','',NULL),
  (12,'Cristales bifocal',49990,'','',NULL),
  (13,'Armazón Pacífico · Negro · M',45990,'','',NULL),
  (13,'Cristales monofocal',29990,'','',NULL),
  (13,'Antirreflejo',14990,'','',NULL),
  (13,'Filtro de luz azul',12990,'','',NULL);
INSERT INTO `pedidos_historialpedido` (`pedido_id`, `estado`, `texto`, `fecha`, `responsable`) VALUES
  (1,'recibido','Pedido recibido desde la app',TIMESTAMP(CURDATE() - INTERVAL 270 DAY, '10:12:00') + INTERVAL 3 HOUR,'Cliente Particular'),
  (1,'firmado','Presupuesto aceptado con firma dibujada',TIMESTAMP(CURDATE() - INTERVAL 270 DAY, '10:15:00') + INTERVAL 3 HOUR,'Cliente Particular'),
  (1,'pago_adelanto','Seña de $31.490 recibida (transferencia)',TIMESTAMP(CURDATE() - INTERVAL 270 DAY, '11:05:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (1,'en_laboratorio','Enviado a Taller de la óptica (Calama)',TIMESTAMP(CURDATE() - INTERVAL 269 DAY, '11:30:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (1,'listo','Lentes listos para retiro',TIMESTAMP(CURDATE() - INTERVAL 267 DAY, '17:45:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (1,'pago_saldo','Saldo de $31.490 recibido (efectivo)',TIMESTAMP(CURDATE() - INTERVAL 265 DAY, '11:15:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (1,'retirado','Retirado por el titular · conformidad con firma dibujada',TIMESTAMP(CURDATE() - INTERVAL 265 DAY, '11:20:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (2,'recibido','Pedido recibido desde la app',TIMESTAMP(CURDATE() - INTERVAL 200 DAY, '10:12:00') + INTERVAL 3 HOUR,'Cliente Áreas'),
  (2,'firmado','Presupuesto aceptado con firma dibujada',TIMESTAMP(CURDATE() - INTERVAL 200 DAY, '10:15:00') + INTERVAL 3 HOUR,'Cliente Áreas'),
  (2,'lote','Agregado al lote L-0001',TIMESTAMP(CURDATE() - INTERVAL 199 DAY, '09:40:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (2,'autorizado','Minera Ejemplo autorizó el descuento',TIMESTAMP(CURDATE() - INTERVAL 196 DAY, '15:20:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (2,'en_laboratorio','Enviado a Taller de la óptica (Calama)',TIMESTAMP(CURDATE() - INTERVAL 194 DAY, '11:30:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (2,'listo','Lentes listos para retiro',TIMESTAMP(CURDATE() - INTERVAL 192 DAY, '17:45:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (2,'retirado','Retirado por el titular · conformidad con firma dibujada',TIMESTAMP(CURDATE() - INTERVAL 190 DAY, '11:20:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (3,'recibido','Pedido recibido desde la app',TIMESTAMP(CURDATE() - INTERVAL 150 DAY, '10:12:00') + INTERVAL 3 HOUR,'Cliente Convenio'),
  (3,'firmado','Presupuesto aceptado con firma dibujada',TIMESTAMP(CURDATE() - INTERVAL 150 DAY, '10:15:00') + INTERVAL 3 HOUR,'Cliente Convenio'),
  (3,'lote','Agregado al lote L-0002',TIMESTAMP(CURDATE() - INTERVAL 149 DAY, '09:40:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (3,'autorizado','Empresa Vigente autorizó el descuento',TIMESTAMP(CURDATE() - INTERVAL 146 DAY, '15:20:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (3,'en_laboratorio','Enviado a Taller de la óptica (Calama)',TIMESTAMP(CURDATE() - INTERVAL 144 DAY, '11:30:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (3,'listo','Lentes listos para retiro',TIMESTAMP(CURDATE() - INTERVAL 142 DAY, '17:45:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (3,'retirado','Retirado por el titular · conformidad con firma dibujada',TIMESTAMP(CURDATE() - INTERVAL 140 DAY, '11:20:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (4,'recibido','Pedido recibido desde la app',TIMESTAMP(CURDATE() - INTERVAL 95 DAY, '10:12:00') + INTERVAL 3 HOUR,'Cliente Particular'),
  (4,'firmado','Presupuesto aceptado con firma dibujada',TIMESTAMP(CURDATE() - INTERVAL 95 DAY, '10:15:00') + INTERVAL 3 HOUR,'Cliente Particular'),
  (4,'pago_adelanto','Seña de $52.485 recibida (transferencia)',TIMESTAMP(CURDATE() - INTERVAL 95 DAY, '11:05:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (4,'en_laboratorio','Enviado a Taller de la óptica (Calama)',TIMESTAMP(CURDATE() - INTERVAL 94 DAY, '11:30:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (4,'listo','Lentes listos para retiro',TIMESTAMP(CURDATE() - INTERVAL 92 DAY, '17:45:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (4,'pago_saldo','Saldo de $52.485 recibido (efectivo)',TIMESTAMP(CURDATE() - INTERVAL 90 DAY, '11:15:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (4,'retirado','Retirado por Marcela Díaz Rojas (familiar del titular) · conformidad con firma dibujada',TIMESTAMP(CURDATE() - INTERVAL 90 DAY, '11:20:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (5,'recibido','Pedido recibido desde la app',TIMESTAMP(CURDATE() - INTERVAL 40 DAY, '10:12:00') + INTERVAL 3 HOUR,'Cliente Particular'),
  (5,'firmado','Presupuesto aceptado con firma dibujada',TIMESTAMP(CURDATE() - INTERVAL 40 DAY, '10:15:00') + INTERVAL 3 HOUR,'Cliente Particular'),
  (5,'pago_adelanto','Seña de $75.485 recibida (transferencia)',TIMESTAMP(CURDATE() - INTERVAL 40 DAY, '11:05:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (5,'en_laboratorio','Enviado a Taller de la óptica (Calama)',TIMESTAMP(CURDATE() - INTERVAL 39 DAY, '11:30:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (5,'listo','Lentes listos para retiro',TIMESTAMP(CURDATE() - INTERVAL 37 DAY, '17:45:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (5,'pago_saldo','Saldo de $75.485 recibido (efectivo)',TIMESTAMP(CURDATE() - INTERVAL 35 DAY, '11:15:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (5,'retirado','Retirado por el titular · conformidad con firma dibujada',TIMESTAMP(CURDATE() - INTERVAL 35 DAY, '11:20:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (6,'recibido','Pedido recibido desde la app',TIMESTAMP(CURDATE() - INTERVAL 12 DAY, '10:12:00') + INTERVAL 3 HOUR,'Cliente Convenio'),
  (6,'firmado','Presupuesto aceptado con firma dibujada',TIMESTAMP(CURDATE() - INTERVAL 12 DAY, '10:15:00') + INTERVAL 3 HOUR,'Cliente Convenio'),
  (6,'lote','Agregado al lote L-0003',TIMESTAMP(CURDATE() - INTERVAL 11 DAY, '09:40:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (6,'rechazado','Empresa Vigente no autorizó el descuento',TIMESTAMP(CURDATE() - INTERVAL 4 DAY, '15:20:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (7,'recibido','Pedido recibido desde la app',TIMESTAMP(CURDATE() - INTERVAL 6 DAY, '10:12:00') + INTERVAL 3 HOUR,'Rosa Mamani Quispe'),
  (7,'firmado','Presupuesto aceptado con firma dibujada',TIMESTAMP(CURDATE() - INTERVAL 6 DAY, '10:15:00') + INTERVAL 3 HOUR,'Rosa Mamani Quispe'),
  (7,'pago_adelanto','Seña de $34.990 recibida (transferencia)',TIMESTAMP(CURDATE() - INTERVAL 5 DAY, '11:05:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (7,'en_laboratorio','Enviado a Taller de la óptica (Calama)',TIMESTAMP(CURDATE() - INTERVAL 5 DAY, '11:30:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (8,'recibido','Pedido recibido desde la app',TIMESTAMP(CURDATE() - INTERVAL 8 DAY, '10:12:00') + INTERVAL 3 HOUR,'Cliente Particular'),
  (8,'firmado','Presupuesto aceptado con firma dibujada',TIMESTAMP(CURDATE() - INTERVAL 8 DAY, '10:15:00') + INTERVAL 3 HOUR,'Cliente Particular'),
  (8,'pago_adelanto','Seña de $41.485 recibida (transferencia)',TIMESTAMP(CURDATE() - INTERVAL 8 DAY, '11:05:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (8,'en_laboratorio','Enviado a Taller de la óptica (Calama)',TIMESTAMP(CURDATE() - INTERVAL 7 DAY, '11:30:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (8,'listo','Lentes listos para retiro',TIMESTAMP(CURDATE() - INTERVAL 2 DAY, '17:45:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (9,'recibido','Pedido recibido desde la app',TIMESTAMP(CURDATE() - INTERVAL 4 DAY, '10:12:00') + INTERVAL 3 HOUR,'Cliente Particular'),
  (9,'firmado','Presupuesto aceptado con firma dibujada',TIMESTAMP(CURDATE() - INTERVAL 4 DAY, '10:15:00') + INTERVAL 3 HOUR,'Cliente Particular'),
  (9,'pago_adelanto','Seña de $41.490 recibida (tarjeta)',TIMESTAMP(CURDATE() - INTERVAL 4 DAY, '11:05:00') + INTERVAL 3 HOUR,'Camila Rojas'),
  (9,'en_laboratorio','Enviado a Laboratorio Óptico Antofagasta',TIMESTAMP(CURDATE() - INTERVAL 3 DAY, '11:30:00') + INTERVAL 3 HOUR,'Camila Rojas'),
  (10,'recibido','Pedido grupal recibido desde la app',TIMESTAMP(CURDATE() - INTERVAL 3 DAY, '09:30:00') + INTERVAL 3 HOUR,'Cliente Empresa'),
  (10,'firmado','Presupuesto aceptado por Cliente Empresa (Constructora Ejemplo SpA)',TIMESTAMP(CURDATE() - INTERVAL 3 DAY, '09:35:00') + INTERVAL 3 HOUR,'Cliente Empresa'),
  (11,'recibido','Pedido recibido desde la app',TIMESTAMP(CURDATE() - INTERVAL 2 DAY, '10:12:00') + INTERVAL 3 HOUR,'Cliente Convenio'),
  (11,'firmado','Presupuesto aceptado con firma dibujada',TIMESTAMP(CURDATE() - INTERVAL 2 DAY, '10:15:00') + INTERVAL 3 HOUR,'Cliente Convenio'),
  (12,'recibido','Pedido recibido desde la app',TIMESTAMP(CURDATE() - INTERVAL 1 DAY, '10:12:00') + INTERVAL 3 HOUR,'Cliente Áreas'),
  (12,'firmado','Presupuesto aceptado con firma dibujada',TIMESTAMP(CURDATE() - INTERVAL 1 DAY, '10:15:00') + INTERVAL 3 HOUR,'Cliente Áreas'),
  (13,'recibido','Pedido recibido desde la app',TIMESTAMP(CURDATE() - INTERVAL 0 DAY, '10:12:00') + INTERVAL 3 HOUR,'Cliente Particular'),
  (13,'firmado','Presupuesto aceptado con firma dibujada',TIMESTAMP(CURDATE() - INTERVAL 0 DAY, '10:15:00') + INTERVAL 3 HOUR,'Cliente Particular');

-- Contador de números de pedido: el último de muestra es OA-0013, así el
-- siguiente pedido que se haga desde la app es OA-0014.
INSERT INTO `pedidos_contadorpedido` (`id`, `ultimo_numero`) VALUES (1, 13);

-- Lotes de autorización (HU28): L-0001 (OA-0002) y L-0002 (OA-0003) autorizados,
-- L-0003 (OA-0006) no autorizado. Cada pedido lleva su lote, folio y respuesta (arriba).
INSERT INTO `pedidos_lote` (`id`, `convenio_id`, `estado`, `creado`, `creado_por`, `enviado`, `enviado_por`, `respondido`) VALUES
  (1, 3, 'respondido', TIMESTAMP(CURDATE() - INTERVAL 199 DAY, '09:40:00') + INTERVAL 3 HOUR, 'Trabajador Prueba', TIMESTAMP(CURDATE() - INTERVAL 199 DAY, '12:00:00') + INTERVAL 3 HOUR, 'Gerente Prueba', TIMESTAMP(CURDATE() - INTERVAL 196 DAY, '15:20:00') + INTERVAL 3 HOUR),
  (2, 1, 'respondido', TIMESTAMP(CURDATE() - INTERVAL 149 DAY, '09:40:00') + INTERVAL 3 HOUR, 'Trabajador Prueba', TIMESTAMP(CURDATE() - INTERVAL 149 DAY, '12:00:00') + INTERVAL 3 HOUR, 'Gerente Prueba', TIMESTAMP(CURDATE() - INTERVAL 146 DAY, '15:20:00') + INTERVAL 3 HOUR),
  (3, 1, 'respondido', TIMESTAMP(CURDATE() - INTERVAL 11 DAY, '09:40:00') + INTERVAL 3 HOUR, 'Trabajador Prueba', TIMESTAMP(CURDATE() - INTERVAL 11 DAY, '12:00:00') + INTERVAL 3 HOUR, 'Gerente Prueba', TIMESTAMP(CURDATE() - INTERVAL 4 DAY, '15:20:00') + INTERVAL 3 HOUR);

-- Órdenes de trabajo OT-0001 a OT-0008 (HU12) y su historial (estado "orden")
INSERT INTO `pedidos_ordentrabajo` (`id`, `pedido_id`, `laboratorio`, `responsable`, `observaciones`, `creada`) VALUES
  (1, 1, 'Taller de la óptica (Calama)', 'Trabajador Prueba', '', TIMESTAMP(CURDATE() - INTERVAL 269 DAY, '11:30:00') + INTERVAL 3 HOUR),
  (2, 2, 'Taller de la óptica (Calama)', 'Trabajador Prueba', '', TIMESTAMP(CURDATE() - INTERVAL 194 DAY, '11:30:00') + INTERVAL 3 HOUR),
  (3, 3, 'Taller de la óptica (Calama)', 'Trabajador Prueba', '', TIMESTAMP(CURDATE() - INTERVAL 144 DAY, '11:30:00') + INTERVAL 3 HOUR),
  (4, 4, 'Taller de la óptica (Calama)', 'Trabajador Prueba', '', TIMESTAMP(CURDATE() - INTERVAL 94 DAY, '11:30:00') + INTERVAL 3 HOUR),
  (5, 5, 'Taller de la óptica (Calama)', 'Trabajador Prueba', '', TIMESTAMP(CURDATE() - INTERVAL 39 DAY, '11:30:00') + INTERVAL 3 HOUR),
  (6, 7, 'Taller de la óptica (Calama)', 'Trabajador Prueba', '', TIMESTAMP(CURDATE() - INTERVAL 5 DAY, '11:30:00') + INTERVAL 3 HOUR),
  (7, 8, 'Taller de la óptica (Calama)', 'Trabajador Prueba', '', TIMESTAMP(CURDATE() - INTERVAL 7 DAY, '11:30:00') + INTERVAL 3 HOUR),
  (8, 9, 'Laboratorio Óptico Antofagasta', 'Camila Rojas', '', TIMESTAMP(CURDATE() - INTERVAL 3 DAY, '11:30:00') + INTERVAL 3 HOUR);
INSERT INTO `pedidos_historialpedido` (`pedido_id`, `estado`, `texto`, `fecha`, `responsable`) VALUES
  (1,'orden','Orden creada · Taller de la óptica (Calama)',TIMESTAMP(CURDATE() - INTERVAL 269 DAY, '11:30:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (1,'orden','Recibida del laboratorio: lentes listos',TIMESTAMP(CURDATE() - INTERVAL 267 DAY, '17:45:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (2,'orden','Orden creada · Taller de la óptica (Calama)',TIMESTAMP(CURDATE() - INTERVAL 194 DAY, '11:30:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (2,'orden','Recibida del laboratorio: lentes listos',TIMESTAMP(CURDATE() - INTERVAL 192 DAY, '17:45:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (3,'orden','Orden creada · Taller de la óptica (Calama)',TIMESTAMP(CURDATE() - INTERVAL 144 DAY, '11:30:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (3,'orden','Recibida del laboratorio: lentes listos',TIMESTAMP(CURDATE() - INTERVAL 142 DAY, '17:45:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (4,'orden','Orden creada · Taller de la óptica (Calama)',TIMESTAMP(CURDATE() - INTERVAL 94 DAY, '11:30:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (4,'orden','Recibida del laboratorio: lentes listos',TIMESTAMP(CURDATE() - INTERVAL 92 DAY, '17:45:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (5,'orden','Orden creada · Taller de la óptica (Calama)',TIMESTAMP(CURDATE() - INTERVAL 39 DAY, '11:30:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (5,'orden','Recibida del laboratorio: lentes listos',TIMESTAMP(CURDATE() - INTERVAL 37 DAY, '17:45:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (7,'orden','Orden creada · Taller de la óptica (Calama)',TIMESTAMP(CURDATE() - INTERVAL 5 DAY, '11:30:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (8,'orden','Orden creada · Taller de la óptica (Calama)',TIMESTAMP(CURDATE() - INTERVAL 7 DAY, '11:30:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (8,'orden','Recibida del laboratorio: lentes listos',TIMESTAMP(CURDATE() - INTERVAL 2 DAY, '17:45:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (9,'orden','Orden creada · Laboratorio Óptico Antofagasta',TIMESTAMP(CURDATE() - INTERVAL 3 DAY, '11:30:00') + INTERVAL 3 HOUR,'Camila Rojas');

-- Seña y saldo del 50 % (particulares e invitada). OA-0010 y OA-0013 tienen la seña pendiente.
INSERT INTO `pedidos_pago` (`pedido_id`, `tipo`, `monto`, `medio`, `comprobante`, `recibido`, `fecha`, `registrado_por`) VALUES
  (1, 'sena', 31490, 'Transferencia', '', 1, TIMESTAMP(CURDATE() - INTERVAL 270 DAY, '11:05:00') + INTERVAL 3 HOUR, 'Trabajador Prueba'),
  (1, 'saldo', 31490, 'Efectivo', '', 1, TIMESTAMP(CURDATE() - INTERVAL 265 DAY, '11:15:00') + INTERVAL 3 HOUR, 'Trabajador Prueba'),
  (4, 'sena', 52485, 'Transferencia', '', 1, TIMESTAMP(CURDATE() - INTERVAL 95 DAY, '11:05:00') + INTERVAL 3 HOUR, 'Trabajador Prueba'),
  (4, 'saldo', 52485, 'Efectivo', '', 1, TIMESTAMP(CURDATE() - INTERVAL 90 DAY, '11:15:00') + INTERVAL 3 HOUR, 'Trabajador Prueba'),
  (5, 'sena', 75485, 'Transferencia', '', 1, TIMESTAMP(CURDATE() - INTERVAL 40 DAY, '11:05:00') + INTERVAL 3 HOUR, 'Trabajador Prueba'),
  (5, 'saldo', 75485, 'Efectivo', '', 1, TIMESTAMP(CURDATE() - INTERVAL 35 DAY, '11:15:00') + INTERVAL 3 HOUR, 'Trabajador Prueba'),
  (7, 'sena', 34990, 'Transferencia', '', 1, TIMESTAMP(CURDATE() - INTERVAL 5 DAY, '11:05:00') + INTERVAL 3 HOUR, 'Trabajador Prueba'),
  (8, 'sena', 41485, 'Transferencia', '', 1, TIMESTAMP(CURDATE() - INTERVAL 8 DAY, '11:05:00') + INTERVAL 3 HOUR, 'Trabajador Prueba'),
  (9, 'sena', 41490, 'Tarjeta', '', 1, TIMESTAMP(CURDATE() - INTERVAL 4 DAY, '11:05:00') + INTERVAL 3 HOUR, 'Camila Rojas');

-- Retiros con conformidad (HU16, HU26, HU30). OA-0004 lo retiró un familiar; OA-0003
-- se confirmó con el QR de la cédula (se guarda su N° de serie, no la imagen).
INSERT INTO `pedidos_retiro` (`pedido_id`, `quien`, `nombre`, `rut`, `relacion`, `metodo`, `firma_archivo`, `serie_cedula`, `fecha`, `responsable`) VALUES
  (1, 'titular', 'Cliente Particular', '33.333.333-3', '', 'dibujo', 'sha256-61dfb9f8dbd527b3456828f811e3.png', '', TIMESTAMP(CURDATE() - INTERVAL 265 DAY, '11:20:00') + INTERVAL 3 HOUR, 'Trabajador Prueba'),
  (2, 'titular', 'Cliente Áreas', '77.777.777-7', '', 'dibujo', 'sha256-caaa5ef1977ff8c0a93d54577ce0.png', '', TIMESTAMP(CURDATE() - INTERVAL 190 DAY, '11:20:00') + INTERVAL 3 HOUR, 'Trabajador Prueba'),
  (3, 'titular', 'Cliente Convenio', '55.555.555-5', '', 'qr', '', '106123456', TIMESTAMP(CURDATE() - INTERVAL 140 DAY, '11:20:00') + INTERVAL 3 HOUR, 'Trabajador Prueba'),
  (4, 'tercero', 'Marcela Díaz Rojas', '12.345.678-5', 'Familiar', 'dibujo', 'sha256-d2c733dd96e9f46355a36b395eea.png', '', TIMESTAMP(CURDATE() - INTERVAL 90 DAY, '11:20:00') + INTERVAL 3 HOUR, 'Trabajador Prueba'),
  (5, 'titular', 'Cliente Particular', '33.333.333-3', '', 'dibujo', 'sha256-61dfb9f8dbd527b3456828f811e3.png', '', TIMESTAMP(CURDATE() - INTERVAL 35 DAY, '11:20:00') + INTERVAL 3 HOUR, 'Trabajador Prueba');

-- Garantías de muestra (HU17, HU38), una en cada etapa. Sin fotos.
--   G-0001  OA-0005 de 33.333.333-3: en revisión.
--   G-0002  OA-0003 de 55.555.555-5: enviada al laboratorio con su folio.
--   G-0003  OA-0004 de 33.333.333-3: volvió del laboratorio y está lista para
--           entregar (sirve para mostrar la entrega con firma, código o QR).
--   G-0004  OA-0002 de 77.777.777-7: entregada con código por correo.
INSERT INTO `pedidos_garantia` (`id`, `pedido_id`, `tipo`, `motivo`, `detalle`, `estado`, `laboratorio`, `accion`, `respuesta`, `creada`, `activa`, `folio_laboratorio`, `enviada_laboratorio`, `recibida_laboratorio`, `entrega_metodo`, `entrega_firma`, `entrega_serie_cedula`, `entregada`, `entregada_por`) VALUES
  (1, 5, 'garantia', 'Cristal rayado de fábrica', 'El cristal derecho apareció rayado sin haberlo golpeado.', 'en_revision', '', '', '', TIMESTAMP(CURDATE() - INTERVAL 3 DAY, '16:20:00') + INTERVAL 3 HOUR, 1, '', NULL, NULL, '', '', '', NULL, ''),
  (2, 3, 'garantia', 'Desprendimiento de tratamiento', 'El antirreflejo se está saliendo en el borde de los dos cristales.', 'en_laboratorio', 'Laboratorio Óptico Antofagasta', '', '', TIMESTAMP(CURDATE() - INTERVAL 6 DAY, '12:40:00') + INTERVAL 3 HOUR, 1, 'LOA-45821', TIMESTAMP(CURDATE() - INTERVAL 2 DAY, '11:00:00') + INTERVAL 3 HOUR, NULL, '', '', '', NULL, ''),
  (3, 4, 'garantia', 'Error de montaje', 'El cristal izquierdo quedó suelto y se sale del armazón.', 'resuelta', 'Taller de la óptica (Calama)', 'Reemplazo de cristal', 'Cambiamos el cristal izquierdo. Ya puedes retirar tus lentes.', TIMESTAMP(CURDATE() - INTERVAL 15 DAY, '10:10:00') + INTERVAL 3 HOUR, 1, 'T-0187', TIMESTAMP(CURDATE() - INTERVAL 13 DAY, '09:30:00') + INTERVAL 3 HOUR, TIMESTAMP(CURDATE() - INTERVAL 4 DAY, '17:00:00') + INTERVAL 3 HOUR, '', '', '', NULL, ''),
  (4, 2, 'garantia', 'Armazón defectuoso', 'La bisagra derecha se soltó sin ningún golpe.', 'entregada', '', 'Reparación', 'Soldamos la bisagra en la óptica.', TIMESTAMP(CURDATE() - INTERVAL 60 DAY, '15:00:00') + INTERVAL 3 HOUR, 1, '', NULL, NULL, 'codigo', '', '', TIMESTAMP(CURDATE() - INTERVAL 50 DAY, '12:30:00') + INTERVAL 3 HOUR, 'Trabajador Prueba');
INSERT INTO `pedidos_historialgarantia` (`garantia_id`, `estado`, `texto`, `fecha`, `responsable`) VALUES
  (1,'recibida','Reclamo recibido desde la app: cristal rayado de fábrica',TIMESTAMP(CURDATE() - INTERVAL 3 DAY, '16:20:00') + INTERVAL 3 HOUR,'Cliente Particular'),
  (1,'en_revision','La óptica está revisando el reclamo',TIMESTAMP(CURDATE() - INTERVAL 2 DAY, '10:30:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (2,'recibida','Reclamo recibido desde la app: desprendimiento de tratamiento',TIMESTAMP(CURDATE() - INTERVAL 6 DAY, '12:40:00') + INTERVAL 3 HOUR,'Cliente Convenio'),
  (2,'en_revision','La óptica revisa los lentes',TIMESTAMP(CURDATE() - INTERVAL 5 DAY, '10:00:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (2,'en_laboratorio','Enviada al laboratorio Laboratorio Óptico Antofagasta (folio LOA-45821)',TIMESTAMP(CURDATE() - INTERVAL 2 DAY, '11:00:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (3,'recibida','Reclamo recibido desde la app: error de montaje',TIMESTAMP(CURDATE() - INTERVAL 15 DAY, '10:10:00') + INTERVAL 3 HOUR,'Cliente Particular'),
  (3,'en_revision','La óptica revisa los lentes',TIMESTAMP(CURDATE() - INTERVAL 14 DAY, '11:00:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (3,'en_laboratorio','Enviada al laboratorio Taller de la óptica (Calama) (folio T-0187)',TIMESTAMP(CURDATE() - INTERVAL 13 DAY, '09:30:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (3,'recibida_laboratorio','Recibida del laboratorio Taller de la óptica (Calama)',TIMESTAMP(CURDATE() - INTERVAL 4 DAY, '17:00:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (3,'resuelta','Resuelta: reemplazo de cristal',TIMESTAMP(CURDATE() - INTERVAL 3 DAY, '09:15:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (4,'recibida','Reclamo recibido desde la app: armazón defectuoso',TIMESTAMP(CURDATE() - INTERVAL 60 DAY, '15:00:00') + INTERVAL 3 HOUR,'Cliente Áreas'),
  (4,'en_revision','La óptica revisa los lentes',TIMESTAMP(CURDATE() - INTERVAL 58 DAY, '10:00:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (4,'resuelta','Resuelta: reparación',TIMESTAMP(CURDATE() - INTERVAL 52 DAY, '16:00:00') + INTERVAL 3 HOUR,'Trabajador Prueba'),
  (4,'entregada','Entregada al cliente · conformidad con código por correo',TIMESTAMP(CURDATE() - INTERVAL 50 DAY, '12:30:00') + INTERVAL 3 HOUR,'Trabajador Prueba');

-- Citas (HU07).
-- C-0001: hoy a las 16:00, 55.555.555-5 en la óptica (sale en "citas de hoy" del trabajador).
-- Operativo 1: en 7 días en Minera Ejemplo (convenio 3), con la cita C-0002 de 77.777.777-7.
-- C-0003: mañana a las 10:00, 33.333.333-3 (sale el recordatorio en sus Notificaciones).
-- Hora bloqueada: en 2 días a las 12:00 (se ve en Horario de citas de la gerente).
INSERT INTO `recetas_operativo` (`id`, `nombre`, `convenio_id`, `dia`, `desde`, `hasta`, `lugar`, `cupo`, `creado_por_id`, `creado`) VALUES
  (1, 'Minera Ejemplo', 3, (CURDATE() + INTERVAL 7 DAY) + INTERVAL (CASE WEEKDAY(CURDATE() + INTERVAL 7 DAY) WHEN 5 THEN 2 WHEN 6 THEN 1 ELSE 0 END) DAY, '09:00:00', '13:00:00', 'Faena Minera Ejemplo, policlínico', 2, 1, TIMESTAMP(CURDATE() - INTERVAL 5 DAY, '09:00:00') + INTERVAL 3 HOUR);
INSERT INTO `recetas_cita` (`id`, `titular_id`, `beneficiario_id`, `para`, `para_rut`, `operativo_id`, `dia`, `hora`, `motivo`, `estado`, `creada`, `registrada_por_id`) VALUES
  (1, 5, NULL, 'Cliente Convenio', '55.555.555-5', NULL, (CURDATE()) + INTERVAL (CASE WEEKDAY(CURDATE()) WHEN 5 THEN 2 WHEN 6 THEN 1 ELSE 0 END) DAY, '16:00:00', 'Examen visual (receta nueva)', 'agendada', TIMESTAMP(CURDATE() - INTERVAL 2 DAY, '11:00:00') + INTERVAL 3 HOUR, NULL),
  (2, 7, NULL, 'Cliente Áreas', '77.777.777-7', 1, (CURDATE() + INTERVAL 7 DAY) + INTERVAL (CASE WEEKDAY(CURDATE() + INTERVAL 7 DAY) WHEN 5 THEN 2 WHEN 6 THEN 1 ELSE 0 END) DAY, '10:00:00', 'Examen visual (receta nueva)', 'agendada', TIMESTAMP(CURDATE() - INTERVAL 1 DAY, '12:00:00') + INTERVAL 3 HOUR, NULL),
  (3, 3, NULL, 'Cliente Particular', '33.333.333-3', NULL, (CURDATE() + INTERVAL 1 DAY) + INTERVAL (CASE WEEKDAY(CURDATE() + INTERVAL 1 DAY) WHEN 5 THEN 2 WHEN 6 THEN 1 ELSE 0 END) DAY, '10:00:00', 'Examen visual (receta nueva)', 'agendada', TIMESTAMP(CURDATE(), '09:00:00') + INTERVAL 3 HOUR, NULL);
INSERT INTO `recetas_horabloqueada` (`id`, `dia`, `hora`, `motivo`, `creada_por_id`, `creada`) VALUES
  (1, (CURDATE() + INTERVAL 2 DAY) + INTERVAL (CASE WEEKDAY(CURDATE() + INTERVAL 2 DAY) WHEN 5 THEN 2 WHEN 6 THEN 1 ELSE 0 END) DAY, '12:00:00', 'Capacitación del personal', 1, TIMESTAMP(CURDATE() - INTERVAL 1 DAY, '09:00:00') + INTERVAL 3 HOUR);

-- Pedido grupal (empresa sin convenio): los datos de la factura se copian al pedido
-- al aceptarlo (HU41). Aquí se copian de los datos de la empresa de su encargado.
UPDATE pedidos_pedido p
  JOIN usuarios_datosempresa e ON e.usuario_id = p.cliente_id
   SET p.factura_rut = e.rut, p.factura_razon_social = e.razon_social,
       p.factura_giro = e.giro, p.factura_direccion = e.direccion
 WHERE p.tipo_cliente = 'empresa';

COMMIT;
SET FOREIGN_KEY_CHECKS = 1;

-- Los números nuevos siguen después de los de muestra (G-0005, C-0004...).
-- Va después de COMMIT porque un ALTER TABLE confirma la transacción.
ALTER TABLE pedidos_garantia AUTO_INCREMENT = 5;
ALTER TABLE recetas_cita AUTO_INCREMENT = 4;
