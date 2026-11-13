# Avance de la IA implementadora

## Tareas terminadas

| Tarea | Fecha | Rama | Resultado |
|---|---|---|---|
| T-001 Repositorio y herramientas | 2026-11-12 | `t-001-repositorio` (fusionada) | `make preparar && make levantar` deja `GET https://localhost:8443/api/v1/salud/vivo` en `200`; `make revisar` pasa |
| T-006 Parámetros y auditoría | 2026-11-12 | `t-006-parametros-auditoria` (fusionada) | Migración `0002` (`parametro` con los 32 valores de E02 §10, `auditoria`, `auditoria_ancla`, disparador `auditoria_inmutable`, privilegios); roles `kuntur_app` y `kuntur_migraciones`; `auditoria.registrar` y `verificar_cadena`; `parametros.valor` (caché 5 s) y `establecer`; trabajo `ancla_auditoria`. 133 unitarias y 51 de integración pasan |
| T-005 Integración continua | 2026-11-12 | `t-005-integracion-continua` (fusionada) | `.github/workflows/ci.yml` con `estatico`, `unitarias` (cobertura ≥ 70 % en `compras`, `pagos`, `inventario`, `precios`), `integracion`, `contrato` y `construir` (paquete inicial ≤ 200 KB). **No se ha ejecutado en GitHub:** las ramas no se han publicado (ver abajo) |
| T-004 Eventos en vivo | 2026-11-12 | `t-004-eventos-en-vivo` (fusionada) | `GET /eventos` (SSE), `vivo.publicar` por Redis Pub/Sub, agrupación de 500 ms, cola de 256 con `resincronizar`, latido, `fin`. Prueba con 2 procesos `api` reales: el mensaje llega en < 1 s |
| T-003 Bandeja de salida, `worker`, puntos de falla, cortacircuitos | 2026-11-12 | `t-003-outbox-worker` (fusionada) | Alembic con la migración `0001`; `outbox`, `fallas`, `cortacircuitos`, `worker`; servicios `migrar` y `worker` en compose. 101 unitarias y 23 de integración pasan; `make revisar` pasa |
| T-002 Plataforma, núcleo | 2026-11-12 | `t-002-plataforma-nucleo` (fusionada) | `config`, `bd`, `redis`, `reloj`, `errores`, `dinero`, `registros`, `telemetria`, `cripto`, `esquemas`, `/salud/listo`. 81 unitarias y 7 de integración pasan; `make revisar` pasa |

## Tarea siguiente

Quedan desbloqueadas **T-004** (eventos en vivo, Opus), **T-005** (integración continua, Sonnet), **T-006** (parámetros y auditoría, Opus) y **T-008** (simulador, Sonnet). Para avanzar hacia las pruebas de fase 0, el orden útil es **T-006 → T-007**: casi todas las pruebas de aceptación dependen de `POST /api/prueba/reinicio` (T-007), y T-007 depende de T-006.

## Estado de las pruebas de `pruebas/` (2026-11-12, tras T-003)

`make probar-aceptacion`: **5 pasan, 13 fallan, 62 con error, 1 omitida** (igual que tras T-002). T-003 no tiene pruebas de caja negra propias: la bandeja de salida se verá desde fuera con `GET /api/prueba/outbox` (T-007).

Pasan (todo lo que toca T-001 y T-002):
- `test_T001_salud_vivo_responde_ok`
- `test_T002_salud_listo_responde_200_con_bd_y_redis`
- `test_E07_1_toda_respuesta_lleva_traza_id`
- `test_E07_2_ruta_inexistente_responde_problem_json_con_codigo`
- `test_T007_sin_clave_de_prueba_no_hay_acceso` (pasa porque `/api/prueba` aún no existe y responde 404; volverá a tener sentido con T-007)

Siguen fallando, todas por rutas que llegan en tareas posteriores (ninguna por T-002):
- `test_fase0_plataforma.py`: 10 pruebas `test_T007_*` → T-007 (API de apoyo a pruebas). La de `demo` se omite sin `KC_URL_DEMO`.
- `test_fase0_parametros.py` (4 con error) → T-006 y T-007: el accesorio llama a `POST /api/prueba/reinicio`.
- `test_fase1_*` (58 con error, 1 falla en cartelera) → T-007 más las tareas de fase 1 (cuentas, catálogo, cartelera, personal).
- `test_fase1_documentos.py` (2 fallan): esperan el informe heurístico de RNF-USA-04, que no es de T-002.

