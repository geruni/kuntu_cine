# Informe de carga "antes" (T-029)

Prueba 4.1 de V01 (carga sostenida) en la configuración "antes" de V01 §4.7: **una réplica de `api`, sin micro-caché y sin optimizar**. La medición no tenía que aprobar los umbrales; tenía que medir con honestidad. Todas las cifras salen de `2026-11-15-carga-sostenida-antes/` (resumen, datos en bruto, `docker stats`, registros). Lo que no se pudo medir se dice.

## Resultado en una línea

Con una réplica, la API se satura por **CPU** cuando la carga llega a ≈ 250 peticiones/s (minuto 4 de la corrida). Desde ahí el pool de conexiones a la base se agota (`QueuePool limit of size 10 overflow 5`, espera de 30 s) y aparecen `500`. **Ningún umbral de rendimiento se cumple**, pero **la corrección sí: invariantes en cero filas y cuadre de dinero correcto**. No hubo doble venta, ni cobro sin destino, ni cargo duplicado.

## Qué se midió

| Dato | Valor |
|---|---|
| Fecha | 2026-11-15, 03:01:28 a 03:23:37 (hora de Lima). Reloj real (no se movió el reloj de prueba) |
| Código del sistema | `87d4a8e` (`main`, tras fusionar T-028) |
| Generador | `pruebas/carga/generador/` (Python, `aiohttp` + `uvloop`, 4 procesos, una corrutina por usuario; ADR-17) |
| Datos | `POST /api/prueba/reinicio {escenario: "carga"}` (V03 §3.7). Sesiones de `carga00001…carga09250` con `POST /api/prueba/sesiones` |
| Modelo | 500 recorridos/min durante 15 min, 2 min de rampa antes, ráfagas al doble 30 s cada 3 min (5 ráfagas) → **9 250 llegadas** |
| Ventana de régimen | Los 15 min después de la rampa. Las cifras de umbrales y de CPU son de esa ventana |
| PC | 12 núcleos, 11 GB de memoria; el generador corre en la misma PC que el sistema |

### Configuración "antes" y cómo se montó

El compose actual levanta `api-1` y `api-2`, y `docker-compose.carga.yml` llega con T-039. El estudiante eligió esta forma de dejar una réplica sin tocar `servidor/` ni `infra/`:

1. `docker compose stop api-2`.
2. El `proxy` se recreó con una **copia** de `infra/nginx/nginx.conf` cuyo único cambio es quitar `api-2` del `upstream` (`pruebas/carga/antes/nginx.conf`, montada con `pruebas/carga/antes/compose.antes.yml` y `up -d --no-deps proxy`). Así Nginx no sigue probando una réplica apagada, lo que metería picos falsos de latencia.
3. Al terminar se restauró: `docker compose up -d api-2` y `docker compose up -d --no-deps --force-recreate proxy`.

| Parte de la configuración | Estado en esta corrida |
|---|---|
| Réplicas de `api` | **1** (`api-1`, 2 procesos Uvicorn: `--workers 2`). `docker_compose_ps.txt` muestra `api-2` en `Exited` |
| Micro-caché del `proxy` | **No existe** (llega con T-039). Toda petición pública llega a Python |
| Agrupación de eventos | **No se pudo quitar**: no hay parámetro ni opción para eso sin tocar `servidor/`. La medición muestra que el servidor ya agrupa: un cambio llega a los demás en ≈ 500 ms casi constantes (p50 489 ms) y hay mensajes con hasta 9 cambios. "Antes" queda **con** agrupación |
| Límite por origen (`X-KC-Origen-Simulado`) | **No existe** (T-039): el `proxy` no tiene `limit_req`. El generador envía la cabecera igual; hoy se ignora. Por eso no hubo ningún `429` |
| Observabilidad | Apagada (sin perfil `obs`). No hay trazas ni métricas OTLP |
| Fila del ámbito `general` | **No existe** todavía (`POST /filas/general/turnos` → `404`; es T-036, fase 5). Cada usuario pide su pase con `POST /api/prueba/pases`, como las pruebas de aceptación. Esa petición se mide aparte |

## Comparación con los umbrales de V01 §4.1

