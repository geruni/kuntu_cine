# E06 · Modelo de datos

> **Tipo:** especificación normativa · **Lectores:** IA implementadora, IA verificadora
> Cumple el punto 9 de la sección 14.2 de los requerimientos y RNF-REN-05. Motor: PostgreSQL 17.

## 1. Reglas generales

1. Claves primarias `id uuid` generadas en la aplicación como **UUID v7** (librería `uuid6`), salvo las indicadas.
2. Fechas `timestamptz` en UTC. Dinero `integer` en céntimos. Textos enumerados con `CHECK` (no tipos `ENUM`, para poder migrar sin bloqueo).
3. Toda columna es `NOT NULL` salvo que se marque `-- nulo:` con su motivo.
4. La integridad que protege dinero o asientos se impone **en la base de datos** (restricciones e índices únicos), no solo en el código. Es la última línea de defensa de RNF-FIA-01 y RNF-FIA-02.
5. Columnas cifradas: sufijo `_cifrado`, tipo `bytea`, formato de E10 §6. Columnas de búsqueda sobre datos cifrados: sufijo `_indice` (HMAC).
6. El usuario de base de datos de la aplicación (`kuntur_app`) no es dueño de las tablas: tiene `SELECT, INSERT, UPDATE, DELETE` en todas, excepto `auditoria` y `auditoria_ancla` (solo `SELECT, INSERT`). Las migraciones usan otro usuario (`kuntur_migraciones`).
7. **Orden de creación.** Este documento agrupa las tablas por módulo, no en orden de creación: varias claves foráneas apuntan a tablas que aparecen más abajo (`personal → sede`, `funcion → preventa`, `apartado → turno_caja`, `reembolso → diferencia_conciliacion`, `reembolso_entrada → entrada`, `entrada → cortesia`, `comprobante → cortesia`, `compra → entrada`, `asiento_funcion → entrada`). La migración inicial crea primero **todas las tablas sin esas claves** y al final las añade con `ALTER TABLE … ADD CONSTRAINT`. No copiar los bloques SQL en el orden en que aparecen aquí.

```sql
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS unaccent;
CREATE EXTENSION IF NOT EXISTS btree_gist;
CREATE EXTENSION IF NOT EXISTS citext;
```

## 2. Cuentas y seguridad (`cuentas`)

```sql
CREATE TABLE cuenta (
  id uuid PRIMARY KEY,
  tipo text NOT NULL CHECK (tipo IN ('cliente','personal')),
  correo citext,                    -- nulo: cuenta eliminada
  nombre text,                      -- nulo: cuenta eliminada
  dni_cifrado bytea,                -- nulo: solo si se pidió (RN-44)
  dni_indice bytea,                 -- nulo: ídem
  telefono_cifrado bytea,           -- nulo: opcional
  estado text NOT NULL DEFAULT 'activa' CHECK (estado IN ('activa','bloqueada','eliminada')),
  declaro_mayor_edad_en timestamptz,-- nulo: personal
  bloqueada_hasta timestamptz,      -- nulo: sin bloqueo
  creado_en timestamptz NOT NULL,
  ultimo_acceso_en timestamptz,     -- nulo: nunca entró
  eliminada_en timestamptz          -- nulo: no eliminada
);
CREATE UNIQUE INDEX cuenta_correo_uq ON cuenta (tipo, correo) WHERE estado <> 'eliminada';

CREATE TABLE personal (
  cuenta_id uuid PRIMARY KEY REFERENCES cuenta(id),
  rol text NOT NULL CHECK (rol IN ('cajero','personal_ingreso','supervisor_sede','operaciones',
                                   'gerencia_comercial','finanzas','admin_ti')),
  sede_id uuid REFERENCES sede(id), -- nulo: roles de alcance global
  contrasena_hash text NOT NULL,    -- Argon2id
  debe_cambiar_contrasena boolean NOT NULL DEFAULT true,
  totp_secreto_cifrado bytea,       -- nulo: aún no enrolado
  totp_confirmado_en timestamptz,   -- nulo: aún no enrolado
  totp_ultimo_paso bigint,          -- nulo: evita reutilizar un código TOTP
  activo boolean NOT NULL DEFAULT true,
  CHECK ((rol IN ('cajero','personal_ingreso','supervisor_sede','operaciones')) = (sede_id IS NOT NULL))
);

CREATE TABLE credencial_passkey (
  id uuid PRIMARY KEY,
  cuenta_id uuid NOT NULL REFERENCES cuenta(id),
  credencial_id bytea NOT NULL UNIQUE,
  clave_publica bytea NOT NULL,
  contador integer NOT NULL DEFAULT 0,
  nombre text NOT NULL,
  creado_en timestamptz NOT NULL,
  ultimo_uso_en timestamptz
);

CREATE TABLE codigo_acceso (
  id uuid PRIMARY KEY,
  correo citext NOT NULL,
  codigo_hash bytea NOT NULL,       -- HMAC-SHA-256(KC_CLAVE_SESION, correo || codigo)
  vence_en timestamptz NOT NULL,    -- creado_en + 10 min
  intentos integer NOT NULL DEFAULT 0,
  usado_en timestamptz,
  creado_en timestamptz NOT NULL
);
CREATE INDEX codigo_acceso_correo_idx ON codigo_acceso (correo, creado_en DESC);

CREATE TABLE sesion (
  id uuid PRIMARY KEY,
  cuenta_id uuid NOT NULL REFERENCES cuenta(id),
  token_hash bytea NOT NULL UNIQUE, -- SHA-256 del token de la cookie
  metodo text NOT NULL CHECK (metodo IN ('codigo','passkey','contrasena')),
  mfa_verificado_en timestamptz,    -- nulo: cliente, o personal que aún no pasó el TOTP
  dispositivo text NOT NULL,        -- "Chrome en Android", derivado del User-Agent
  creado_en timestamptz NOT NULL,
  ultimo_uso_en timestamptz NOT NULL,
  vence_en timestamptz NOT NULL,
  revocada_en timestamptz
);
CREATE INDEX sesion_cuenta_idx ON sesion (cuenta_id) WHERE revocada_en IS NULL;

CREATE TABLE documento_legal (
  tipo text NOT NULL CHECK (tipo IN ('terminos','privacidad','politica_cancelacion')),
  version text NOT NULL,
  contenido_md text NOT NULL,
  vigente_desde timestamptz NOT NULL,
  PRIMARY KEY (tipo, version)
);

CREATE TABLE consentimiento (       -- historial: solo se inserta
  id uuid PRIMARY KEY,
  cuenta_id uuid NOT NULL REFERENCES cuenta(id),
  tipo text NOT NULL CHECK (tipo IN ('terminos','privacidad','marketing')),
  version text NOT NULL,
  otorgado boolean NOT NULL,
  registrado_en timestamptz NOT NULL
);
CREATE INDEX consentimiento_cuenta_idx ON consentimiento (cuenta_id, tipo, registrado_en DESC);
```

## 3. Catálogo (`catalogo`)

