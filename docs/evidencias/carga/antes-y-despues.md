# Informe "antes y después" (V01 §4.7)

T-053 (sesiones A a C, 2026-12-02 y 03). Compara la 4.1 "antes" (T-029) con la 4.1 "después" en la
configuración final de la rama `t-053-rendimiento`, con `obs` apagado y encendido. La corrida
inválida de la sesión B (`2026-12-03-carga-sostenida-despues-0-invalida-origen/`, duda 398) se
deja como incidencia; este informe se apoya en `…-despues-1` y `…-despues-2-obs`.

**En corto:** "después" es mucho mejor que "antes" (caudal +45 %, errores 5,87 % → 0,24 %, p95
de apartar 23,6 s → 4,8 s, compras completadas 58 % → 94 %), pero **la 4.1 sigue sin cumplir**
las latencias de REN-02, el 99 % de compras de REN-01 ni las 2 000 conexiones SSE de REN-07. La
causa medida es la CPU de `api`: las dos réplicas (2 procesos cada una) están a p95 ≈ 207 % sobre
un techo de 200 %, con ≈ 20 ms de CPU por petición que llega a la API. La máquina ya está a p50
83,5 % y p95 92,2 % (la PC entera, según el generador), así que la regla de no pasar del 80 % no deja
sumar procesos (experimento abajo).

## Las dos configuraciones

| | Antes (T-029, 2026-11-15, `87d4a8e`) | Después (T-053, `5ef6c48`) |
|---|---|---|
| Réplicas de `api` | 1 (2 procesos uvicorn) | 2 × 2 procesos (`docker-compose.carga.yml`) |
| Micro-caché del `proxy` | No existía | Sí (E11 §2.2), solo rutas `public` (`97d9cd9`) |
| Límite por origen | No existía | Sí, con `X-KC-Origen-Simulado` (la duda 398 ya corregida en el generador) |
| Fila (`POST /filas/general/turnos`) | No existía: pase por la API de apoyo | Sí (T-036) |
| Agrupación de eventos (500 ms) | Ya estaba (no se pudo quitar; ver `antes.md`) | Sí |
| Descarte de carga en la API (`503`) | No | Sí: > 600 en curso por proceso o > 5 s de espera desde el proxy |
| Observabilidad | Apagada | Apagada (`…-despues-1`) y encendida con muestreo al 10 % (`…-despues-2-obs`) |
| Generador | Misma PC (12 hilos, no dedicada) | Misma PC; CPU del generador ≤ 41 % por proceso, sin pasar de 80 % |

## Criterios de V01 §4.1 en "después"

| Métrica (V01 §4.1) | Umbral | Antes | Después, `obs` apagado | Después, `obs` encendido |
|---|---|---|---|---|
| Compras `completada` de los que pagaron (REN-01) | ≥ 99 % | 57,78 % | **94,45 %** ✗ | 68,50 % ✗ |
| Compras completadas en los 15 min (REN-01) | ≥ 7 400 | 1 726 | **5 594** ✗ | 2 823 ✗ |
| Errores (REN-01) | < 1 % | 5,87 % | **0,24 %** ✔ | 1,60 % ✗ |
| Cartelera y funciones p95 / p99 (REN-02) | 200 / 500 ms | 771 / 19 015 | **48 / 2 460** ✗ (p95 ✔) | 22 / 5 384 ✗ |
| Mapa p95 / p99 (REN-02) | 300 / 800 ms | 23 862 / 28 965 | **5 009 / 8 787** ✗ | 10 221 / 13 708 ✗ |
| Apartar p95 / p99 (REN-02) | 300 / 1 000 ms | 23 583 / 28 829 | **4 817 / 8 067** ✗ | 9 997 / 13 465 ✗ |
| Confirmar compra p95 / p99 (REN-02; `POST …/pagos` completo, cota superior: incluye la pasarela) | 1 000 / 2 000 ms | 38 135 / 39 978 | **12 897 / 14 487** ✗ | 14 053 / 14 824 ✗ |
| Cambio de asiento visible en otros, p99 (REN-03) | ≤ 2 s | 16 374 | **1 334** ✔ (contando no recibidos: 1 439 ✔) | 6 059 ✗ |
| Conexiones SSE simultáneas (REN-07) | ≥ 2 000 | 1 675 máx | **1 880 máx, mediana 1 519** ✗; reconexiones 18 (sin desconexiones masivas ✔) | 1 623 máx ✗ |
| Invariantes y cuadre al terminar | sin filas; `ok` | ✔ | **17 de 17 sin filas; `ok`** ✔; 0 interbloqueos | ✔ |