| Métrica | Umbral | Medido | ¿Cumple? |
|---|---|---|---|
| Compras `completada` | ≥ 99 % de los que llegaron a pagar; ≥ 7 400 en 15 min | **4 925 completadas en el sistema** (88,2 % de 5 585 que pagaron); 3 449 cobros aprobados dentro de los 15 min. El generador solo vio 3 227 (57,8 %): el resto se completó después de que el cliente se rindiera (ver abajo) | No |
| Errores (`5xx`, tiempos agotados, conexiones rechazadas) | < 1 % | **5,87 %** (12 894 de 219 845 peticiones en régimen: 9 627 `5xx` y 3 267 tiempos agotados) | No |
| Cartelera y funciones | p95 < 200 ms, p99 < 500 ms | p50 80 · **p95 771 · p99 19 015 ms** | No |
| Mapa de asientos | p95 < 300 ms, p99 < 800 ms | p50 541 · **p95 23 862 · p99 28 965 ms** | No |
| Apartar | p95 < 300 ms, p99 < 1 s | p50 540 · **p95 23 583 · p99 28 829 ms** | No |
| Confirmar compra (tiempo propio) | p95 < 1 s, p99 < 2 s | **No se pudo medir el tiempo propio**: hay que restar la duración del cargo, que sale de la traza, y no hubo trazas. La duración completa de `POST …/pagos` es una cota superior: p50 20 353 · p95 38 135 · p99 39 978 ms. La tokenización en el simulador tardó p95 7,8 ms; el cargo, por lo visto en la corrida de humo (p50 51 ms para el pago completo), es corto | No (cota superior) |
| Cambio visible en otros clientes | p99 ≤ 2 s | p50 489 ms · p95 4 743 · **p99 16 374 ms** (entre los que lo recibieron). El 87,2 % de los receptores esperados lo recibió en ≤ 2 s; contando los que nunca lo recibieron, el p99 es infinito | No |
| Conexiones SSE simultáneas | ≥ 2 000 sostenidas, sin desconexiones masivas | **Máx 1 675**; mediana en régimen 1 264. 4 205 reconexiones (1 695 por `500` al conectar, 1 538 cortes de la conexión, 832 tiempos agotados, 140 `403`) | No |
| Al terminar: invariantes y cuadre | Sin filas; cuadre correcto | `make invariantes`: todas `ok` (INV-13, 14 y 18 se omiten porque faltan sus tablas). `GET /api/prueba/invariantes` → `{"ok": true}`. `GET /api/prueba/cuadre-dinero` → `ok`, sin cobros sin destino ni duplicados. Outbox: 0 pendientes, 0 con error | **Sí** |

### Por ruta (ventana de régimen)

Latencias en ms sobre las respuestas recibidas (sin contar tiempos agotados ni errores de conexión). "Errores" = `5xx` + tiempos agotados + conexión. El tiempo límite del cliente es 30 s (40 s para el pago).

| Ruta | n | p50 | p95 | p99 | máx | Errores | % | Otras respuestas no `2xx` |
|---|---|---|---|---|---|---|---|---|
| `GET /sedes` | 8 750 | 83 | 312 | 746 | 26 925 | 1 | 0,01 | — |
| `GET /cartelera` | 63 578 | 78 | 241 | 793 | 30 325 | 108 | 0,17 | — |
| `GET /peliculas/{id}` | 27 007 | 78 | 523 | 16 132 | 30 314 | 211 | 0,78 | — |
| `GET /funciones/{id}` | 26 744 | 94 | 16 334 | 26 806 | 30 820 | 1 142 | 4,27 | — |
| `POST /api/prueba/pases` (en lugar del turno) | 6 967 | 82 | 172 | 540 | 29 537 | 9 | 0,13 | — |
| `GET /eventos` (hasta recibir las cabeceras) | 10 517 | 10 116 | 31 723 | 40 644 | 44 977 | 1 897 | 18,04 | 124 `403 PASE_REQUERIDO` |
| `GET /funciones/{id}/mapa` | 45 699 | 541 | 23 862 | 28 965 | 30 777 | 4 863 | 10,64 | 881 `403 PASE_REQUERIDO` |
| `POST /funciones/{id}/sugerencias` | 7 406 | 460 | 23 897 | 29 166 | 30 667 | 876 | 11,83 | — |
| `POST /apartados` | 6 455 | 540 | 23 583 | 28 829 | 30 427 | 641 | 9,93 | 657 `409 ASIENTO_NO_DISPONIBLE`, 3 `422 ASIENTO_AISLADO` |
| `POST /compras` | 5 063 | 659 | 24 422 | 29 091 | 30 864 | 526 | 10,39 | — |
| `POST simulador /pasarela/v1/tokens` | 4 127 | 4 | 8 | 62 | 335 | 0 | 0 | — |
| `POST /compras/{id}/pagos` | 4 127 | 20 353 | 38 135 | 39 978 | 40 894 | 2 278 | 55,20 | — |
| `GET /compras/{id}` | 1 806 | 763 | 23 113 | 28 692 | 30 477 | 176 | 9,75 | — |
| `GET /yo/entradas` | 1 599 | 976 | 24 354 | 28 865 | 30 593 | 166 | 10,38 | — |

