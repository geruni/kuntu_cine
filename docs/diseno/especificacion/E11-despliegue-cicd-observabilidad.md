# E11 · Despliegue, integración continua y observabilidad

> **Tipo:** especificación normativa · **Lectores:** IA implementadora, IA verificadora
> Cumple el punto 8 de la sección 14.2 de los requerimientos (arquitectura física en la PC y en el plan gratuito) y los RNF de operación. El cálculo de capacidad está en [A04](../aprendizaje/A04-capacidad-y-costos.md).

## 1. Entornos

| Entorno (`KC_ENTORNO`) | Dónde | Para qué | `soporte_pruebas` y puntos de falla |
|---|---|---|---|
| `local` | PC, `docker compose` | Desarrollo | Activos |
| `prueba` | PC o GitHub Actions, `docker compose` (+ `docker-compose.carga.yml`) | Pruebas de aceptación, de carga y de caos. **Aquí se validan todos los RNF de rendimiento y fiabilidad** | Activos |
| `demo` | Nube, planes gratuitos | Demostrar el despliegue continuo, HTTPS real, CDN y PWA instalable | **No existen** |

## 2. Despliegue en la PC (nivel de laboratorio)

```plantuml
@startuml despliegue_pc
node "PC del equipo (12 hilos, 12 GB) — Docker Compose" {
  node "proxy (Nginx)" as proxy {
    artifact "web (archivos estáticos)"
  }
  node "api-1 (Uvicorn × 2)" as api1
  node "api-2 (Uvicorn × 2)" as api2
  node "worker" as worker
  database "db (PostgreSQL 17)" as db
  database "redis (Redis 7)" as redis
  node "simulador" as sim
  node "correo (Mailpit)" as correo
  node "observabilidad (otel-lgtm)" as obs
  folder "volumen respaldos" as resp
}
actor "Navegador / generador de carga" as cli
cli --> proxy : HTTPS 8443
proxy --> api1 : HTTP 8000
proxy --> api2 : HTTP 8000
proxy --> sim : /simulador/
api1 --> db
api2 --> db
worker --> db
api1 --> redis
api2 --> redis
worker --> redis
api1 --> sim : cobros
sim --> proxy : avisos (webhooks)
worker --> sim : conciliación, reembolsos, comprobantes
worker --> correo : SMTP
api1 ..> obs : OTLP
api2 ..> obs : OTLP
worker ..> obs : OTLP
db --> resp : WAL + respaldo base
@enduml
```

### 2.1 Servicios de `docker-compose.yml`

| Servicio | Imagen | Puerto en la PC | Notas |
|---|---|---|---|
| `proxy` | `nginx` estable + `web/dist` | 8443 (HTTPS), 8080 (redirige) | Certificado local con `mkcert` |
| `api-1`, `api-2` | `servidor/Dockerfile`, `KC_PROCESO=api` | — | 2 procesos Uvicorn cada uno; `ulimit nofile 65536` |
| `worker` | La misma imagen (con el extra `pronostico`), `KC_PROCESO=worker` | — | **Una** instancia; `restart: unless-stopped` |
| `migrar` | La misma imagen, `alembic upgrade head` y siembra | — | Corre una vez antes que `api` y `worker` |
| `db` | `postgres:17` | 5432 | Configuración de §2.3; volúmenes `datos` y `respaldos` |
| `redis` | `redis:7` | 6379 | `maxmemory 256mb`, `maxmemory-policy noeviction`, sin persistencia |
| `simulador` | `simulador/Dockerfile` | 9000 | Estado en Redis (base 1) |
| `correo` | `axllent/mailpit` | 8025 (interfaz) | Captura todo el correo; tiene API para leerlo |
| `observabilidad` | `grafana/otel-lgtm` | 3000 (Grafana) | Opcional durante pruebas de carga (consume memoria): perfil `obs` |

En desarrollo, `web` corre con `pnpm dev` (Vite) y `proxy` le reenvía `/`. En `prueba`, `proxy` sirve la aplicación compilada.

### 2.2 Configuración esencial de `proxy` (`infra/nginx/nginx.conf`)