Sobre REN-07: el generador abre el SSE al entrar al mapa (V01 §4.1), y con recorridos más lentos
de lo previsto parte de los usuarios activos todavía está en la cartelera o en la fila (mediana de
usuarios activos 2 210, de SSE 1 519). No hubo `429` (la duda 398 quedó corregida).

## Resultado "antes" (4.1, ventana de régimen)

Detalle en `antes.md` y `2026-11-15-carga-sostenida-antes/`. CPU "antes": `api-1` 193 % de media
(techo ≈ 200 %), `db` 53 %, `worker` 28 %, `proxy` 22 %.

## Tablas completas (`guiones/comparar_carga.py`)

`python3 guiones/comparar_carga.py docs/evidencias/carga/2026-11-15-carga-sostenida-antes docs/evidencias/carga/2026-12-03-carga-sostenida-despues-1 docs/evidencias/carga/2026-12-03-carga-sostenida-despues-2-obs`

#### Umbrales de V01 §4.1 (ventana de régimen)

| Grupo | Umbral p95 / p99 | antes: p50 / p95 / p99 (ms) | despues-1: p50 / p95 / p99 (ms) | despues-2-obs: p50 / p95 / p99 (ms) |
|---|---|---|---|---|
| Cartelera y funciones | 200 / 500 | 80 / 771 / 19 015 (no) | 2 / 48 / 2 460 (no) | 1 / 22 / 5 384 (no) |
| Mapa de asientos | 300 / 800 | 541 / 23 862 / 28 965 (no) | 363 / 5 009 / 8 787 (no) | 628 / 10 221 / 13 708 (no) |
| Apartar | 300 / 1000 | 540 / 23 583 / 28 829 (no) | 464 / 4 817 / 8 067 (no) | 838 / 9 996 / 13 465 (no) |
| Confirmar compra (POST …/pagos completo, incluye la pasarela) | 1000 / 2000 | 20 352 / 38 135 / 39 978 (no) | 2 020 / 12 897 / 14 487 (no) | 1 490 / 14 053 / 14 824 (no) |

#### Errores y caudal (régimen)

| Dato | antes | despues-1 | despues-2-obs |
|---|---|---|---|
| Peticiones/s | 244,3 | 354,5 | 345,5 |
| Peticiones | 219 845 | 319 053 | 310 968 |
| Errores (5xx, tiempos agotados, conexión) | 12 894 (5,865 %) | 752 (0,236 %) | 4 966 (1,597 %) |
| 4xx inesperados | 1 008 | 393 | 299 |

#### Por ruta (régimen): p50 / p95 / p99 en ms, y errores