```sql
CREATE TABLE sede (
  id uuid PRIMARY KEY,
  codigo text NOT NULL UNIQUE,      -- LOL, SMG, SUR, AQP, TRU, CUS
  nombre text NOT NULL,
  ciudad text NOT NULL,
  zona_precio text NOT NULL CHECK (zona_precio IN ('lima','provincia')),
  direccion text NOT NULL,
  activa boolean NOT NULL DEFAULT true
);

CREATE TABLE sala (
  id uuid PRIMARY KEY,
  sede_id uuid NOT NULL REFERENCES sede(id),
  numero integer NOT NULL,
  tipo text NOT NULL CHECK (tipo IN ('regular','3d','prime')),
  capacidad integer NOT NULL CHECK (capacidad > 0),
  activa boolean NOT NULL DEFAULT true,
  UNIQUE (sede_id, numero)
);

CREATE TABLE asiento (
  id uuid PRIMARY KEY,
  sala_id uuid NOT NULL REFERENCES sala(id),
  fila text NOT NULL,               -- 'A'..'Z'
  numero integer NOT NULL,
  etiqueta text NOT NULL,           -- 'F-12'
  tipo text NOT NULL CHECK (tipo IN ('regular','prime','silla_ruedas','acompanante')),
  clase_precio text NOT NULL CHECK (clase_precio IN ('regular','prime')),
  columna integer NOT NULL,         -- posición en la cuadrícula del mapa (los pasillos dejan huecos)
  pareja_asiento_id uuid REFERENCES asiento(id), -- nulo: une silla_ruedas con su acompanante
  activo boolean NOT NULL DEFAULT true,
  UNIQUE (sala_id, fila, numero),
  UNIQUE (sala_id, fila, columna)
);

CREATE TABLE pelicula (
  id uuid PRIMARY KEY,
  titulo text NOT NULL,
  titulo_busqueda text NOT NULL,    -- minúsculas y sin tildes; lo llena el servicio
  sinopsis text NOT NULL,
  duracion_min integer NOT NULL CHECK (duracion_min BETWEEN 30 AND 300),
  clasificacion text NOT NULL CHECK (clasificacion IN ('APT','M14','M18')),
  generos text[] NOT NULL DEFAULT '{}',
  poster_url text NOT NULL,
  estreno_en date NOT NULL,
  popularidad_estimada numeric(3,2) NOT NULL DEFAULT 0.50
    CHECK (popularidad_estimada BETWEEN 0 AND 1),  -- la estima operaciones; la usa el pronóstico
  activa boolean NOT NULL DEFAULT true
);
CREATE INDEX pelicula_titulo_trgm ON pelicula USING gin (titulo_busqueda gin_trgm_ops);

CREATE TABLE funcion (
  id uuid PRIMARY KEY,
  pelicula_id uuid NOT NULL REFERENCES pelicula(id),
  sala_id uuid NOT NULL REFERENCES sala(id),
  sede_id uuid NOT NULL REFERENCES sede(id),   -- copia de sala.sede_id para filtrar sin unir
  formato text NOT NULL CHECK (formato IN ('2D','3D')),
  idioma text NOT NULL CHECK (idioma IN ('doblada','subtitulada')),
  inicia_en timestamptz NOT NULL,
  termina_en timestamptz NOT NULL,             -- inicia_en + duracion + publicidad_min (RN-01)
  ocupa_sala_hasta timestamptz NOT NULL,       -- termina_en + limpieza_min (RN-02)
  venta_desde timestamptz NOT NULL,            -- S-19
  estado text NOT NULL DEFAULT 'programada'
    CHECK (estado IN ('programada','en_venta','en_preventa','en_curso','finalizada','cancelada')),
  preventa_id uuid REFERENCES preventa(id),    -- nulo: sin preventa
  reprogramada_desde_id uuid REFERENCES funcion(id), -- nulo: no es reprogramación
  capacidad integer NOT NULL,
  cancelada_en timestamptz,
  motivo_cancelacion text,
  creado_en timestamptz NOT NULL,
  CHECK (termina_en > inicia_en AND ocupa_sala_hasta >= termina_en),
  CONSTRAINT funcion_sin_cruce EXCLUDE USING gist (
    sala_id WITH =, tstzrange(inicia_en, ocupa_sala_hasta, '[)') WITH &&
  ) WHERE (estado <> 'cancelada')              -- RN-02, INV-12
);
CREATE INDEX funcion_cartelera_idx ON funcion (sede_id, inicia_en)
  WHERE estado IN ('en_venta','en_preventa');
CREATE INDEX funcion_pelicula_idx ON funcion (pelicula_id, inicia_en)
  WHERE estado IN ('en_venta','en_preventa');
CREATE INDEX funcion_reloj_idx ON funcion (estado, inicia_en)
  WHERE estado IN ('programada','en_venta','en_preventa','en_curso');
```

RN-03 (3D solo en sala `3d`) se valida en el servicio **y** con un disparador `funcion_valida_formato` (`BEFORE INSERT OR UPDATE`) que rechaza `formato = '3D'` si `sala.tipo <> '3d'`.

Al crear una función, el servicio inserta en la misma transacción una fila de `asiento_funcion` por cada asiento activo de la sala y una fila de `aforo_funcion`.

## 4. Precios y parámetros (`precios`, `parametros`)

```sql
CREATE TABLE tipo_entrada (         -- semilla: adulto, nino, adulto_mayor, discapacidad (E02 §6); gerencia crea otros (RF-GER-15)
  codigo text PRIMARY KEY CHECK (codigo ~ '^[a-z][a-z_]{2,19}$'),
  abreviatura text NOT NULL UNIQUE CHECK (abreviatura ~ '^[A-Z]{2}$' AND abreviatura <> 'CO'), -- va en el QR (E09 §9.1)
  nombre text NOT NULL,
  descuento_pct numeric(5,2) NOT NULL CHECK (descuento_pct >= 0 AND descuento_pct < 100),
  requiere_documento boolean NOT NULL,
  documento_texto text,             -- nulo: tipo sin documento; "DNI que acredite 60 años o más", etc.
  revendible boolean NOT NULL,      -- solo 'adulto' (RN-31)
  activo boolean NOT NULL DEFAULT true,
  CHECK (descuento_pct = 0 OR (requiere_documento AND documento_texto IS NOT NULL)),  -- RN-17: toda tarifa reducida exige documento
  CHECK (NOT revendible OR codigo = 'adulto'),                                       -- RN-31
  CHECK (codigo <> 'adulto' OR descuento_pct = 0)
);

CREATE TABLE version_precios (
  id uuid PRIMARY KEY,
  numero integer NOT NULL UNIQUE,
  estado text NOT NULL DEFAULT 'borrador'
    CHECK (estado IN ('borrador','pendiente_aprobacion','aprobada','rechazada')),
  tope_descuento_pct numeric(5,2) NOT NULL DEFAULT 50 CHECK (tope_descuento_pct BETWEEN 0 AND 90),
  vigente_desde timestamptz,        -- nulo: aún no publicada
  vigente_hasta timestamptz,        -- nulo: sin fin
  basada_en_id uuid REFERENCES version_precios(id),
  creado_por uuid NOT NULL REFERENCES cuenta(id),
  aprobado_por uuid REFERENCES cuenta(id),
  nota text NOT NULL DEFAULT '',
  creado_en timestamptz NOT NULL,
  CHECK (estado <> 'aprobada' OR vigente_desde IS NOT NULL),
  CHECK (vigente_hasta IS NULL OR vigente_hasta > vigente_desde)
);

CREATE TABLE precio_base (
  version_id uuid NOT NULL REFERENCES version_precios(id),
  sede_id uuid NOT NULL REFERENCES sede(id),
  formato text NOT NULL CHECK (formato IN ('2D','3D')),
  clase_precio text NOT NULL CHECK (clase_precio IN ('regular','prime')),
  monto_centimos integer NOT NULL CHECK (monto_centimos > 0 AND monto_centimos % 50 = 0),
  piso_centimos integer NOT NULL CHECK (piso_centimos >= 50 AND piso_centimos % 50 = 0),
  techo_centimos integer NOT NULL CHECK (techo_centimos % 50 = 0),
  PRIMARY KEY (version_id, sede_id, formato, clase_precio),
  CHECK (piso_centimos <= monto_centimos AND monto_centimos <= techo_centimos)
);

CREATE TABLE regla_precio (
  id uuid PRIMARY KEY,
  version_id uuid NOT NULL REFERENCES version_precios(id),
  nombre text NOT NULL,
  prioridad integer NOT NULL,       -- orden de aplicación y de presentación
  ajuste_pct numeric(6,2) NOT NULL CHECK (ajuste_pct > -100 AND ajuste_pct <= 200 AND ajuste_pct <> 0),
  condiciones jsonb NOT NULL,       -- esquema en E09 §2.2
  activa boolean NOT NULL DEFAULT true
);
CREATE INDEX regla_precio_version_idx ON regla_precio (version_id);

CREATE TABLE parametro (
  clave text PRIMARY KEY,
  valor jsonb NOT NULL,
  minimo numeric,                   -- nulo: sin límite
  maximo numeric,                   -- nulo: sin límite
  descripcion text NOT NULL,
  actualizado_por uuid REFERENCES cuenta(id),
  actualizado_en timestamptz NOT NULL
);
```