| Tema | Configuración |
|---|---|
| Conexiones | `worker_processes auto`; `worker_rlimit_nofile 65536`; `worker_connections 16384` |
| Reparto | `upstream api { least_conn; server api-1:8000 max_fails=2 fail_timeout=5s; server api-2:8000 max_fails=2 fail_timeout=5s; keepalive 64; }`. `proxy_next_upstream error timeout` (no reintenta `POST`) |
| Eventos en vivo | `location = /api/v1/eventos`: `proxy_buffering off`; `proxy_read_timeout 1300s`; HTTP/1.1 hacia el servidor |
| Micro-caché | `proxy_cache_path … keys_zone=micro:20m`. En `/api/`: `proxy_cache micro`, respeta el `Cache-Control` del servidor, `proxy_cache_lock on`, `proxy_cache_use_stale updating error timeout`. Solo se cachea lo que el servidor marca `public` (E07): cartelera, fichas, sedes, documentos legales, llaves públicas y `GET /filas/*/estado` (1 s) |
| Límite por origen | `limit_req_zone $origen zone=por_origen:20m rate=10r/s`; en `/api/`: `limit_req zone=por_origen burst=20 nodelay; limit_req_status 429`. Excluidos: archivos estáticos y `GET /filas/*/estado` |
| Origen | `$origen` = dirección IP del cliente. Solo con `docker-compose.carga.yml`: si llega la cabecera `X-KC-Origen-Simulado`, se usa su valor (permite que cada usuario simulado por el generador de carga sea un origen distinto y el límite siga activo) |
| Estáticos | `/assets/*` (nombres con hash): `Cache-Control: public, max-age=31536000, immutable`. `index.html`, `sw.js` y `manifest.webmanifest`: `no-cache` |
| Compresión | `gzip` y `brotli` para texto |
| Seguridad | TLS 1.2 y 1.3; cabeceras de E10 §8; cuerpo máximo 1 MB |
| `/simulador/` | Reenvía a `simulador:9000` (solo `local` y `prueba`) |

### 2.3 PostgreSQL (`infra/postgres/postgresql.conf`)

| Parámetro | Valor | Motivo |
|---|---|---|
| `max_connections` | 100 | 4 procesos `api` × 15 + `worker` 5 + margen |
| `shared_buffers` / `effective_cache_size` | 1 GB / 3 GB | PC de 12 GB compartida |
| `synchronous_commit` | `on` | Una venta confirmada no se pierde si cae el servidor (RNF-FIA-07) |
| `wal_level`, `archive_mode`, `archive_timeout` | `replica`, `on`, `300` | Respaldo continuo: pérdida máxima 5 min (§7) |
| `statement_timeout` (rol `kuntur_app`) | 5 s | Ninguna consulta bloquea indefinidamente |
| `idle_in_transaction_session_timeout` | 15 s | Evita transacciones abiertas olvidadas |
| `log_min_duration_statement` | 200 ms | Detectar consultas lentas |
| `autovacuum_vacuum_scale_factor` en `asiento_funcion` | 0,05 | Tabla con muchas actualizaciones |

## 3. Despliegue en la nube con planes gratuitos (`demo`)

Los límites citados son **[A VERIFICAR]** (AV-14 a AV-18) y cambian con frecuencia.

```plantuml
@startuml despliegue_nube
actor Usuario
cloud "Cloudflare Pages (gratuito)" as cf {
  artifact "web (PWA estática, CDN)"
  node "Pages Function\n/api/* → Render" as fn
}
cloud "Render (gratuito)" as render {
  node "kuntur-api\n(KC_PROCESO=todo: api + worker)" as api
  node "kuntur-simulador" as sim
  database "Key Value 25 MB\n(compatible con Redis)" as kv
}
cloud "Neon (gratuito)" as neon {
  database "PostgreSQL" as pg
}
cloud "Proveedor de correo\n(API HTTP)" as mail
cloud "Grafana Cloud (gratuito)" as graf
cloud "GitHub Actions" as gha

Usuario --> cf : HTTPS
fn --> api : HTTPS
Usuario ..> sim : tokenización
api --> pg
api --> kv
api --> sim
sim --> api : avisos
api --> mail
api ..> graf : OTLP
gha --> cf : despliega web
gha --> render : despliega api y simulador
@enduml
```