| Ruta | antes: n · p50 / p95 / p99 · errores | despues-1: n · p50 / p95 / p99 · errores | despues-2-obs: n · p50 / p95 / p99 · errores |
|---|---|---|---|
| `GET /cartelera` | 63 578 · 77,6 / 241,4 / 793,3 · 108 (0,17 %) | 69 416 · 1,6 / 6,3 / 14,6 · 0 (0,00 %) | 69 564 · 1,3 / 4,6 / 12,5 · 0 (0,00 %) |
| `GET /compras/{id}` | 1 806 · 763,0 / 23 112,5 / 28 691,7 · 176 (9,74 %) | 5 675 · 519,7 / 4 761,0 / 8 207,2 · 14 (0,25 %) | 2 831 · 340,1 / 9 391,7 / 13 007,2 · 102 (3,60 %) |
| `GET /eventos` | 10 517 · 10 115,8 / 31 722,8 / 40 644,1 · 1 897 (18,04 %) | 7 501 · 199,4 / 4 164,0 / 7 582,8 · 17 (0,23 %) | 4 609 · 354,4 / 9 852,6 / 15 763,6 · 157 (3,41 %) |
| `GET /filas/{ambito}/estado` | — | 66 593 · 1,5 / 6,5 / 14,2 · 0 (0,00 %) | 97 948 · 1,0 / 3,4 / 8,3 · 0 (0,00 %) |
| `GET /filas/{ambito}/turnos/mio` | — | 5 990 · 255,6 / 5 244,7 / 8 677,7 · 15 (0,25 %) | 3 362 · 2 670,2 / 11 614,3 / 14 416,2 · 504 (14,99 %) |
| `GET /funciones/{id}` | 26 744 · 94,2 / 16 333,5 / 26 805,9 · 1 142 (4,27 %) | 29 792 · 2,2 / 2 153,8 / 5 140,2 · 0 (0,00 %) | 29 493 · 1,6 / 3 853,4 / 10 974,6 · 0 (0,00 %) |
| `GET /funciones/{id}/mapa` | 45 699 · 541,3 / 23 861,8 / 28 964,6 · 4 863 (10,64 %) | 47 339 · 363,1 / 5 009,2 / 8 787,1 · 162 (0,34 %) | 30 761 · 628,0 / 10 220,9 / 13 708,4 · 1 593 (5,18 %) |
| `GET /peliculas/{id}` | 27 007 · 78,2 / 523,2 / 16 131,9 · 211 (0,78 %) | 29 826 · 1,6 / 9,7 / 663,9 · 0 (0,00 %) | 29 536 · 1,4 / 8,1 / 1 235,4 · 0 (0,00 %) |
| `GET /sedes` | 8 750 · 82,6 / 311,9 / 745,8 · 1 (0,01 %) | 8 749 · 10,9 / 29,3 / 49,9 · 0 (0,00 %) | 8 750 · 8,6 / 23,6 / 43,7 · 0 (0,00 %) |
| `GET /yo/entradas` | 1 599 · 976,1 / 24 353,9 / 28 865,0 · 166 (10,38 %) | 5 598 · 359,2 / 4 783,1 / 8 752,7 · 10 (0,18 %) | 2 722 · 201,9 / 9 312,2 / 12 807,5 · 104 (3,82 %) |
| `POST /apartados` | 6 455 · 539,7 / 23 582,9 / 28 829,4 · 641 (9,93 %) | 7 303 · 463,6 / 4 817,1 / 8 067,1 · 19 (0,26 %) | 4 699 · 838,1 / 9 996,5 / 13 465,4 · 155 (3,30 %) |
| `POST /compras` | 5 063 · 658,8 / 24 421,8 / 29 090,6 · 526 (10,39 %) | 6 835 · 495,4 / 4 930,4 / 8 627,5 · 25 (0,37 %) | 4 349 · 814,6 / 10 480,5 / 13 767,3 · 235 (5,40 %) |
| `POST /compras/{id}/pagos` | 4 127 · 20 352,5 / 38 135,1 / 39 977,9 · 2 278 (55,20 %) | 6 159 · 2 020,1 / 12 897,4 / 14 487,0 · 434 (7,05 %) | 4 121 · 1 489,5 / 14 053,1 / 14 823,5 · 1 297 (31,47 %) |
| `POST /filas/{ambito}/turnos` | 6 967 · 81,7 / 172,3 / 539,8 · 9 (0,13 %) | 8 556 · 251,7 / 4 774,1 / 8 797,3 · 31 (0,36 %) | 9 117 · 260,4 / 9 741,1 / 13 499,0 · 539 (5,91 %) |
| `POST /funciones/{id}/sugerencias` | 7 406 · 459,5 / 23 897,3 / 29 166,3 · 876 (11,83 %) | 7 562 · 329,8 / 4 765,7 / 9 085,8 · 25 (0,33 %) | 4 985 · 628,0 / 10 461,1 / 13 792,6 · 280 (5,62 %) |
| `POST simulador /pasarela/v1/tokens` | 4 127 · 4,0 / 7,8 / 62,3 · 0 (0,00 %) | 6 159 · 8,7 / 34,7 / 99,0 · 0 (0,00 %) | 4 121 · 6,9 / 29,1 / 127,8 · 0 (0,00 %) |

#### Recorridos, SSE y eventos