La versión **vigente** en un instante `t` es la versión `aprobada` con mayor `vigente_desde ≤ t` y (`vigente_hasta IS NULL` o `vigente_hasta > t`). No hay estado "vigente": se calcula. Una versión `aprobada` es **inmutable**; volver a una anterior es crear un borrador que la copia (RF-GER-06).

## 5. Inventario de asientos (`inventario`)

```sql
CREATE TABLE apartado (
  id uuid PRIMARY KEY,
  funcion_id uuid NOT NULL REFERENCES funcion(id),
  canal text NOT NULL CHECK (canal IN ('web','taquilla','interno')),
  cuenta_id uuid REFERENCES cuenta(id),          -- nulo: taquilla e interno sin cuenta
  turno_caja_id uuid REFERENCES turno_caja(id),  -- nulo: web e interno
  estado text NOT NULL DEFAULT 'activo'
    CHECK (estado IN ('activo','convertido','vencido','cancelado','fallido')),
  ambito_fila text NOT NULL,                     -- 'general' | 'preventa-<uuid>'
  version_precios_id uuid NOT NULL REFERENCES version_precios(id),
  creado_en timestamptz NOT NULL,
  vence_en timestamptz NOT NULL,                 -- creado_en + apartado_duracion_seg; no se modifica
  cerrado_en timestamptz,
  CHECK (canal <> 'web' OR cuenta_id IS NOT NULL),
  CHECK (canal <> 'taquilla' OR turno_caja_id IS NOT NULL)
);
CREATE UNIQUE INDEX apartado_activo_cuenta_uq ON apartado (funcion_id, cuenta_id)
  WHERE estado = 'activo' AND canal = 'web';               -- RN-12, INV-11
CREATE UNIQUE INDEX apartado_activo_turno_uq ON apartado (funcion_id, turno_caja_id)
  WHERE estado = 'activo' AND canal = 'taquilla';
CREATE INDEX apartado_vence_idx ON apartado (vence_en) WHERE estado = 'activo';

CREATE TABLE apartado_asiento (
  apartado_id uuid NOT NULL REFERENCES apartado(id),
  asiento_id uuid NOT NULL REFERENCES asiento(id),
  precio_adulto_centimos integer NOT NULL CHECK (precio_adulto_centimos > 0),
  precios_por_tipo jsonb NOT NULL,   -- {"adulto":1800,"nino":1250,"adulto_mayor":1250,"discapacidad":1250}
  detalle_precio jsonb NOT NULL,     -- base, reglas aplicadas, factor, tope, piso y techo (E09 §2.4)
  PRIMARY KEY (apartado_id, asiento_id)
);

CREATE TABLE asiento_funcion (
  funcion_id uuid NOT NULL REFERENCES funcion(id),
  asiento_id uuid NOT NULL REFERENCES asiento(id),
  estado text NOT NULL DEFAULT 'libre' CHECK (estado IN ('libre','apartado','vendido','bloqueado')),
  apartado_id uuid REFERENCES apartado(id),  -- nulo: no apartado
  entrada_id uuid,                           -- nulo: no vendido (FK a entrada, diferida)
  motivo_bloqueo text,                       -- nulo: no bloqueado
  version integer NOT NULL DEFAULT 0,        -- sube en cada cambio; ordena los eventos en vivo
  actualizado_en timestamptz NOT NULL,
  PRIMARY KEY (funcion_id, asiento_id),
  CHECK ((estado = 'apartado') = (apartado_id IS NOT NULL)),
  CHECK ((estado = 'vendido') = (entrada_id IS NOT NULL)),
  CHECK ((estado = 'bloqueado') = (motivo_bloqueo IS NOT NULL))
) WITH (fillfactor = 80);                    -- deja espacio para actualizaciones HOT
CREATE INDEX asiento_funcion_apartado_idx ON asiento_funcion (apartado_id) WHERE apartado_id IS NOT NULL;
```

## 6. Fila (`fila`)

```sql
CREATE TABLE preventa (
  id uuid PRIMARY KEY,
  pelicula_id uuid NOT NULL REFERENCES pelicula(id),
  nombre text NOT NULL,
  inicia_en timestamptz NOT NULL,              -- apertura de la fila (RN-40)
  ritmo_admision_por_min integer NOT NULL CHECK (ritmo_admision_por_min BETWEEN 1 AND 5000),
  max_activos integer NOT NULL DEFAULT 2000 CHECK (max_activos BETWEEN 1 AND 2000),
  max_asientos_por_compra integer NOT NULL CHECK (max_asientos_por_compra BETWEEN 1 AND 10),
  max_asientos_por_cuenta integer NOT NULL CHECK (max_asientos_por_cuenta >= 1),
  estado text NOT NULL DEFAULT 'programada' CHECK (estado IN ('programada','abierta','agotada','cerrada')),
  creado_por uuid NOT NULL REFERENCES cuenta(id),
  creado_en timestamptz NOT NULL,
  cerrada_en timestamptz
);
CREATE UNIQUE INDEX preventa_viva_uq ON preventa (pelicula_id) WHERE estado IN ('programada','abierta');
```

El estado de la cola (turnos, orden, pases) vive en Redis (E02 §13, E09 §6). `preventa` es la configuración durable; al arrancar y en cada ciclo, el `worker` copia `ritmo_admision_por_min`, `max_activos` y `estado` a `kc:fila:<ambito>:estado`.

## 7. Compras y pagos (`compras`, `pagos`)