| Pieza | Servicio | Límite relevante | Consecuencia y adaptación |
|---|---|---|---|
| Aplicación web | Cloudflare Pages | Ancho de banda generoso; dominio `*.pages.dev` | CDN real para estáticos (RNF-OPE-06) |
| Mismo origen para la API | Pages Function `web/functions/api/[[ruta]].ts` que reenvía `/api/*` a Render (incluido el flujo SSE) | 100 000 invocaciones/día | La cookie de sesión es de primera parte (evita el bloqueo de cookies de terceros). No hace falta comprar un dominio. **Presupuesto:** cada petición a `/api/*` es una invocación; una demo con 10 personas durante 1 h usa ≈ 10 000. **Si la función corta el flujo SSE** [AV-16], la web ya se corrige sola: reconecta y pide la instantánea del mapa cada 30 s (E08 §3.3, regla 5); no hace falta otro cambio |
| Servidor | Render, servicio web gratuito | 512 MB, 0,1 CPU, se duerme a los 15 min sin tráfico, 750 h/mes, **sin** procesos de fondo gratuitos | Un solo contenedor con `KC_PROCESO=todo` (el `worker` corre como tareas dentro del proceso `api`). Primer acceso tras dormir: ≈ 1 min. **Mientras duerme no corre ningún trabajo:** los de hora fija (`conciliacion_diaria`, `ancla_auditoria`, `vigilar_reclamos`, `pronostico_semanal`) se ponen al día al despertar gracias a `ejecucion_trabajo` (E02 §9). Para caber en 512 MB, con `KC_ENTORNO=demo` el pronóstico entrena con las últimas 26 semanas del historial y 100 iteraciones; la semilla de la nube siembra solo esas 26 semanas |
| Redis | Render Key Value gratuito | 25 MB, sin persistencia | Suficiente para la demo (la fila de 20 000 solo se prueba en la PC) |
| Base de datos | Neon | 1 GB, 100 horas-CU/mes, se suspende a los 5 min, restauración de 6 h | Sembrar solo 2 semanas de cartelera (E06 §15). La conexión usa el punto de acceso con agrupador de Neon (PgBouncer en modo transacción): con `asyncpg` hay que desactivar la caché de sentencias preparadas (`statement_cache_size=0` en `asyncpg` y `prepared_statement_cache_size=0` en SQLAlchemy) [A VERIFICAR AV-15]. Las migraciones de Alembic usan el punto de acceso **directo**, sin agrupador. Los bloqueos consultivos de E09 §12 son de transacción (`pg_advisory_xact_lock`) y funcionan con el agrupador |
| Pasarela | Segundo servicio web de Render con el `simulador` | Mismo plan | Comparte las 750 h/mes; ambos duermen |
| Correo | Proveedor con API HTTP (adaptador `CorreoHttp`) | Envíos diarios limitados | Solo correos transaccionales de la demo |
| Observabilidad | Grafana Cloud por OTLP | Cuotas de series, registros y trazas | Muestreo de trazas al 10 % |
| Flujo de integración | GitHub Actions | Gratuito en repositorios públicos | — |

`infra/render.yaml` describe los dos servicios de Render y el almacén clave-valor (infraestructura declarada; la versión completa con OpenTofu es alcance D).

**Qué demuestra la nube y qué no:** demuestra despliegue automático, TLS real, CDN, PWA instalable en un celular y el flujo completo de compra con el simulador. **No** sirve para medir rendimiento ni disponibilidad: 0,1 CPU y servicios que se duermen no representan el diseño. Los RNF-REN y RNF-FIA se prueban en `prueba` (PC).

## 4. Configuración

- Toda la configuración entra por variables `KC_*` (E02 §12), leídas y validadas una vez en `plataforma/config.py` (Pydantic Settings). Una variable faltante o inválida impide arrancar.
- Los parámetros de negocio **no** son configuración de despliegue: viven en la tabla `parametro` (RF-GER-16).
- La misma imagen de contenedor se usa en los tres entornos; solo cambian las variables (entorno reproducible, RNF-OPE-02).

## 5. Integración y despliegue continuos (RNF-OPE-02, RNF-SEG-07)

Estrategia de ramas: **desarrollo sobre la rama principal** con ramas cortas (una por tarea de G01) y solicitud de integración. `main` está protegida: exige el flujo `ci` en verde.

### 5.1 `ci.yml` (en cada solicitud de integración y en cada cambio a `main`)