- Las lecturas que no tocan la base o la tocan poco (`/sedes`, `/cartelera`) aguantan mejor; las que necesitan una conexión del pool (mapa, apartar, compra, pago, SSE) se van a 23–30 s, el tiempo de espera del pool.
- Los `403 PASE_REQUERIDO` no son errores del sistema. Ocurren cuando el servidor completa la compra mientras el cliente aún espera la respuesta del pago: el pase se consume (S-40) y la siguiente instantánea del mapa o la reconexión del SSE recibe `403`, o el SSE recibe `fin` con `pase_vencido` (406 veces). El cliente no sabía todavía que su compra había terminado.

### CPU por contenedor (`docker stats` cada 5 s, régimen)

100 % = un núcleo.

| Contenedor | CPU media | p95 | máx | Memoria máx |
|---|---|---|---|---|
| `api-1` (2 procesos) | **193 %** | **230 %** | 232 % | 527 MiB |
| `db` | 53 % | 97 % | 133 % | 323 MiB |
| `worker` | 28 % | 92 % | 108 % | 95 MiB |
| `proxy` | 22 % | 29 % | 34 % | 263 MiB |
| `simulador` | 14 % | 33 % | 37 % | 73 MiB |
| `redis` | 9 % | 13 % | 16 % | 17 MiB |
| `correo` | 4 % | 14 % | 36 % | 51 MiB |
| Generador (cada uno de 4 procesos) | p50 12 % · p95 16–17 % · máx 33 % | | | |
| PC entera | p50 40 % · p95 54 % · máx 86 % | | | |

## El primer componente que se satura: CPU de `api`

Línea de tiempo por minuto (completa en `2026-11-15-carga-sostenida-antes/linea-de-tiempo.md`):

| Minuto | Peticiones/s | p95 (todas las rutas) | Errores | CPU `api-1` | CPU `db` |
|---|---|---|---|---|---|
| 2 (fin de la rampa) | 187 | 20 ms | 0 % | 79 % | 15 % |
| 3 | 218 | 38 ms | 0 % | 118 % | 30 % |
| **4** | **281** | **3 413 ms** | 0,2 % | **196 %** | 57 % |
| 5 | 265 | 18 816 ms | 8,9 % | 205 % | 60 % |
| 6 a 17 | 200–282 | 15 853–27 277 ms | 1,6–14,3 % | 204–213 % | 47–71 % |
| 19 (cola) | 56 | 69 ms | 0 % | 81 % | 43 % |

Evidencia, en orden:

1. **CPU de `api-1` en su techo.** Con 2 procesos Uvicorn el máximo útil es ≈ 200 %. Se alcanza en el minuto 4 y ya no baja hasta que cesa la carga. En ese mismo minuto el p95 pasa de 38 ms a 3,4 s, en todas las rutas a la vez. Es el síntoma de la hipótesis principal de A04 §5 ("CPU de `api` ≈ 100 %; p95 crece en todas las rutas a la vez; la base está ociosa").
2. **El rendimiento deja de crecer.** Las peticiones atendidas se quedan en ≈ 250/s, aunque el modelo pedía ≈ 400/s en régimen y ≈ 800/s en las ráfagas. Al estar saturado, cada usuario espera y la carga ofrecida se frena sola (ver limitaciones).
3. **Después, el pool de la base.** Desde el minuto 5 (08:06 UTC) el registro de `api-1` tiene **17 805** `error_inesperado` de tipo `TimeoutError`, todos con el mismo mensaje: `QueuePool limit of size 10 overflow 5 reached, connection timed out, timeout 30.00`. Conteo por minuto en `registro-api-errores.txt`. Con 2 procesos, son 30 conexiones como máximo.
4. **La base no es el límite.** `db` promedió 53 % de CPU (de 1 200 % posibles), PostgreSQL acepta 100 conexiones y al terminar tenía 26. La espera es por conexiones del pool de la API, no por la base.