```sql
CREATE TABLE compra (
  id uuid PRIMARY KEY,
  codigo text NOT NULL UNIQUE,                 -- 'KC-7H2K9QXM'
  canal text NOT NULL CHECK (canal IN ('web','taquilla')),
  origen text NOT NULL DEFAULT 'venta' CHECK (origen IN ('venta','reventa','regularizacion')),
  cuenta_id uuid REFERENCES cuenta(id),        -- nulo: venta anónima en taquilla (RN-26)
  turno_caja_id uuid REFERENCES turno_caja(id),-- nulo: web
  funcion_id uuid NOT NULL REFERENCES funcion(id), -- función de la venta original. Tras un cambio de función (RN-29)
                                               -- las entradas nuevas están en otra: la función de una entrada es SIEMPRE entrada.funcion_id
  apartado_id uuid UNIQUE REFERENCES apartado(id), -- nulo: reventa o regularización
  oferta_reventa_id uuid,                      -- nulo: venta o regularización
  entrada_regularizada_id uuid REFERENCES entrada(id), -- nulo: salvo origen 'regularizacion' (E09 §17.3)
  estado text NOT NULL DEFAULT 'iniciada'
    CHECK (estado IN ('iniciada','cobrada','completada','fallida','expirada','reembolsando','reembolsada')),
  total_centimos integer NOT NULL CHECK (total_centimos > 0),
  comprobante_tipo text NOT NULL CHECK (comprobante_tipo IN ('boleta','factura')),
  receptor_doc_tipo text CHECK (receptor_doc_tipo IN ('dni','ruc')), -- nulo: boleta sin documento
  receptor_doc_cifrado bytea,
  receptor_nombre text,                        -- razón social (factura) o nombre (boleta con DNI)
  correo_entrega citext,                       -- nulo: taquilla sin correo
  vence_en timestamptz NOT NULL,               -- vencimiento del apartado o de la reserva de la oferta
  rechazos integer NOT NULL DEFAULT 0,
  motivo_fin text,                             -- nulo: motivo de fallida, expirada o reembolso
  creado_en timestamptz NOT NULL,
  cobrada_en timestamptz,
  completada_en timestamptz,
  finalizada_en timestamptz,
  CHECK ((canal = 'web') = (cuenta_id IS NOT NULL)),
  CHECK ((canal = 'taquilla') = (turno_caja_id IS NOT NULL)),
  CHECK ((origen = 'venta') = (apartado_id IS NOT NULL)),
  CHECK ((origen = 'reventa') = (oferta_reventa_id IS NOT NULL)),
  CHECK ((origen = 'regularizacion') = (entrada_regularizada_id IS NOT NULL)),
  CHECK (origen <> 'regularizacion' OR canal = 'taquilla'),
  CHECK (comprobante_tipo <> 'factura' OR receptor_doc_tipo = 'ruc')
);
CREATE INDEX compra_cuenta_idx ON compra (cuenta_id, creado_en DESC);
CREATE INDEX compra_funcion_idx ON compra (funcion_id) WHERE estado = 'completada';
CREATE INDEX compra_pendiente_idx ON compra (estado, creado_en)
  WHERE estado IN ('iniciada','cobrada','reembolsando');

CREATE TABLE compra_item (
  id uuid PRIMARY KEY,
  compra_id uuid NOT NULL REFERENCES compra(id),
  asiento_id uuid NOT NULL REFERENCES asiento(id),
  tipo_entrada text NOT NULL REFERENCES tipo_entrada(codigo),
  precio_centimos integer NOT NULL CHECK (precio_centimos > 0 AND precio_centimos % 50 = 0), -- INV-10
  precio_adulto_centimos integer NOT NULL,
  detalle_precio jsonb NOT NULL,
  UNIQUE (compra_id, asiento_id)
);

CREATE TABLE intento_pago (
  id uuid PRIMARY KEY,                         -- se envía a la pasarela como clave de idempotencia
  compra_id uuid NOT NULL REFERENCES compra(id),
  clave_idempotencia uuid NOT NULL,            -- cabecera Idempotency-Key del cliente
  huella_peticion bytea NOT NULL,              -- SHA-256(medio || token): detecta reutilización de la clave
  medio text NOT NULL CHECK (medio IN ('yape','tarjeta','efectivo')),
  pasarela text NOT NULL CHECK (pasarela IN ('simulada','mercadopago','caja')),
  estado text NOT NULL CHECK (estado IN ('en_proceso','aprobado','rechazado')),
  monto_centimos integer NOT NULL CHECK (monto_centimos > 0),
  referencia_pasarela text,                    -- nulo: aún sin respuesta
  motivo_rechazo text,
  reintentable boolean,
  resuelto_por text CHECK (resuelto_por IN ('respuesta','aviso','conciliacion','caja')),
  creado_en timestamptz NOT NULL,
  resuelto_en timestamptz,
  UNIQUE (compra_id, clave_idempotencia)       -- RF-SIS-01
);
CREATE UNIQUE INDEX intento_pago_en_proceso_uq ON intento_pago (compra_id) WHERE estado = 'en_proceso';
CREATE UNIQUE INDEX intento_pago_aprobado_uq ON intento_pago (compra_id) WHERE estado = 'aprobado'; -- INV-04
CREATE UNIQUE INDEX intento_pago_referencia_uq ON intento_pago (pasarela, referencia_pasarela)
  WHERE referencia_pasarela IS NOT NULL;
CREATE INDEX intento_pago_pendiente_idx ON intento_pago (creado_en) WHERE estado = 'en_proceso';

CREATE TABLE webhook_pasarela (
  id uuid PRIMARY KEY,
  pasarela text NOT NULL,
  evento_id text NOT NULL,                     -- identificador del aviso según la pasarela
  tipo text NOT NULL,
  cuerpo jsonb NOT NULL,                       -- sin datos de tarjeta
  recibido_en timestamptz NOT NULL,
  procesado_en timestamptz,
  UNIQUE (pasarela, evento_id)                 -- un aviso repetido no se procesa dos veces
);

CREATE TABLE reembolso (
  id uuid PRIMARY KEY,
  compra_id uuid REFERENCES compra(id),               -- nulo: solo motivo 'pago_sin_compra'
  intento_pago_id uuid REFERENCES intento_pago(id),   -- nulo: solo motivo 'pago_sin_compra'
  pasarela text NOT NULL,                             -- 'simulada' | 'mercadopago' | 'caja'
  cargo_referencia text,                              -- nulo: efectivo. Id del cargo en la pasarela que se devuelve
  diferencia_conciliacion_id uuid REFERENCES diferencia_conciliacion(id), -- nulo: salvo 'pago_sin_compra'
  motivo text NOT NULL CHECK (motivo IN ('falla_post_cobro','cancelacion_cliente','cancelacion_funcion',
                                         'manual_reclamo','pago_a_vendedor_reventa','pago_sin_compra')),
  monto_centimos integer NOT NULL CHECK (monto_centimos > 0),
  medio text NOT NULL CHECK (medio IN ('yape','tarjeta','efectivo')),
  estado text NOT NULL DEFAULT 'pendiente'
    CHECK (estado IN ('pendiente','en_proceso','completado','pendiente_en_taquilla','requiere_revision')),
  clave_idempotencia text NOT NULL UNIQUE,     -- clave natural, p. ej. 'cancelacion:<compra_id>'
  referencia_pasarela text,
  solicitado_por uuid REFERENCES cuenta(id),   -- nulo: lo pidió el sistema
  motivo_texto text,                           -- obligatorio si motivo = 'manual_reclamo'
  oferta_reventa_id uuid,                      -- nulo: solo en pago_a_vendedor_reventa
  intentos integer NOT NULL DEFAULT 0,
  proximo_intento_en timestamptz NOT NULL,
  ultimo_error text,
  creado_en timestamptz NOT NULL,
  completado_en timestamptz,
  CHECK (motivo <> 'manual_reclamo' OR (motivo_texto IS NOT NULL AND solicitado_por IS NOT NULL)),
  CHECK ((motivo = 'pago_sin_compra') = (compra_id IS NULL)),
  CHECK ((compra_id IS NULL) = (intento_pago_id IS NULL)),
  CHECK ((motivo = 'pago_sin_compra') = (diferencia_conciliacion_id IS NOT NULL)),
  CHECK (medio = 'efectivo' OR cargo_referencia IS NOT NULL)
);
CREATE INDEX reembolso_pendiente_idx ON reembolso (proximo_intento_en) WHERE estado IN ('pendiente','en_proceso');

CREATE TABLE reembolso_entrada (
  reembolso_id uuid NOT NULL REFERENCES reembolso(id),
  entrada_id uuid NOT NULL REFERENCES entrada(id),
  PRIMARY KEY (reembolso_id, entrada_id)
);

CREATE TABLE diferencia_conciliacion (
  id uuid PRIMARY KEY,
  tipo text NOT NULL CHECK (tipo IN ('pago_sin_compra','compra_sin_pago','monto_distinto',
                                     'reembolso_sin_registro','reembolso_no_ejecutado')),
  pasarela text NOT NULL,
  referencia_pasarela text,
  compra_id uuid REFERENCES compra(id),
  monto_pasarela_centimos integer,
  monto_sistema_centimos integer,
  estado text NOT NULL DEFAULT 'abierta' CHECK (estado IN ('abierta','resuelta')),
  detectada_en timestamptz NOT NULL,
  resuelta_por uuid REFERENCES cuenta(id),
  resolucion text,
  resuelta_en timestamptz
);
CREATE UNIQUE INDEX diferencia_abierta_uq ON diferencia_conciliacion (tipo, pasarela, referencia_pasarela)
  WHERE estado = 'abierta';

CREATE TABLE opcion_cancelacion (
  id uuid PRIMARY KEY,
  compra_id uuid NOT NULL REFERENCES compra(id),
  funcion_id uuid NOT NULL REFERENCES funcion(id),         -- la función cancelada
  funcion_sugerida_id uuid REFERENCES funcion(id),         -- nulo: no hubo reprogramación
  estado text NOT NULL DEFAULT 'pendiente'
    CHECK (estado IN ('pendiente','reembolso_elegido','cambio_elegido','reembolso_automatico')),
  monto_centimos integer NOT NULL,                         -- lo que se reembolsaría
  entradas uuid[] NOT NULL,                                -- entradas anuladas por la cancelación
  funcion_destino_id uuid REFERENCES funcion(id),
  vence_en timestamptz NOT NULL,                           -- cancelación + 48 h (RN-29)
  resuelta_en timestamptz,
  UNIQUE (compra_id, funcion_id)
);
CREATE INDEX opcion_cancelacion_vence_idx ON opcion_cancelacion (vence_en) WHERE estado = 'pendiente';
```