| Trabajo | Contenido | Falla si |
|---|---|---|
| `estatico` | `ruff check`, `ruff format --check`, `mypy`, `import-linter`; ESLint, `tsc --noEmit` | Hay un error, o un módulo viola los niveles de E03 §4 |
| `unitarias` | `pytest servidor/pruebas/unitarias` con cobertura; `vitest` | Cobertura < 70 % en `compras`, `pagos`, `inventario` o `precios` (RNF-MAN-01) |
| `integracion` | `pytest servidor/pruebas/integracion` con PostgreSQL y Redis reales (testcontainers) | Alguna prueba falla |
| `contrato` | Regenera `openapi.json` y lo compara con el versionado | Difieren |
| `construir` | Construye las imágenes y la aplicación web | No construye, o el paquete inicial del área `cliente` supera 200 KB comprimido |
| `aceptacion` | Levanta `docker compose` en `prueba`; ejecuta `pruebas/aceptacion`, `pruebas/e2e` y `make invariantes`. En las solicitudes de integración, `e2e` corre **solo en Chromium**; en cada cambio a `main` y una vez por semana, en Chromium, Firefox y WebKit (RNF-COM-01). Así el flujo cabe en el cupo de minutos si el repositorio es privado (AV-19) | Alguna prueba falla o algún invariante devuelve filas |

### 5.2 `seguridad.yml` (en cada cambio a `main` y una vez por semana)

| Trabajo | Herramienta | Tipo |
|---|---|---|
| `secretos` | `gitleaks` (historial completo) | Secretos (RNF-SEG-06) |
| `sast` | `semgrep` (reglas de Python, TypeScript y OWASP) y `bandit` | SAST |
| `sca` | `pip-audit`, `pnpm audit`; Dependabot activo | SCA |
| `imagenes` | `trivy image` sobre las imágenes construidas | Vulnerabilidades del sistema base |
| `dast` | OWASP ZAP (*baseline*) contra el entorno levantado en el propio flujo | DAST |
| `mutacion` (semanal) | `mutmut` sobre `precios/dominio.py` | RNF-MAN-03 |

Falla con hallazgos de severidad alta o crítica. Los informes se guardan como artefactos y se copian a `docs/evidencias/seguridad/`.

### 5.3 `despliegue.yml` (en cada cambio a `main`, después de `ci` en verde)

1. Publica las imágenes (`servidor`, `simulador`) en el registro de contenedores de GitHub.
2. Dispara el despliegue en Render. El contenedor aplica `alembic upgrade head` al arrancar (migraciones siempre compatibles hacia atrás: primero se añade, después se quita).
3. Compila `web` y la publica en Cloudflare Pages.
4. **Prueba de humo** contra `demo`: `GET /salud/listo`, carga de la cartelera y una compra completa con el simulador (Playwright). Si falla, el flujo queda en rojo y se revierte al despliegue anterior desde el panel de Render.

Las pruebas de carga y de caos **no** corren en el flujo: se ejecutan a mano en la PC (`make carga-*`) y su informe se versiona en `docs/evidencias/carga/`.

## 6. Observabilidad (RNF-OPE-01, RNF-OPE-03)

### 6.1 Tres señales, enlazadas por `traza_id`

| Señal | Cómo | Cobertura |
|---|---|---|
| Trazas | OpenTelemetry: instrumentación automática de FastAPI, SQLAlchemy, Redis y `httpx`, más tramos manuales `compra.pagar`, `compra.emitir`, `pasarela.crear_cargo`, `fila.tick`, `outbox.despachar` | **100 % de las compras**: toda petición a `/compras*`, `/apartados*` y `/webhooks/*` se muestrea siempre; el resto, al 10 %. El `traza_id` viaja en `outbox_evento` para unir la petición con el trabajo del `worker` |
| Métricas | OpenTelemetry (tabla 6.2), exportadas por OTLP cada 10 s | Todos los procesos |
| Registros | `structlog` en JSON a la salida estándar, con `traza_id`, sin datos personales (E10 §7.3) | Todos los procesos |

### 6.2 Métricas