**Interpretación (hipótesis, no medida):** con el bucle de eventos sin CPU, cada petición tarda más en devolver su conexión al pool, y el pool de 15 por proceso se llena. El pool chico agrava la saturación de CPU; no la causa. Confirmarlo pide trazas (tiempo con la conexión tomada frente al tiempo esperando CPU) o repetir con 2 réplicas, que es la medición "después". No se muestreó `pg_stat_activity` durante la carga, así que no hay evidencia directa sobre esperas por bloqueo. Lo que sí hay: `POST /apartados` tuvo 657 `409` y 3 `422`, todos respuestas inmediatas de `SKIP LOCKED`, sin señales de interbloqueo en los registros.

**Costo por petición (contra la hipótesis de A04 §7):** 1,93 núcleos ÷ 244 peticiones/s ≈ **7,9 ms de CPU por petición**, frente a ≈ 3 ms en la hipótesis. La cifra incluye el reparto de eventos SSE y el trabajo hecho para respuestas que terminaron en `500`, así que es una cota superior.

## Compras, eventos y SSE

**Recorridos (9 250 llegadas):**

| Resultado | Cantidad |
|---|---|
| Recorrido completo con compra `completada` | 2 882 |
| Error al pagar (tiempo agotado a los 40 s o `500`) | 2 354 |
| Error antes de pagar (`500` o tiempo agotado) | 3 601: `GET /funciones/{id}` 1 167, sugerencias 895, apartar 662, crear compra 540, fichas 217, cartelera 108, pases 11, sedes 1 |
| Error después de pagar (`GET /compras/{id}` 182, `GET /yo/entradas` 167) | 349; en 345 la compra ya figuraba `completada` |
| Sin asientos (`SIN_BLOQUE` o 3 veces `409`) | 46 |
| Sin función vendible vista | 18 |
| **Total** | **9 250**. Compras que el cliente vio `completada`: 2 882 + 345 = **3 227** |

**Lo que pasó con los pagos que el cliente dio por fallidos.** El simulador registró **4 925 cargos aprobados**, con 4 925 claves de idempotencia distintas y 0 reembolsos. El cuadre de dinero está `ok`, así que cada uno de esos cargos tiene su intento de pago y su compra `completada` con entradas (V03 §5.2, regla 2). El sistema completó 4 925 compras; el cliente vio 3 227. Los otros 1 698 los terminaron el aviso de la pasarela o la conciliación, mientras el cliente ya se había rendido: es la defensa de E07 §6.3 y E09 §5 funcionando bajo sobrecarga. Los otros 660 recorridos que llegaron a pagar (5 585 − 4 925) no tienen cargo en el simulador: no se les cobró nada. Lo más probable, aunque desde fuera no se puede confirmar, es que su `POST …/pagos` fallara por el pool antes de llamar a la pasarela.

**SSE:** 9 438 conexiones abiertas en total. Máximo simultáneo 1 675; mediana en régimen 1 264, con 1 884 usuarios activos (V01 esperaba ≥ 2 000 conexiones). Abrir el SSE tardó p50 10,1 s, porque al conectar se verifican permisos y pase (E08 §3.4). Cada conexión recibió un `resincronizar` (motivo `conexion`); no hubo ninguno por `mensajes_perdidos`.

**Latencia de eventos:** correlación por `(funcion_id, asiento_id, version)`. El `asiento_id` es la butaca física y se repite en todas las funciones de una sala. Para 15 282 asientos apartados se esperaban 118 516 entregas (usuarios de la misma función con el SSE abierto durante todo el intervalo); se midieron 116 168.

| Desde | p50 | p95 | p99 | máx |
|---|---|---|---|---|
| La respuesta `201` del que aparta | 489 ms | 4 743 ms | 16 374 ms | 29 640 ms |
| El envío del `POST /apartados` (cota superior; incluye la latencia de apartar) | 976 ms | 21 656 ms | 27 943 ms | 29 984 ms |

Recibidos en ≤ 2 s: 87,2 % de los esperados. El p50 de ≈ 500 ms coincide con la ventana de agrupación de E08 §3.2.

## Limitaciones de la medición