## 8. Entradas e ingreso (`entradas`, `ingreso`)

```sql
CREATE TABLE llave_firma (
  kid text PRIMARY KEY,                        -- 'k1', 'k2', …
  algoritmo text NOT NULL DEFAULT 'Ed25519',
  clave_publica bytea NOT NULL,                -- 32 bytes
  clave_privada_cifrada bytea,                 -- nulo: llave retirada
  estado text NOT NULL CHECK (estado IN ('activa','solo_verificacion','retirada')),
  creada_en timestamptz NOT NULL
);
CREATE UNIQUE INDEX llave_firma_activa_uq ON llave_firma ((true)) WHERE estado = 'activa';

CREATE TABLE entrada (
  id uuid PRIMARY KEY,
  compra_id uuid REFERENCES compra(id),        -- nulo: cortesía
  compra_item_id uuid REFERENCES compra_item(id),
  cortesia_id uuid REFERENCES cortesia(id),    -- nulo: no es cortesía
  funcion_id uuid NOT NULL REFERENCES funcion(id),
  asiento_id uuid NOT NULL REFERENCES asiento(id),
  asiento_etiqueta text NOT NULL,              -- copia: la entrada se lee sin unir tablas
  cuenta_id uuid REFERENCES cuenta(id),        -- nulo: taquilla anónima o cortesía sin cuenta
  tipo_entrada text NOT NULL REFERENCES tipo_entrada(codigo),
  es_cortesia boolean NOT NULL DEFAULT false,
  precio_centimos integer NOT NULL,
  estado text NOT NULL DEFAULT 'vigente'
    CHECK (estado IN ('vigente','en_reventa','usada','anulada','vencida')),
  requiere_documento boolean NOT NULL,         -- tarifa reducida (RN-17)
  entrada_origen_id uuid REFERENCES entrada(id), -- nulo: la entrada que reemplaza (reventa, cambio)
  motivo_anulacion text,
  fuera boolean NOT NULL DEFAULT false,        -- hay una salida temporal sin reingreso (RN-37)
  kid text NOT NULL REFERENCES llave_firma(kid),
  emitida_en timestamptz NOT NULL,
  usada_en timestamptz,
  anulada_en timestamptz,
  CHECK (es_cortesia = (cortesia_id IS NOT NULL)),
  CHECK ((es_cortesia AND precio_centimos = 0) OR (NOT es_cortesia AND precio_centimos > 0))
);
CREATE UNIQUE INDEX entrada_viva_uq ON entrada (funcion_id, asiento_id)
  WHERE estado IN ('vigente','en_reventa','usada');        -- INV-01: imposible vender dos veces
CREATE INDEX entrada_cuenta_idx ON entrada (cuenta_id, funcion_id);
CREATE INDEX entrada_compra_idx ON entrada (compra_id);
CREATE INDEX entrada_funcion_idx ON entrada (funcion_id);

ALTER TABLE asiento_funcion
  ADD CONSTRAINT asiento_funcion_entrada_fk FOREIGN KEY (entrada_id) REFERENCES entrada(id)
  DEFERRABLE INITIALLY DEFERRED;

CREATE TABLE dispositivo (
  id uuid PRIMARY KEY,                         -- lo genera el lector al registrarse
  sede_id uuid NOT NULL REFERENCES sede(id),
  nombre text NOT NULL,                        -- 'Puerta sala 3'
  registrado_por uuid NOT NULL REFERENCES cuenta(id),
  ultimo_latido_en timestamptz,
  ultima_sincronizacion_en timestamptz,
  pendientes_reportados integer NOT NULL DEFAULT 0,
  funciones_activas uuid[] NOT NULL DEFAULT '{}',
  creado_en timestamptz NOT NULL
);

CREATE TABLE validacion (
  id uuid PRIMARY KEY,                         -- lo genera el lector: reenviar no duplica (RF-ING-02)
  entrada_id uuid REFERENCES entrada(id),      -- nulo: QR ilegible o falso
  funcion_id uuid REFERENCES funcion(id),
  dispositivo_id uuid NOT NULL REFERENCES dispositivo(id),
  personal_id uuid NOT NULL REFERENCES cuenta(id),
  tipo text NOT NULL CHECK (tipo IN ('ingreso','salida','reingreso')),
  modo text NOT NULL CHECK (modo IN ('en_linea','sin_conexion')),
  resultado text NOT NULL CHECK (resultado IN ('aceptada','rechazada')),
  motivo_rechazo text,                         -- nulo: aceptada (valores de E02 §11)
  conflicto text NOT NULL DEFAULT 'ninguno' CHECK (conflicto IN ('ninguno','duplicada','entrada_no_vigente')),
  conflicto_con_id uuid REFERENCES validacion(id),
  ocurrida_en timestamptz NOT NULL,            -- reloj del lector
  hlc text NOT NULL,                           -- reloj lógico híbrido, ancho fijo (E02 §14): ordenar como texto es correcto
  recibida_en timestamptz NOT NULL             -- reloj del servidor
);
CREATE INDEX validacion_entrada_idx ON validacion (entrada_id);
CREATE INDEX validacion_funcion_idx ON validacion (funcion_id, recibida_en);

CREATE TABLE aforo_funcion (
  funcion_id uuid PRIMARY KEY REFERENCES funcion(id),
  sede_id uuid NOT NULL REFERENCES sede(id),
  capacidad integer NOT NULL,
  ingresos integer NOT NULL DEFAULT 0,
  salidas integer NOT NULL DEFAULT 0,
  reingresos integer NOT NULL DEFAULT 0,
  dentro integer NOT NULL DEFAULT 0 CHECK (dentro >= 0),   -- INV-16
  alerta_emitida_en timestamptz
);
```