| Dato | antes | despues-1 | despues-2-obs |
|---|---|---|---|
| Llegadas | 9 250 | 9 250 | 9 250 |
| Llegaron a pagar | 5 585 | 8 425 | 4 121 |
| Completadas (vistas por el cliente) | 3 227 | 7 957 | 2 823 |
| % de los que pagaron | 57,78 | 94,45 | 68,50 |
| Completadas terminadas en los 15 min | 1 726 | 5 594 | 2 823 |
| Peticiones por recorrido (media) | 27,2 | 40,6 | 37,0 |
| SSE simultáneas: máx | 1 675 | 1 880 | 1 623 |
| SSE simultáneas: mediana en régimen | 1 264 | 1 519 | 1 122 |
| SSE: reconexiones | 4 205 | 18 | 163 |
| Evento visible en otros: p50 / p95 / p99 ms | 489 / 4 743 / 16 374 | 488 / 520 / 1 334 | 487 / 633 / 6 059 |
| Evento: recibidos en ≤ 2 s | 87,22 % | 99,19 % | 97,62 % |
| Evento: p99 contando no recibidos (ms) | infinito | 1 439 | 6 431 |
| CPU del generador: máx por proceso % | 33 | 40 | 41 |

#### CPU por contenedor (docker stats, régimen; 100 % = un núcleo): media / p95

| Contenedor | antes | despues-1 | despues-2-obs |
|---|---|---|---|
| `api-1` | 193 / 230 | 155 / 207 | 124 / 201 |
| `api-2` | — | 156 / 206 | 129 / 210 |
| `correo` | 4 / 14 | 6 / 16 | 4 / 13 |
| `db` | 53 / 97 | 121 / 187 | 81 / 151 |
| `observabilidad` | — | — | 15 / 36 |
| `proxy` | 22 / 29 | 37 / 49 | 28 / 43 |
| `redis` | 8 / 13 | 14 / 22 | 10 / 19 |
| `simulador` | 14 / 32 | 20 / 44 | 15 / 39 |
| `worker` | 28 / 92 | 70 / 96 | 56 / 98 |
| **Suma de `api`** | 193 | 311 | 253 |
| **CPU de `api` por petición (ms)** | 7,90 | 8,78 | 7,32 |

"CPU de `api` por petición" divide la CPU de `api` entre **todas** las peticiones, incluidas las
que sirve la micro-caché. Contando solo las que llegan a la API (≈ 151/s en `…-despues-1`, de los
registros `peticion`), son ≈ 20 ms por petición: el mapa (un tercio de ellas), sugerencias,
turnos, compras y pagos, más el reparto del SSE y los avisos de la pasarela, que no son peticiones
del generador.

## Por qué "después" no cumple: la causa, con evidencia

1. **CPU de `api` saturada.** `docker stats` (en `resumen.json` de cada corrida): `api-1` y `api-2`
   a p95 207 % y 206 % con 2 procesos cada una. Las latencias crecen igual en todas las rutas que
   llegan a Python (mapa, apartar, compras, turnos: p95 ≈ 4,8–5,2 s) y no en las que salen de la
   micro-caché (cartelera, fichas, estado: p95 < 50 ms). Si fuera la base, se verían esperas en
   `pg_stat_activity` (`pg_stat_activity.csv`: sin esperas por bloqueos de filas en régimen) y 0
   interbloqueos.
2. **Los pagos pasan los 15 s.** `POST …/pagos` espera a la pasarela dentro del proceso saturado:
   419 `504` en `…-despues-1`. Esas compras **no se perdieron** (cuadre `ok`, invariantes sin
   filas, bandeja vacía al terminar): el generador las cuenta como "error" porque no vio la
   respuesta.
3. **La máquina está llena.** PC entera p50 83,5 %, p95 92,2 % con 2 procesos por réplica
   (`cpu_generador.pc_entera_pct`). Con 3 procesos se recuperaría CPU para `api`, pero eso pasa del
   80 % (ver el experimento). En una máquina con más núcleos libres es lo primero que habría que
   probar (anotado para T-055).

No se corrigió más en esta sesión: no hay una pieza dominante en el perfil (sesiones A y B: FastAPI
≈ 21 %, Redis ≈ 15 %, Python y la librería estándar ≈ 35 %, `kuntur` < 5 %), y recortar CPU por
petición en serio pide cambios de diseño (por ejemplo, menos idas a Redis por petición o un mapa
cacheado por versión) que no son de esta tarea.