`make invariantes`: las 17 consultas terminan en `ok`; todas se omiten porque aún no existen sus tablas (ninguna mira `outbox_evento` ni `ejecucion_trabajo`).

T-002 y T-003 no tienen criterios CA de V02. Su "hecho cuando" son pruebas de caja blanca, y todas pasan:

| Criterio de G01 | Prueba |
|---|---|
| T-002: unitarias de `dinero`, `cripto` (ida y vuelta; AAD distinto falla) y del filtro de registros | `servidor/pruebas/unitarias/plataforma/test_{dinero,cripto,registros}.py` |
| T-003: un evento se entrega aunque el `worker` muera a mitad (al menos una vez) | `test_outbox.py::test_un_evento_se_entrega_aunque_el_worker_muera_a_mitad` (proceso aparte que muere con `outbox_antes_de_marcar:matar:una_vez` y se vuelve a lanzar) |
| T-003: un suscriptor que falla se reintenta con espera | `test_outbox.py::test_suscriptor_que_falla_se_reintenta_con_espera` y `test_tras_10_intentos_queda_con_error` (esperas 2, 4… 256, 300 s) |
| T-003: 5 000 eventos pendientes se despachan en < 60 s | `test_outbox.py::test_cinco_mil_eventos_en_menos_de_60_s` (≈ 6 s en esta máquina) |
| T-003: un trabajo diario cuya hora pasó con el `worker` detenido corre al arrancar, una sola vez | `test_worker.py::test_trabajo_diario_atrasado_corre_al_arrancar_una_sola_vez` |
| T-003: el cortacircuitos recorre cerrado → abierto → semiabierto → cerrado | `test_cortacircuitos.py::test_recorre_cerrado_abierto_semiabierto_cerrado` (con dos instancias que comparten el estado) |

## Qué dejó T-002 (para quien siga)

- `plataforma.bd.SesionBD`: dependencia que abre **una** transacción por petición y la confirma al volver el manejador, **antes** de la respuesta (`Depends(..., scope="function")`). Una prueba de integración comprueba que un fallo en el `COMMIT` llega como `500` y no como `200`. `bd.al_confirmar(sesion, accion)` ejecuta algo después del `COMMIT` (para `vivo.publicar`, T-004). `BaseDatos.transaccion()` sirve fuera de HTTP (el `worker`).
- `plataforma.reloj.Reloj`: `ahora()` es síncrono; `await sincronizar()` lee `kc:prueba:reloj_desfase_seg`. En la API lo hace un middleware en cada petición (solo `local`/`prueba`). El `worker` (T-003) debe llamar `sincronizar()` al inicio de cada ciclo. Está en `app.state.reloj`.
- `plataforma.errores.ErrorDeNegocio(codigo, detalle, cabeceras=..., **datos)`: rechaza códigos fuera de E02 §11 al construirse. `VALIDACION` trae `datos.errores[{campo, mensaje}]`, sin el valor recibido.
- `plataforma.esquemas.EsquemaEntrada`: base de todo modelo de entrada (`extra="forbid"`, E07 §1).
- `plataforma.telemetria.MiddlewareTraza`: ASGI puro (no rompe SSE). Pone `X-Traza-Id` y `Cache-Control: no-store` si la ruta no fijó otra cosa; convierte cualquier excepción no prevista en `ERROR_INTERNO` con traza. Registra `peticion` con la plantilla de la ruta, nunca la consulta.
- `plataforma.registros`: lista de campos permitidos (comunes + `*_id`/`*_ids` + `permitir(evento, campos)`), campos prohibidos que no se pueden permitir, y red de seguridad que retira correos, 8–16 dígitos y base64 > 40 caracteres, incluidos los textos de excepciones y lo que llega por `logging` estándar.
- `plataforma.cripto`: `Cifrador` (AES-256-GCM, formato de E10 §6, AAD `"<tabla>.<columna>"`), `IndiceCiego`, `Firmador` (HMAC con `KC_CLAVE_SESION`), `iguales`, `token_aleatorio`, `huella`. Argon2id, Ed25519 y TOTP quedan para sus tareas.
- `plataforma.dinero`: `redondear_050`, `redondear_centimo`, `separar_igv`, `a_texto`, `desde_texto`.
- `uvicorn` arranca con `--factory kuntur.principal:crear_app` (ya no hay `app` global: crearla exige la configuración).