## 9. Reventa, comprobantes, caja, cortesías, aprobaciones

```sql
CREATE TABLE oferta_reventa (
  id uuid PRIMARY KEY,
  entrada_id uuid NOT NULL REFERENCES entrada(id),
  funcion_id uuid NOT NULL REFERENCES funcion(id),
  vendedor_cuenta_id uuid NOT NULL REFERENCES cuenta(id),
  precio_centimos integer NOT NULL CHECK (precio_centimos > 0 AND precio_centimos % 50 = 0),
  comision_centimos integer NOT NULL CHECK (comision_centimos >= 0),
  neto_centimos integer NOT NULL CHECK (neto_centimos > 0),
  estado text NOT NULL DEFAULT 'publicada' CHECK (estado IN ('publicada','vendida','retirada','expirada')),
  reserva_compra_id uuid REFERENCES compra(id),  -- nulo: sin comprador en curso
  reserva_vence_en timestamptz,
  compra_id uuid REFERENCES compra(id),          -- nulo: la compra que la adquirió
  entrada_nueva_id uuid REFERENCES entrada(id),
  motivo_cierre text,
  publicada_en timestamptz NOT NULL,
  cerrada_en timestamptz,
  CHECK (neto_centimos = precio_centimos - comision_centimos)
);
CREATE UNIQUE INDEX oferta_publicada_uq ON oferta_reventa (entrada_id) WHERE estado = 'publicada';
CREATE INDEX oferta_funcion_idx ON oferta_reventa (funcion_id) WHERE estado = 'publicada';

CREATE TABLE serie_comprobante (
  serie text PRIMARY KEY,                        -- B001, F001, BC01, FC01
  tipo text NOT NULL CHECK (tipo IN ('boleta','factura','nota_credito')),
  ultimo_numero integer NOT NULL DEFAULT 0
);

CREATE TABLE comprobante (
  id uuid PRIMARY KEY,
  tipo text NOT NULL CHECK (tipo IN ('boleta','factura','nota_credito')),
  serie text REFERENCES serie_comprobante(serie),  -- nulo: aún pendiente
  numero integer,                                  -- nulo: aún pendiente
  compra_id uuid REFERENCES compra(id),            -- nulo: comprobante de cortesía
  cortesia_id uuid REFERENCES cortesia(id),
  reembolso_id uuid REFERENCES reembolso(id),      -- nulo: no es nota de crédito
  comprobante_afectado_id uuid REFERENCES comprobante(id), -- nulo: no es nota de crédito
  receptor_doc_tipo text,
  receptor_doc_cifrado bytea,
  receptor_nombre text,
  total_centimos integer NOT NULL CHECK (total_centimos >= 0),
  base_imponible_centimos integer NOT NULL,
  igv_centimos integer NOT NULL,
  es_gratuita boolean NOT NULL DEFAULT false,      -- cortesía (AV-04)
  detalle jsonb NOT NULL,                          -- líneas: descripción, cantidad, precio
  estado text NOT NULL DEFAULT 'pendiente' CHECK (estado IN ('pendiente','emitido','rechazado')),
  clave_idempotencia text NOT NULL UNIQUE,         -- 'compra:<id>', 'reembolso:<id>', 'cortesia:<id>'
  referencia_proveedor text,
  respuesta_proveedor jsonb,
  intentos integer NOT NULL DEFAULT 0,
  proximo_intento_en timestamptz NOT NULL,         -- lo usa el trabajo emitir_comprobantes
  creado_en timestamptz NOT NULL,
  emitido_en timestamptz,
  UNIQUE (serie, numero),
  CHECK ((tipo = 'nota_credito') = (comprobante_afectado_id IS NOT NULL)),
  CHECK (total_centimos = base_imponible_centimos + igv_centimos)
);
CREATE INDEX comprobante_compra_idx ON comprobante (compra_id);
CREATE INDEX comprobante_pendiente_idx ON comprobante (proximo_intento_en) WHERE estado = 'pendiente';

CREATE TABLE turno_caja (
  id uuid PRIMARY KEY,
  cajero_id uuid NOT NULL REFERENCES cuenta(id),
  sede_id uuid NOT NULL REFERENCES sede(id),
  estado text NOT NULL DEFAULT 'abierto' CHECK (estado IN ('abierto','cerrado')),
  fondo_inicial_centimos integer NOT NULL CHECK (fondo_inicial_centimos >= 0),
  efectivo_esperado_centimos integer,            -- nulo: turno abierto
  efectivo_contado_centimos integer,
  diferencia_centimos integer,
  motivo_diferencia text,
  abierto_en timestamptz NOT NULL,
  cerrado_en timestamptz,
  CHECK (estado = 'abierto' OR (efectivo_contado_centimos IS NOT NULL AND diferencia_centimos IS NOT NULL)),
  CHECK (COALESCE(diferencia_centimos, 0) = 0 OR motivo_diferencia IS NOT NULL)   -- RN-46
);
CREATE UNIQUE INDEX turno_caja_abierto_uq ON turno_caja (cajero_id) WHERE estado = 'abierto';

CREATE TABLE movimiento_caja (
  id uuid PRIMARY KEY,
  turno_caja_id uuid NOT NULL REFERENCES turno_caja(id),
  tipo text NOT NULL CHECK (tipo IN ('venta','reembolso','diferencia_tarifa')),
  medio text NOT NULL CHECK (medio IN ('efectivo','yape','tarjeta')),
  monto_centimos integer NOT NULL,               -- positivo: entra a caja; negativo: sale
  compra_id uuid REFERENCES compra(id),
  reembolso_id uuid REFERENCES reembolso(id),
  entrada_id uuid REFERENCES entrada(id),
  creado_en timestamptz NOT NULL
);
CREATE INDEX movimiento_caja_turno_idx ON movimiento_caja (turno_caja_id);

CREATE TABLE solicitud_aprobacion (
  id uuid PRIMARY KEY,
  tipo text NOT NULL CHECK (tipo IN ('cambio_precio','cortesia_masiva')),
  referencia_id uuid NOT NULL,                   -- version_precios.id o cortesia.id
  solicitante_id uuid NOT NULL REFERENCES cuenta(id),
  estado text NOT NULL DEFAULT 'pendiente' CHECK (estado IN ('pendiente','aprobada','rechazada','cancelada')),
  resumen jsonb NOT NULL,                        -- lo que verá el aprobador
  aprobador_id uuid REFERENCES cuenta(id),
  comentario text,
  creado_en timestamptz NOT NULL,
  resuelta_en timestamptz,
  CHECK (aprobador_id IS NULL OR aprobador_id <> solicitante_id),   -- INV-15
  UNIQUE (tipo, referencia_id)
);

CREATE TABLE cortesia (                          -- una operación; puede abarcar varias funciones
  id uuid PRIMARY KEY,
  solicitante_id uuid NOT NULL REFERENCES cuenta(id),
  motivo text NOT NULL CHECK (length(trim(motivo)) >= 10),
  cantidad integer NOT NULL CHECK (cantidad > 0),
  estado text NOT NULL CHECK (estado IN ('pendiente_aprobacion','emitida','rechazada')),
  destinatario_correo citext,                    -- nulo: se entrega impresa
  creado_en timestamptz NOT NULL,
  emitida_en timestamptz
);

CREATE TABLE cortesia_asiento (
  cortesia_id uuid NOT NULL REFERENCES cortesia(id),
  funcion_id uuid NOT NULL REFERENCES funcion(id),
  asiento_id uuid NOT NULL REFERENCES asiento(id),
  entrada_id uuid REFERENCES entrada(id),        -- nulo: aún no emitida
  PRIMARY KEY (cortesia_id, funcion_id, asiento_id)
);
CREATE INDEX cortesia_asiento_funcion_idx ON cortesia_asiento (funcion_id);
```