1. **Generador en la misma PC.** Comparte CPU y memoria con el sistema. No fue el límite: cada proceso del generador estuvo en p95 16–17 % de un núcleo (máx 33 %), por debajo del 80 % de A04 §3.4. La PC entera llegó a un máximo de 86 % y una p95 de 54 %. No hubo una segunda PC.
2. **Una réplica y sin micro-caché, como pide "antes".** Pero **la agrupación de eventos sigue activa**: no se puede quitar sin tocar `servidor/`. Si la comparación "después" atribuye mejoras a la agrupación, aquí no hay un "sin agrupar" contra el cual comparar.
3. **Sin fila (T-036).** El turno se reemplazó por `POST /api/prueba/pases`. Cuesta parecido (p50 82 ms, en Redis), pero no es la misma ruta. Sin límite por origen (T-039), así que no se midió el efecto de `429`.
4. **Sin trazas ni métricas internas.** No se midió el tiempo propio de confirmar compra (se da la cota superior), ni `kc_vivo_conexiones` (las conexiones SSE se cuentan desde el generador), ni la tasa de aciertos de caché. Además, `log_min_duration_statement` vale `-1` en la base (E11 §2.3 pide 200 ms): no hay registro de consultas lentas.
5. **El modelo de llegadas es abierto, pero cada usuario espera sus respuestas.** Con el sistema saturado, cada recorrido dura más (p50 268 s frente a ≈ 240 s previstos) y hace menos peticiones por segundo (27,2 por recorrido en promedio, frente a 48 en V01; la diferencia viene sobre todo de los recorridos que terminaron en error). Las 244 peticiones/s medidas son lo que el sistema atendió, no lo que se ofreció.
6. **Recorrido de V01 ajustado.** Navegación corta (26 peticiones en ≈ 30 s) y fase de mapa larga (≈ 190 s, instantánea cada 30 s), para reproducir las "≈ 8" consultas del mapa y las ≈ 2 000 conexiones SSE. Todos los asientos se compran como `adulto`, con boleta sin DNI. La tokenización va directa al simulador (`:9000`), como iría a una pasarela externa, y no pasa por el `proxy`.
7. **Ventanas de los umbrales.** Las latencias y los errores son los de la ventana de régimen. "Completadas en los 15 min" se cuenta por la hora del cargo en el simulador (3 449), porque no hay una ruta de caja negra con la hora en que la compra pasó a `completada`.
8. Una sola corrida: no se midió la variación entre corridas.

## Cómo repetir

```bash
# 1. una réplica (y restaurar al terminar)
docker compose stop api-2
docker compose -f docker-compose.yml -f pruebas/carga/antes/compose.antes.yml up -d --no-deps proxy

# 2. datos y carga (≈ 23 min)
K=$(grep ^KC_CLAVE_PRUEBA= .env | cut -d= -f2-)
curl -sk -X POST https://localhost:8443/api/prueba/reinicio -H "X-KC-Clave-Prueba: $K" \
     -H 'Content-Type: application/json' -d '{"escenario":"carga"}'
cd pruebas/carga && uv run python -m generador --salida ../../docs/evidencias/carga/<fecha>-carga-sostenida-antes && cd ../..

# 3. al terminar
make invariantes
curl -sk https://localhost:8443/api/prueba/invariantes   -H "X-KC-Clave-Prueba: $K"
curl -sk https://localhost:8443/api/prueba/cuadre-dinero -H "X-KC-Clave-Prueba: $K"
docker compose up -d api-2 && docker compose up -d --no-deps --force-recreate proxy
```

Los datos en bruto están en `bruto.tar.xz`. Para recalcular el resumen: `tar -xJf bruto.tar.xz` dentro de la carpeta de la corrida y luego `cd pruebas/carga && uv run python -m generador.analisis <carpeta>`.

## Archivos de la corrida (`2026-11-15-carga-sostenida-antes/`)

| Archivo | Contenido |
|---|---|
| `configuracion.json` | Argumentos del generador, commit, PC, "fila general existe: false" |
| `nginx.conf`, `docker_compose_ps.txt` | Configuración del `proxy` usada al empezar (en esta corrida, la copia con solo `api-1`) y estado de los contenedores |
| `reinicio.txt`, `generador.log` | Respuesta del reinicio y salida del generador |
| `resumen.md`, `resumen.json` | Resumen calculado por `generador.analisis` |
| `linea-de-tiempo.md` | Peticiones/s, p95, errores y CPU por minuto |
| `bruto.tar.xz` | CSV por proceso: peticiones, recorridos, apartados, eventos, conexiones SSE, muestras por segundo, CPU del generador y `docker stats` |
| `registro-api-errores.txt` | Conteos del registro de `api-1` (sin datos personales) |
| `invariantes-al-terminar.txt`, `api-invariantes-al-terminar.json`, `cuadre-al-terminar.json`, `outbox-al-terminar.json`, `simulador-al-terminar.txt` | Resultado de invariantes, cuadre, outbox y conteo de cargos del simulador |

Faltan las gráficas de Grafana que pide V01 §12: la observabilidad estaba apagada.