## Qué dejó T-006 (para quien siga)

- **Usuarios de base de datos (E06 §1.6):**
  - `api` y `worker` entran como **`kuntur_app`** (`KC_BD_URL`), que no es dueño de nada.
  - Las tablas son de **`kuntur_migraciones`** (sin inicio de sesión).
  - El servicio `migrar` usa el superusuario (`POSTGRES_PASSWORD`) solo para crear o sincronizar esos roles. Después aplica las migraciones con `SET ROLE kuntur_migraciones` ([servidor/migraciones/env.py](servidor/migraciones/env.py)).
  - Toda tabla nueva recibe sola los privilegios de `kuntur_app` (`ALTER DEFAULT PRIVILEGES`).
  - `kuntur_app` tiene `statement_timeout = 5s` (E11 §2.3).
  - En el `.env` local, `KC_BD_URL` pasó a `kuntur_app` con una contraseña nueva; `generar_llaves.sh` ya genera una distinta de la del superusuario.
- **`auditoria.fachada.registrar(sesion, actor, accion, entidad, entidad_id, datos, ahora=...)`:** va dentro de la transacción del cambio. `Actor(id, rol, sede_id)` valida el rol con E02 §5; `SISTEMA` es el actor del sistema. `datos` no admite `float` (el hash se recalcula desde `jsonb`).
- **`auditoria.fachada.verificar_cadena(sesion)`:** devuelve el primer `seq` que no cuadra (registro alterado, hueco o final borrado frente a un ancla) o `None`.
- **`parametros.fachada.valor(sesion, clave)`:** entero, con caché de 5 s por proceso. `establecer(sesion, clave, valor, actor, ahora=...)` valida el rango (`VALIDACION`), audita `parametro.modificado` con antes y después, y vacía la caché del proceso.
- **Pendiente para T-010:** las rutas `GET /admin/parametros` y `PUT /admin/parametros/{clave}` (E07 §13) no están: exigen el permiso `parametro.administrar`, que vive en `cuentas/permisos.py`. La lógica ya está en la fachada; T-010 solo tiene que exponerla. Ver la duda 17 sobre el nivel.
- **Para T-007:** vaciar la base en `POST /reinicio` choca con la auditoría inmutable. Solo un superusuario con `session_replication_role = replica` puede vaciarla, como hacen las pruebas de integración. En `local`/`prueba`, `api` ya recibe `POSTGRES_PASSWORD` por `env_file`.

## Qué dejó T-005 (para quien siga)

- `ci.yml` usa los mismos comandos que el `Makefile` (`make revisar`, `make probar-integracion`, `make openapi`), así que lo que pasa en local pasa en CI.
- `guiones/cobertura_modulos.py`: un módulo sin código todavía no cuenta. En cuanto `precios` (T-016) o `inventario` tengan código, se exige 70 %.
- `guiones/tamano_paquete.py`: suma gzip de lo que carga `web/dist/index.html`. Hoy pesa 95,8 KB de 200.
- **Comprobado en local:** una importación `plataforma → cuentas` hace fallar `make revisar` (código 2), que es lo que corre el trabajo `estatico`.
- **Sin comprobar:** el "hecho cuando" de G01 pide que el flujo corra en una solicitud de integración real. El remoto `origin` (GitHub) sigue en "Primer commit": publicar las ramas es una acción hacia fuera y queda a decisión de la persona responsable. Tampoco hay `gh` ni `act` en esta máquina.
- El trabajo `aceptacion` de E11 §5.1 no está todavía: necesita levantar el entorno `prueba` con semilla y API de apoyo completas (T-007, T-011).