## 10. Auditoría (`auditoria`)

```sql
CREATE TABLE auditoria (
  seq bigint PRIMARY KEY,                        -- consecutivo sin huecos (se asigna bajo bloqueo)
  ocurrido_en timestamptz NOT NULL,
  actor_id uuid,                                 -- nulo: el sistema
  actor_rol text NOT NULL,                       -- rol o 'sistema'
  sede_id uuid,
  accion text NOT NULL,                          -- 'precio.version_aprobada', 'cortesia.emitida', …
  entidad text NOT NULL,
  entidad_id text NOT NULL,
  datos jsonb NOT NULL,                          -- antes y después; sin datos personales
  hash_anterior bytea NOT NULL,                  -- 32 bytes; ceros en seq = 1
  hash bytea NOT NULL                            -- SHA-256(hash_anterior || forma canónica del registro)
);
CREATE INDEX auditoria_entidad_idx ON auditoria (entidad, entidad_id);
CREATE INDEX auditoria_accion_idx ON auditoria (accion, ocurrido_en);

CREATE TABLE auditoria_ancla (
  fecha date PRIMARY KEY,
  seq_hasta bigint NOT NULL,
  hash bytea NOT NULL,
  publicada_en timestamptz                       -- nulo: aún no enviada por correo a admin_ti
);
```

Además: disparador `auditoria_inmutable` (`BEFORE UPDATE OR DELETE OR TRUNCATE` → error) y privilegios de la regla 6 de §1. Algoritmo en E09 §12.

## 11. Reclamos, notificaciones, antifraude, bandeja de salida

```sql
CREATE TABLE reclamo (
  id uuid PRIMARY KEY,
  numero text NOT NULL UNIQUE,                   -- 'LR-2026-000017'
  codigo_seguimiento_hash bytea NOT NULL,        -- para consultar sin cuenta
  cuenta_id uuid REFERENCES cuenta(id),          -- nulo: reclamo sin cuenta
  sede_id uuid NOT NULL REFERENCES sede(id),
  tipo text NOT NULL CHECK (tipo IN ('reclamo','queja')),
  nombre text NOT NULL,
  doc_tipo text NOT NULL,
  doc_cifrado bytea NOT NULL,
  domicilio_cifrado bytea NOT NULL,
  telefono_cifrado bytea,
  correo citext NOT NULL,
  es_menor boolean NOT NULL DEFAULT false,
  apoderado_nombre text,                         -- obligatorio si es_menor
  bien_tipo text NOT NULL CHECK (bien_tipo IN ('producto','servicio')),
  monto_reclamado_centimos integer,
  descripcion text NOT NULL,
  pedido text NOT NULL,
  compra_id uuid REFERENCES compra(id),
  estado text NOT NULL DEFAULT 'registrado' CHECK (estado IN ('registrado','en_atencion','respondido')),
  respuesta text,
  respondido_por uuid REFERENCES cuenta(id),
  registrado_en timestamptz NOT NULL,
  vence_en timestamptz NOT NULL,                 -- registrado_en + 15 días hábiles (AV-09)
  respondido_en timestamptz,
  CHECK (NOT es_menor OR apoderado_nombre IS NOT NULL),
  CHECK (estado <> 'respondido' OR respuesta IS NOT NULL)
);

CREATE TABLE notificacion (
  id uuid PRIMARY KEY,
  cuenta_id uuid NOT NULL REFERENCES cuenta(id),
  tipo text NOT NULL,                            -- igual al evento que la originó
  titulo text NOT NULL,
  cuerpo text NOT NULL,
  datos jsonb NOT NULL DEFAULT '{}',             -- ids para enlazar (compra_id, funcion_id…)
  clave_idempotencia text NOT NULL UNIQUE,       -- '<evento_id>:<cuenta_id>'
  leida_en timestamptz,
  creado_en timestamptz NOT NULL
);
CREATE INDEX notificacion_cuenta_idx ON notificacion (cuenta_id, creado_en DESC);

CREATE TABLE correo_saliente (
  id uuid PRIMARY KEY,
  cuenta_id uuid REFERENCES cuenta(id),          -- nulo: destinatario sin cuenta (taquilla, reclamo)
  destino_cifrado bytea NOT NULL,
  plantilla text NOT NULL,
  datos jsonb NOT NULL,
  clave_idempotencia text NOT NULL UNIQUE,
  estado text NOT NULL DEFAULT 'pendiente' CHECK (estado IN ('pendiente','enviado','fallido')),
  intentos integer NOT NULL DEFAULT 0,             -- 'fallido' tras 10 intentos
  proximo_intento_en timestamptz NOT NULL,         -- lo usa el trabajo enviar_correos
  creado_en timestamptz NOT NULL,
  enviado_en timestamptz
);
CREATE INDEX correo_pendiente_idx ON correo_saliente (proximo_intento_en) WHERE estado = 'pendiente';

CREATE TABLE bloqueo (
  id uuid PRIMARY KEY,
  tipo text NOT NULL CHECK (tipo IN ('acceso','pago')),
  sujeto text NOT NULL,                          -- cuenta_id, o índice ciego del correo
  motivo text NOT NULL,
  hasta timestamptz NOT NULL,
  creado_en timestamptz NOT NULL
);
CREATE INDEX bloqueo_sujeto_idx ON bloqueo (tipo, sujeto, hasta);

CREATE TABLE alerta_antifraude (
  id uuid PRIMARY KEY,
  regla text NOT NULL,                           -- nombre de la regla de E09 §13
  cuenta_id uuid REFERENCES cuenta(id),
  compra_id uuid REFERENCES compra(id),
  detalle jsonb NOT NULL,
  estado text NOT NULL DEFAULT 'abierta' CHECK (estado IN ('abierta','revisada')),
  creado_en timestamptz NOT NULL
);

CREATE TABLE outbox_evento (
  id uuid PRIMARY KEY,
  tipo text NOT NULL,                            -- nombre de E02 §8
  agregado_id text NOT NULL,
  datos jsonb NOT NULL,
  traza_id text,                                 -- enlaza la traza de la petición con la del worker
  creado_en timestamptz NOT NULL,
  disponible_en timestamptz NOT NULL,
  intentos integer NOT NULL DEFAULT 0,
  ultimo_error text,
  procesado_en timestamptz
);
CREATE INDEX outbox_pendiente_idx ON outbox_evento (disponible_en) WHERE procesado_en IS NULL;

CREATE TABLE ejecucion_trabajo (                 -- última ejecución de los trabajos con hora fija (E02 §9)
  nombre text PRIMARY KEY,                       -- 'conciliacion_diaria', 'ancla_auditoria', …
  ultima_ejecucion_en timestamptz NOT NULL,      -- hora programada que cubrió (no la hora real)
  ultimo_resultado text NOT NULL CHECK (ultimo_resultado IN ('ok','error')),
  actualizado_en timestamptz NOT NULL
);
```

## 12. Pronóstico (`pronostico`)