| Métrica | Tipo | Etiquetas |
|---|---|---|
| `kc_http_peticiones_total` | contador | `ruta`, `metodo`, `estado` |
| `kc_http_duracion_seg` | histograma | `ruta`, `metodo` |
| `kc_apartar_total` | contador | `resultado` (`ok`, `no_disponible`, `aislado`, …) |
| `kc_apartados_activos` | medidor | — |
| `kc_compras_total` | contador | `estado`, `canal`, `origen` |
| `kc_compra_duracion_seg` | histograma | `tramo` (`pagar`, `emitir`) |
| `kc_pagos_total` | contador | `resultado`, `medio`, `resuelto_por` |
| `kc_pasarela_duracion_seg` | histograma | `operacion` |
| `kc_cortacircuitos_estado` | medidor (0 cerrado, 1 semiabierto, 2 abierto) | `nombre` |
| `kc_reembolsos_total` | contador | `estado`, `motivo` |
| `kc_conciliacion_diferencias_total` | contador | `tipo` |
| `kc_compras_atascadas` | medidor | `estado` (`iniciada`, `cobrada`, `reembolsando` con más de 5 min) |
| `kc_fila_en_espera`, `kc_fila_activos` | medidor | `ambito` |
| `kc_fila_admitidos_total` | contador | `ambito` |
| `kc_vivo_conexiones` | medidor | `proceso` |
| `kc_vivo_mensajes_total`, `kc_vivo_resincronizaciones_total` | contador | `tipo` |
| `kc_outbox_pendientes`, `kc_outbox_retraso_seg` | medidor | — |
| `kc_validaciones_total` | contador | `modo`, `resultado`, `conflicto` |
| `kc_validacion_duracion_seg` | histograma | — |
| `kc_avisos_firma_invalida_total`, `kc_bloqueos_total`, `kc_accesos_denegados_total` | contador | `tipo` |
| `kc_bd_conexiones_en_uso` | medidor | `proceso` |
| `kc_trabajo_duracion_seg`, `kc_trabajo_errores_total` | histograma, contador | `trabajo` |

Las etiquetas nunca llevan identificadores de usuario ni de entidad (cardinalidad acotada).

### 6.3 Tableros (`infra/observabilidad/`)

1. **Compra:** embudo apartado → compra → pago → entrada; latencias p95 y p99 por ruta frente a las metas de RNF-REN-02; errores.
2. **Preventa:** en espera, activos, admitidos por minuto frente al ritmo configurado, conexiones en vivo.
3. **Salud:** conexiones a la base, retraso de la bandeja de salida, duración de los trabajos, estado del cortacircuitos, compras atascadas.
4. **Ingreso:** validaciones por resultado, latencia, conflictos, lectores sin sincronizar.
5. **SLO:** cumplimiento y presupuesto de errores consumido.

### 6.4 Objetivos de nivel de servicio y presupuesto de errores (RNF-OPE-03)

| SLO | Indicador | Objetivo | Presupuesto de errores |
|---|---|---|---|
| SLO-1 Compra correcta | Proporción de `POST /compras/{id}/pagos` que **no** responden `5xx` (un rechazo de la pasarela o un `503` del cortacircuitos con mensaje claro no cuentan como error del sistema; un `500` sí) | 99,5 % en 30 días | 0,5 % de los intentos |
| SLO-2 Compra rápida | Proporción de confirmaciones con duración propia (sin la pasarela) < 1 s | 95 % | 5 % |
| SLO-3 Validación | Proporción de validaciones en línea con respuesta ≤ 1 s y sin `5xx` | 99,9 % en 30 días | 0,1 % |
| SLO-4 Ventana de preventa | Proporción de peticiones sin `5xx` desde 15 min antes hasta 60 min después de abrir una preventa | 99,9 % (RNF-FIA-03) | 0,1 % |

Política del presupuesto: si un SLO consume más del 50 % de su presupuesto en una semana, la siguiente tarea de G01 que se toma es de fiabilidad. En laboratorio, el periodo de medición es la duración de cada prueba (S-39).

### 6.5 Alertas

