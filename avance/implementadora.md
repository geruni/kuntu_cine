# Avance de la IA implementadora

## Tareas terminadas

| Tarea | Fecha | Rama | Resultado |
|---|---|---|---|
| T-001 Repositorio y herramientas | 2026-11-12 | `t-001-repositorio` (fusionada) | `make preparar && make levantar` deja `GET https://localhost:8443/api/v1/salud/vivo` en `200`; `make revisar` pasa |
| T-002 Plataforma, núcleo | 2026-11-12 | `t-002-plataforma-nucleo` (fusionada) | `config`, `bd`, `redis`, `reloj`, `errores`, `dinero`, `registros`, `telemetria`, `cripto`, `esquemas`, `/salud/listo`. 81 unitarias y 7 de integración pasan; `make revisar` pasa |

## Tarea siguiente

**T-003 — Plataforma: bandeja de salida, `worker`, puntos de falla, cortacircuitos.** Lee: E03 §7.2, §7.8, §9; E02 §9; E06 §11; E09 §5.4, §5.6. Modelo según G01: **Opus**. (T-004, T-005 y T-008 también quedan desbloqueadas.)

## Estado de las pruebas de `pruebas/` (2026-11-12, tras T-002)

`make probar-aceptacion`: **5 pasan, 13 fallan, 62 con error, 1 omitida.**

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

`make invariantes`: las 17 consultas terminan en `ok`; todas se omiten porque aún no existen sus tablas.

T-002 no tiene criterios CA de V02: su "hecho cuando" son las unitarias de `dinero`, `cripto` y del filtro de registros, que pasan (`servidor/pruebas/unitarias/plataforma/`).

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

## Cambios de entorno hechos en T-002

- `KC_OTEL_ENDPOINT` queda vacío en `.env.ejemplo` (y se vació en el `.env` local) hasta que exista `observabilidad` (T-052); con valor, el exportador OTLP intentaría enviar a un servicio que no está.
- `make levantar` construye la imagen una vez (`compose build api-1`) y luego levanta sin `--build`: sin BuildKit, `api-1` y `api-2` construían la misma imagen a la vez y fallaban con `AlreadyExists`.
- Alembic sigue sin configurar: T-003 trae la primera tabla (`outbox_evento`) y es mejor configurarlo con ella.

## Lo que quedó fuera de T-001 a propósito

- `docker-compose.yml` trae solo `db`, `redis`, `correo`, `api-1`, `api-2` y `proxy`. Los demás servicios se suman en sus tareas: `simulador` en T-008, `worker` en T-003, `migrar` cuando exista la primera migración y `observabilidad` en T-052.
- Alembic (`alembic.ini`, `migraciones/env.py`) no está configurado: depende de `config` y `bd` (T-002). `make migrar`, `make sembrar`, `make probar-mutacion` y `make carga-*` fallan con un mensaje "Pendiente: T-xxx".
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