## Qué cambió entre antes y después, y qué produjo cada cambio

| Cambio | Commit | Qué se midió |
|---|---|---|
| Segunda réplica de `api`, micro-caché y límite por origen en el `proxy` | `28a2176` (T-039) | Es la mejora principal de la 4.1: caudal 244 → 355 peticiones/s y errores 5,87 % → 0,24 %. La micro-caché sirve sola la cartelera, las fichas, `/sedes` y el estado de la fila (cartelera p95 241 → 6 ms); a la API llegan ≈ 151 peticiones/s de 355. La CPU de `api` pasa de 193 % (1 réplica) a 311 % (2), y sigue siendo el límite |
| Fila real (Lua en Redis) en lugar del pase de prueba | `a989257` (T-036) | En 4.2: el estado de la fila sale de la micro-caché (2,4–2,8 millones de consultas, p50 0,5–0,6 ms, 0 errores). Un turno cuesta 5,3 ms de CPU de `api` (A04 suponía 1 ms; duda 401) |
| La cartelera escribe solo los filtros presentes | `fbccfe0` | Plan genérico de Q3 con su índice: de filtrar 160 funciones a leer 35 (`docs/evidencias/planes/`) |
| La cartelera cuenta libres/ocupados/bloqueados en una pasada | `bd3e2a9` | De 708 a 236 buffers y de 3,0 a 1,75 ms por consulta |
| Apartar lee solo los asientos pedidos antes de bloquear | `a451a23` | CPU por apartado perdedor de 5,90 a 4,85 ms (−18 %, cProfile) |
| El grupo de Redis espera una conexión en vez de fallar | `21ac59a` | Antes: 150 de cada 250 comandos simultáneos fallaban (`MaxConnectionsError`) y la sesión y los límites fallaban abiertos bajo carga. Después: 0 |
| uvicorn mantiene las conexiones más que nginx | `0917860` | Con `obs`, 5 `502` por `Connection reset by peer` en 4.3 → 0 |
| Por OTLP solo salen registros `WARNING` o más | `fce7c89` | ≈ −5 % de CPU por petición con `obs` encendido |
| Las rutas privadas saltan la micro-caché | `97d9cd9` | `proxy_cache_lock` serializaba entre usuarios `turnos/mio`, el mapa y `/yo/entradas`: `turnos/mio` 178/s → 738/s a igual CPU. En 4.2 esto **empeoró** los errores visibles (2 632 → 4 809), porque el candado frenaba sin querer la avalancha (ver `2026-12-03-llegada-masiva-2-sin-candado/analisis.md`) |
| `/apartados*` se muestrea al 10 %, no al 100 % (duda 394) | `aa25f53` | Con `obs`, la CPU de un apartado perdedor era 8,6 ms (4,8 sin `obs`) por los ≈ 12 tramos de cada petición; ahora solo el 10 % los lleva. En la 4.1 con `obs` no se volvió a medir sin el cambio |
| La API descarta con `503` lo que sobra (dudas 400) | `7f4ec0a`, `2535d94`, `5ef6c48` | 4.2 con 2 procesos: errores visibles 5 629 → 1 461, `no live upstreams` 76 441 → 30 454, tiempos agotados 11 752 → 5 586. El tope por cantidad solo (600 en curso) casi no actuó: la cola está antes de la app; el que sirve es el de espera (> 5 s desde que nginx la envió, `X-KC-Enviada`). En la 4.1 no actúa (0 `503`) |
| Procesos por `WEB_CONCURRENCY` y conexiones repartidas (experimento de las dudas 393 y 401) | `8eb81c8` | Ver abajo y `experimento-procesos.md`. Se queda en 2 |

## Costo del perfil `obs`

| | `obs` apagado | `obs` encendido |
|---|---|---|
| 4.1: errores | 0,24 % | 1,60 % |
| 4.1: compras completadas de los que pagaron | 94,45 % | 68,50 % |
| 4.1: p95 de apartar / mapa | 4,8 s / 5,0 s | 10,0 s / 10,2 s |
| 4.1: CPU de `api` (suma, media) | 311 % | 253 % (menos peticiones atendidas, cada una más cara) |
| 4.1: CPU del contenedor `observabilidad` | — | 15 % (p95 36 %) |
| 4.3: CPU por apartado perdedor (sesión A, antes de `aa25f53`) | 4,8 ms | 8,6 ms (8,2 con `fce7c89`) |