## Qué dejó T-004 (para quien siga)

- `app.state.vivo` (`plataforma.vivo.Vivo`): `await vivo.publicar(canal, tipo, datos)`, siempre **después** del `COMMIT`; lo normal es `bd.al_confirmar(sesion, lambda: vivo.publicar(...))`. Nunca lanza por una falla de Redis.
- **Acceso a `GET /eventos`:** se configura con `vivo.configurar_acceso(identificar, {"funcion": …, "compra": …, "cuenta": …, "aforo": …})`. `identificar(request)` devuelve `IdentidadVivo(sesion_id, datos)` o lanza `NO_AUTENTICADO`. Cada autorizador lanza el código de E08 §3.1 (`PASE_REQUERIDO`, `SIN_PERMISO`, `NO_ENCONTRADO`). **Hoy no hay nada registrado:** la ruta responde `401` hasta que T-010 (sesiones) y las tareas de fila, compras e ingreso registren lo suyo en `principal.py`.
- El reparto y la agrupación ocurren en el proceso que tiene la conexión; cada proceso escucha `kc:vivo:*`.

## Qué dejó T-003 (para quien siga)

- **Migraciones:** `servidor/alembic.ini` y `servidor/migraciones/`, en SQL explícito (`op.execute`), sin `--autogenerate`. La `0001` crea las extensiones de E06 §1, `outbox_evento` y `ejecucion_trabajo`. El servicio `migrar` corre `alembic upgrade head` antes de `api` y `worker`; `make migrar` lo lanza a mano. Las pruebas de integración aplican las migraciones al contenedor, así que también las prueban.
- **`outbox.publicar(sesion, tipo, agregado_id, datos, ahora=reloj.ahora())`:** solo acepta tipos de E02 §8. Los suscriptores se registran con `outbox.suscriptores.suscribir(tipo, fn)`, donde `fn(sesion, evento)` corre en la **misma transacción** que marca el evento. `outbox.resumen(sesion)` devuelve `{pendientes, con_error}` (lo usará `GET /api/prueba/outbox`, T-007).
- **`fallas.PuntosDeFalla`:** `await app.state.fallas.punto("despues_de_cobrar")` en la API y `ctx.fallas` en el `worker`. Lee `KC_FALLAS` y el HASH `kc:prueba:fallas` (campo = punto, valor = `accion[:arg][:una_vez]`); en `demo` no hace nada.
- **`cortacircuitos.Cortacircuitos("pasarela", redis, reloj)`:** `permitir()` lanza `PASARELA_NO_DISPONIBLE` con `Retry-After`. Después, el llamador informa `exito()` o `falla()`; un rechazo de negocio cuenta como éxito (T-021).
- **`kuntur/worker.py`:** `Trabajo(nombre, fn, cada_seg=…)` o `Trabajo(nombre, fn, programacion=Diaria(time(3)))` / `Semanal(0, time(3))`. Cada tarea que implemente un trabajo de E02 §9 lo agrega en `trabajos_del_sistema()`. Si una función devuelve `True`, se repite sin esperar.
- Los roles `kuntur_app` y `kuntur_migraciones` llegaron con T-006.

## Cambios de entorno hechos en T-002

- `KC_OTEL_ENDPOINT` queda vacío en `.env.ejemplo` (y se vació en el `.env` local) hasta que exista `observabilidad` (T-052); con valor, el exportador OTLP intentaría enviar a un servicio que no está.
- `make levantar` construye la imagen una vez (`compose build api-1`) y luego levanta sin `--build`: sin BuildKit, `api-1` y `api-2` construían la misma imagen a la vez y fallaban con `AlreadyExists`.

## Lo que quedó fuera de T-001 a propósito

- `docker-compose.yml` no trae aún `simulador` (T-008) ni `observabilidad` (T-052). `worker` y `migrar` llegaron con T-003.
- `make sembrar`, `make probar-mutacion` y `make carga-*` fallan con un mensaje "Pendiente: T-xxx".
- El `proxy` sirve `web/dist` compilado (`make levantar` ejecuta `pnpm build`). E11 §2.1 dice que en desarrollo `proxy` reenvía `/` a `pnpm dev`; para eso hay que llegar desde el contenedor al Vite del anfitrión, y se deja para T-014 (web base).
- Las cabeceras de seguridad, la microcaché, el límite por origen y la configuración SSE de Nginx son T-039.
- `make probar-integracion` termina en 0 sin pruebas: T-001 no tiene nada que probar contra PostgreSQL o Redis.