```sql
CREATE TABLE historial_funcion (                 -- historial sintético: una fila por función pasada
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  fecha date NOT NULL,
  hora_inicio time NOT NULL,
  sede_id uuid NOT NULL REFERENCES sede(id),
  sala_tipo text NOT NULL,
  formato text NOT NULL,
  pelicula_ref text NOT NULL,                    -- identificador sintético de la película
  genero text NOT NULL,
  semanas_desde_estreno integer NOT NULL,
  popularidad numeric(4,2) NOT NULL,             -- 0 a 1
  es_feriado boolean NOT NULL,
  precio_centimos integer NOT NULL,
  capacidad integer NOT NULL,
  entradas_vendidas integer NOT NULL CHECK (entradas_vendidas BETWEEN 0 AND capacidad)
);
CREATE INDEX historial_funcion_idx ON historial_funcion (sede_id, fecha);

CREATE TABLE producto_dulceria (
  id uuid PRIMARY KEY,
  nombre text NOT NULL UNIQUE,                   -- 'Canchita grande', 'Gaseosa mediana', …
  unidad text NOT NULL
);

CREATE TABLE historial_dulceria (
  fecha date NOT NULL,
  sede_id uuid NOT NULL REFERENCES sede(id),
  producto_id uuid NOT NULL REFERENCES producto_dulceria(id),
  unidades integer NOT NULL CHECK (unidades >= 0),
  asistentes integer NOT NULL,
  PRIMARY KEY (fecha, sede_id, producto_id)
);

CREATE TABLE corrida_pronostico (
  id uuid PRIMARY KEY,
  semana_inicio date NOT NULL,                   -- jueves de la semana de cine pronosticada
  ejecutada_en timestamptz NOT NULL,
  estado text NOT NULL CHECK (estado IN ('completada','fallida')),
  modelo text NOT NULL,
  metricas jsonb NOT NULL,                       -- MAPE y WAPE del modelo y de la línea base, por pliegue
  supera_linea_base boolean NOT NULL             -- RNF-DAT-01
);

CREATE TABLE pronostico_funcion (
  corrida_id uuid NOT NULL REFERENCES corrida_pronostico(id),
  funcion_id uuid NOT NULL REFERENCES funcion(id),
  entradas_esperadas numeric(7,1) NOT NULL,
  ocupacion_esperada numeric(4,3) NOT NULL CHECK (ocupacion_esperada BETWEEN 0 AND 1),
  PRIMARY KEY (corrida_id, funcion_id)
);
CREATE INDEX pronostico_funcion_idx ON pronostico_funcion (funcion_id);

CREATE TABLE pronostico_dulceria (
  corrida_id uuid NOT NULL REFERENCES corrida_pronostico(id),
  sede_id uuid NOT NULL REFERENCES sede(id),
  producto_id uuid NOT NULL REFERENCES producto_dulceria(id),
  fecha date NOT NULL,
  unidades_esperadas numeric(8,1) NOT NULL,
  PRIMARY KEY (corrida_id, sede_id, producto_id, fecha)
);
```

## 13. Las consultas críticas y su plan (RNF-REN-05)

Meta: < 50 ms cada una con los datos semilla de carga (V03 §3). La tarea T-053 documenta el `EXPLAIN (ANALYZE, BUFFERS)` real en `docs/evidencias/planes/`.

| # | Consulta | Índice que la sirve | Plan esperado |
|---|---|---|---|
| Q1 | Mapa: `SELECT asiento_id, estado, version FROM asiento_funcion WHERE funcion_id = $1` | Clave primaria `(funcion_id, asiento_id)` | *Index Scan* de ≤ 180 filas contiguas |
| Q2 | Apartar: `SELECT asiento_id FROM asiento_funcion WHERE funcion_id = $1 AND asiento_id = ANY($2) AND estado = 'libre' ORDER BY asiento_id FOR UPDATE SKIP LOCKED` | Clave primaria | *Index Scan* de ≤ 10 filas + *LockRows* |
| Q3 | Cartelera: funciones de una sede y fecha en venta | `funcion_cartelera_idx` (parcial) | *Index Scan* por rango de `inicia_en` |
| Q4 | Apartados vencidos: `SELECT id FROM apartado WHERE estado = 'activo' AND vence_en <= $1 ORDER BY vence_en LIMIT 200 FOR UPDATE SKIP LOCKED` | `apartado_vence_idx` (parcial) | *Index Scan* sobre un índice que solo contiene apartados activos |
| Q5 | Validar: `SELECT … FROM entrada WHERE id = $1 FOR UPDATE` | Clave primaria | *Index Scan* de 1 fila |
| Q6 | Bandeja de salida: `SELECT … FROM outbox_evento WHERE procesado_en IS NULL AND disponible_en <= $1 ORDER BY disponible_en LIMIT 50 FOR UPDATE SKIP LOCKED` | `outbox_pendiente_idx` (parcial) | *Index Scan* |
| Q7 | Búsqueda: `SELECT … FROM pelicula WHERE titulo_busqueda % $1 ORDER BY similarity(titulo_busqueda, $1) DESC LIMIT 10` | `pelicula_titulo_trgm` (GIN) | *Bitmap Index Scan* |

Q1 a Q5 son "las 5 consultas más críticas" de RNF-REN-05; Q6 y Q7 se documentan también.

## 14. Qué datos viven fuera de la base principal

| Dato | Dónde | Por qué | Si se pierde |
|---|---|---|---|
| Cola de la fila, turnos, pases | Redis | Muchas escrituras pequeñas y efímeras; operaciones atómicas con Lua | La fila se reinicia: quienes esperaban piden turno otra vez. No afecta ventas ya hechas |
| Límites de peticiones, cortacircuitos | Redis | Contadores efímeros | Se reinician; los límites se relajan unos segundos |
| Caché de sesión y de lecturas | Redis | Evitar consultas repetidas | Se recalcula desde PostgreSQL |
| Mensajes de eventos en vivo | Redis Pub/Sub | Reparto entre procesos | El cliente se corrige con la siguiente instantánea |
| Datos de tarjeta y de Yape | Pasarela | RNF-SEG-04: nunca tocan el sistema | — |
| Entradas del cliente para uso sin conexión | IndexedDB del navegador | RF-CLI-12 | Se vuelven a descargar al tener red |
| Manifiesto, llaves públicas y validaciones pendientes del lector | IndexedDB del lector | RF-ING-01, 02 | El manifiesto se vuelve a descargar; las validaciones pendientes se pierden (por eso se sincronizan en cuanto hay red y el supervisor ve los pendientes, RF-SUP-02) |
| Pósteres e imágenes | Archivos estáticos de `web` (CDN en la nube) | RNF-OPE-06 | Están en el repositorio |
| Secretos y llaves maestras | Variables de entorno (gestor de secretos del proveedor en la nube) | RNF-SEG-06 | Se regeneran; ver rotación en A07 |
| Trazas, métricas y registros | `observabilidad` | No son datos de negocio | Se pierde historia de diagnóstico |
| Respaldo de la base | Volumen aparte (local) / historial de Neon (nube) | RNF-FIA-04 | — |

## 15. Volumen esperado

| Tabla | Filas | Nota |
|---|---|---|
| `asiento` | 6 300 | Dato del caso |
| `funcion` | ≈ 210 por día (42 salas × 5) | ≈ 1 470 por semana de cine |
| `asiento_funcion` | ≈ 31 500 por día | Es la tabla más grande. En la nube gratuita (1 GB) sembrar solo 2 semanas de cartelera (≈ 440 000 filas, ≈ 60 MB con índices) |
| `historial_funcion` | ≈ 153 000 (104 semanas) | Una fila por función, no por asiento |
| `entrada`, `compra` | Según las pruebas (≈ 19 000 entradas en una prueba de carga) | — |