Con la API ya saturada, cualquier CPU extra se paga en latencia y en tiempos agotados: el costo de
`obs` (instrumentación ASGI, SQLAlchemy y Redis en cada petición aunque solo se guarde el 10 %, más
las métricas y el exportador) convierte una API al límite en una API sobrepasada. Lo que más falla
con `obs` es la fila (`error:fila` en 4 434 recorridos: `turnos/mio` con 15 % de errores).

## Experimento: procesos por réplica (dudas 393 y 401)

Resumen de `experimento-procesos.md`:

| Procesos por réplica | 4.3: p99 de apartar | 4.3: máquina en las ráfagas (p95) | 4.2: errores visibles | 4.2: sin `5xx` | 4.2: máquina (p95) |
|---|---|---|---|---|---|
| 2 (elegido) | 2,07–2,09 s | ≈ 65 % | 1 461 | 98,56 % | 99,2 % |
| 3 | 1,89–1,94 s | ≈ 89 % | 766 | 98,89 % | 99,8 % |
| 4 | 1,79 s | ≈ 97 % | 4 220 | 97,76 % | 100 % |

Se quedan **2 procesos**: es la única configuración bajo el 80 % de la máquina en la 4.3. 3 procesos
dieron los mejores números de las dos pruebas, pero pasan el 80 %; en la 4.2 ninguna configuración
queda debajo (el generador ocupa ≈ 4 núcleos al 87–98 %). Ninguna cumple las metas de 4.2 ni de
4.3.

## Otras pruebas de la sección 4

| Prueba | Resultado | Dónde |
|---|---|---|
| 4.3 mismo asiento | 1 ganador por ronda, 0 `5xx`, 0 interbloqueos; **p99 2,07–2,09 s** con la configuración elegida (meta < 1 s) | `2026-12-0x-mismo-asiento-*`, `experimento-procesos.md` |
| 4.2 llegada masiva | **No cumple**: 1 461 errores visibles (meta 0), 98,56 % sin `5xx` (meta 99,9 %), RN-40 ρ 0,57; cumple ESP-02 y ESP-03; generador sobre 80 % | `2026-12-03-llegada-masiva-*` |
| 4.5 caída y V01 §5 | **0 compras `completada` perdidas**, invariantes y cuadre correctos en todas; F20 4 de 4; cortacircuitos cerrado y 0 apartados vencidos con el simulador lento. **No cumplen**: ventana tras `kill api-2` 145 s (`api-1` sola no lleva la carga y vuelve la cascada), sonda 95,7–95,9 % (meta 99,5 %), y la 4.3 con `CAOS=1` (ganadores sucesivos, no simultáneos; invariantes sin filas). Las ventanas de `kill worker`, `restart db` y `simulador-lento` miden errores de fondo de la saturación (ver avance) | `2026-12-03-caida*`, `…-mismo-asiento-12-caos` |
| 4.6 estrés | Quiebre en 750 llegadas/min (fila normal) y 1 000 (variante); capacidad sostenida ≈ 480 compras/min y 378 peticiones/s; margen × 0,97; primer componente saturado: `api` | `estres.md`, `2026-12-03-estres-*` |

## Cómo repetir

```bash
guiones/carga_sostenida.sh docs/evidencias/carga/<fecha>-carga-sostenida-despues          # obs apagado
OBS=1 guiones/carga_sostenida.sh docs/evidencias/carga/<fecha>-carga-sostenida-despues-obs # obs encendido
python3 guiones/comparar_carga.py docs/evidencias/carga/2026-11-15-carga-sostenida-antes \
  docs/evidencias/carga/<fecha>-carga-sostenida-despues docs/evidencias/carga/<fecha>-carga-sostenida-despues-obs
WEB_CONCURRENCY=3 guiones/con_muestreo.sh <carpeta> pruebas/carga/mismo_asiento.sh <carpeta>  # experimento
```