## Notas de entorno

- No hay BuildKit (`docker buildx`); el `Dockerfile` evita opciones que lo exigen (`COPY --chmod`). Con `buildx` las construcciones serían más rápidas, pero no es necesario.
- TypeScript quedó fijado en la serie 6 (`^6.0.3`): `typescript-eslint` 8.72 todavía no soporta TS 7.
- `.env` y `infra/nginx/certs/` se generan con `guiones/generar_llaves.sh` y están en `.gitignore`.

## Dudas del diseño

1. **E03 §4 — niveles y dependencias del mismo nivel.** La regla dice que un módulo solo usa fachadas "de un nivel inferior", pero el propio diseño pide dependencias dentro de un mismo nivel:
   - N3: el diagrama de E03 §4 dibuja `precios → pronostico`, y T-049 lo exige (ocupación esperada en las reglas de precio).
   - N1: `parametros.establecer` registra la acción de auditoría `parametro.modificado` (E02 §15), así que `parametros → auditoria`. `cuentas` usa parámetros (`acceso_max_intentos`) y auditoría (`personal.creado`), así que `cuentas → parametros, auditoria`.

   **Decisión conservadora:** el contrato `niveles` de `import-linter` divide esos niveles en subniveles estrictos: `precios` > `pronostico` y `cuentas` > `parametros` > `auditoria`. Solo permite esas direcciones, nunca la inversa. Los demás niveles tienen hermanos independientes. Se pide confirmar o corregir E03 §4.