| Alerta | Condición | Destino |
|---|---|---|
| `ErroresAltos` (RNF-OPE-01) | Peticiones `5xx` > 2 % durante 5 min | Correo a `admin_ti` (contacto de Grafana) |
| `QuemaRapidaSLO1` | Tasa de error de SLO-1 > 14,4 × el presupuesto en 1 h y en 5 min | Ídem |
| `ComprasAtascadas` | `kc_compras_atascadas > 0` durante 5 min | Ídem (posible violación de RNF-FIA-06) |
| `OutboxRetrasado` | `kc_outbox_retraso_seg > 60` durante 2 min | Ídem |
| `PasarelaAbierta` | Cortacircuitos abierto más de 2 min | Ídem |
| `FirmasInvalidas` | Más de 5 avisos con firma inválida en 5 min | Ídem (posible ataque) |
| `WorkerDetenido` | Sin muestras de `kc_trabajo_duracion_seg{trabajo="despachar_outbox"}` en 1 min | Ídem |

## 7. Respaldo y recuperación (RNF-FIA-04)

Meta: pérdida máxima de datos 15 min; recuperación en menos de 1 h; probado al menos una vez.

| Entorno | Mecanismo | Pérdida máxima |
|---|---|---|
| PC | Archivado continuo del WAL (`archive_timeout = 300 s`) al volumen `respaldos` + respaldo base diario con `pg_basebackup` (`infra/postgres/respaldar.sh`) | 5 min |
| Nube | Restauración a un instante de Neon (últimas 6 h) + `pg_dump` semanal como artefacto del flujo | Instantánea: segundos; con el volcado: 7 días (aceptable para una demo sin datos reales) |

Simulacro obligatorio (tarea T-056, evidencia en `docs/evidencias/respaldo/`):

1. Con el sistema bajo carga ligera, anotar la hora `t` y el número de compras `completada`.
2. Destruir el volumen de datos de `db`.
3. Ejecutar `infra/postgres/restaurar.sh --hasta "<t>"` (restaura el respaldo base y reproduce el WAL hasta `t`).
4. Verificar: el sistema arranca; las compras `completada` hasta `t − 5 min` existen; `make invariantes` pasa.
5. Registrar el tiempo total (meta: < 60 min).

Redis no se respalda: todo su contenido se puede reconstruir o perder (E06 §14).

## 8. Caché y CDN (RNF-OPE-06)

| Recurso | `Cache-Control` | Dónde se cachea |
|---|---|---|
| `/assets/*` (JS, CSS, imágenes con hash en el nombre) | `public, max-age=31536000, immutable` | Navegador, CDN, `proxy` |
| Pósteres (`/posters/*.webp`, tamaños 320 y 640 px) | `public, max-age=604800` | Navegador, CDN |
| `index.html`, `sw.js`, `manifest.webmanifest` | `no-cache` | Se revalida siempre |
| `GET /cartelera`, `/peliculas*`, `/funciones` (lista) | `public, max-age=30` | `proxy` (micro-caché) y navegador |
| `GET /funciones/{id}` | `public, max-age=10` | Ídem |
| `GET /sedes`, `/documentos-legales/*`, `/entradas/llaves-publicas` | `public, max-age=300` | Ídem |
| `GET /filas/{ambito}/estado` | `public, max-age=1` | `proxy` (absorbe el sondeo de 20 000 personas) |
| Todo lo demás | `no-store` | Nunca |

Regla: una respuesta marcada `public` **no puede depender de la sesión**. En la nube, la Pages Function aplica la misma micro-caché con la API de caché de Cloudflare. Si esa API no funciona en `*.pages.dev` [AV-16], la función reenvía sin caché: la demo no mide rendimiento y la micro-caché ya se prueba en la PC.

## 9. Qué hacer ante cada alerta (guía mínima)

| Alerta | Primer paso |
|---|---|
| `ErroresAltos` | Tablero "Compra": ¿qué ruta falla? Seguir una traza con error. Si es la pasarela, revisar el cortacircuitos |
| `ComprasAtascadas` | ¿El `worker` está vivo? Revisar `kc_trabajo_errores_total{trabajo="conciliar_pagos"}`. Ejecutar `make invariantes` |
| `OutboxRetrasado` | Revisar `ultimo_error` en `outbox_evento`; un suscriptor está fallando |
| `PasarelaAbierta` | Confirmar el estado del proveedor; los clientes ven un mensaje claro y conservan su apartado |
| `FirmasInvalidas` | Revisar el origen en los registros de `proxy`; rotar `KC_PASARELA_SECRETO_WEBHOOK` si hay sospecha de filtración |
| `WorkerDetenido` | Reiniciar el contenedor; todos los trabajos son idempotentes y retoman |