2. **E03 §5 — "solo `fachada.py`".** `import-linter` no trae ese contrato. Se implementó como contrato propio en `guiones/contrato_fachada.py`, con estas excepciones: `kuntur.plataforma` se importa por submódulos (no tiene fachada) y `kuntur.principal` y `kuntur.worker` pueden importar `router` y `eventos` de cualquier módulo para conectarlos. Que E03 lo confirme.
3. **E07 §1 frente a §15 — ruta de salud.** G01 dice `GET /salud/vivo`. Se interpretó como relativa a la base de E07 §1 (`/api/v1`): la ruta real es `/api/v1/salud/vivo`, y `/salud/vivo` sin prefijo devuelve 404.
4. **E02 §11 — método no permitido.** No hay código para un `405`. Decisión conservadora: se responde `404 NO_ENCONTRADO` (E07 §2 exige un código de la lista cerrada).
5. **E07 §15 — cuerpo de `/salud/listo` con `503`.** E07 no fija el cuerpo. Se responde JSON simple `{"estado": "no_listo", "bd": bool, "redis": bool}` y no `problem+json`: no es un error de negocio y ningún código de E02 §11 lo describe.
6. **E10 §7.3 — "lista de campos permitidos por evento".** El diseño no da la lista. Se permiten los campos que §7.3 nombra, todo `*_id`/`*_ids` y lo que cada módulo registre con `registros.permitir`. Conviene que E10 lo confirme.
7. **E03 §9 frente a §7.2 — conexiones del `worker`.** §9 fija "grupo de 5 conexiones", pero §7.2 pide 10 eventos en paralelo, "cada uno en su propia transacción y conexión". Se dejó `pool_size=5` con `max_overflow=10`, para que los 10 en paralelo sean reales sin quitar conexiones a los otros trabajos. Que E03 lo confirme.
8. **E03 §7.2 — "lee con `FOR UPDATE SKIP LOCKED` en lotes de 100".** Si el lote quedara bloqueado en una transacción, sus eventos no podrían procesarse en otras conexiones. Se lee el lote sin bloquear y cada evento se reclama con `FOR UPDATE SKIP LOCKED` en su propia transacción; dos despachadores a la vez no entregan el mismo evento (hay prueba).
9. **E02 §9 — trabajo de hora fija que falla.** El diseño no dice si se reintenta. Decisión: no se avanza `ultima_ejecucion_en`, se anota `ultimo_resultado = 'error'` (si ya había fila) y se reintenta en la siguiente revisión (cada 30 s). Las horas se interpretan en `America/Lima`.
10. **E09 §5.4 — llamada de prueba del semiabierto que nunca informa.** No está previsto. Su turno vence a los 30 s y otra llamada puede probar. Un éxito que llega con el circuito abierto (una llamada que empezó antes de abrirse) no lo cierra.
11. **V03 §2 / E02 §13 — formato de `kc:prueba:fallas`.** E02 solo dice "HASH". Se usó campo = punto y valor = `accion[:arg][:una_vez]`, la misma sintaxis que `KC_FALLAS`. T-007 debe ajustarlo si V03 §2 dice otra cosa.
12. **Reloj de la bandeja de salida.** `creado_en`, `disponible_en` y la espera exponencial usan el `Reloj` de negocio (son marcas `*_en` guardadas, E03 §7.4), no el reloj real. Mover el reloj en una prueba adelanta los reintentos.
13. **E08 §3.1 — "3 conexiones simultáneas por sesión".** Se cuenta por proceso `api`, no en todo el sistema: E02 §13 no tiene una clave de Redis para eso y no se inventó una. Con 2 réplicas y 2 procesos cada una, una sesión podría abrir hasta 12. Si se quiere un límite global, hace falta una clave nueva en E02 §13.
14. **E08 §3.2 — `resincronizar` por cola llena.** Se envía uno por cada canal de la conexión, porque los mensajes descartados podían ser de cualquiera. Lo mismo si se corta la suscripción a Redis: todas las conexiones del proceso reciben `mensajes_perdidos`.
15. **E08 §3.2 — `fin` al apagar una réplica.** E08 no tiene un motivo para ese caso (§3.4 regla 4). Se cierra la conexión sin `fin` y el cliente reconecta según §3.3.4.
16. **E02 §10 — mínimo y máximo de cada parámetro.** E06 §4 tiene las columnas `minimo` y `maximo`, pero E02 no da los valores; CA-RF-GER-16-2 solo fija que `max_asientos_por_compra: 0` es inválido. Regla usada (tabla en [0002_parametros_auditoria.py](servidor/migraciones/versiones/0002_parametros_auditoria.py)):
    - Mínimo 1 para conteos, plazos y montos máximos.
    - Mínimo 0 para márgenes que pueden no existir: gracia, publicidad, limpieza, ventanas de venta, reembolso e ingreso, y `boleta_monto_dni_centimos`.
    - Porcentajes entre 0 y 100; `aforo_alerta_pct` entre 1 y 100.
    - Sin máximo en lo demás.
    - Pido confirmar o completar E02 §10.
17. **E03 §4 y E10 §3 — rutas de un módulo de nivel bajo con permiso.** `parametros` (N1) no puede importar `cuentas` (que está por encima en los subniveles de la duda 1), pero su ruta exige un permiso de `cuentas`. Propuesta para T-010: los routers reciben la dependencia de permiso por inversión (la registra `principal`), o las rutas `/admin/parametros` se definen en `cuentas`. Que E03 decida.
18. **E06 §1.6 frente a E09 §12 — `auditoria_ancla.publicada_en`.** `kuntur_app` solo tiene `SELECT, INSERT` en `auditoria_ancla`, pero el trabajo `ancla_auditoria` debe marcar `publicada_en` al enviar el correo. Hoy no se envía correo (llega con `notificaciones`) y `publicada_en` queda nulo. Cuando se envíe, hará falta `GRANT UPDATE (publicada_en)` o un cambio en E06.
19. **Superusuario dentro de `api`.** Con `env_file: .env`, `api` y `worker` también reciben `POSTGRES_PASSWORD`. Se deja así en `local`/`prueba` porque T-007 lo necesita para vaciar la auditoría. En `demo` (T-055) no debe llegarles.
20. **`ancla_auditoria` con cadena vacía.** Se ancla con `seq_hasta = 0` y el hash inicial (ceros), para que el día quede registrado.
