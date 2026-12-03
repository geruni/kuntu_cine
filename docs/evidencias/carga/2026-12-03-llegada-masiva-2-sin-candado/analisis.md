# 4.2 Llegada masiva: análisis de las dos corridas (T-053, sesión B)

Dos corridas completas de `python -m generador.llegada` (20 000 usuarios: 5 000 en la sala previa y
15 000 tras abrir, 40 % en los primeros 10 s; duda 114 de la verificadora), perfil
`docker-compose.carga.yml` (2 réplicas × 2 procesos uvicorn, micro-caché, límite por origen),
observabilidad apagada, escenario `carga`. Antes, el humo (`--humo`, 400 usuarios) pasó: 399 de
400 recorridos `completada`, 0 errores visibles, 0 `5xx`.

| | Corrida 1 (`…-llegada-masiva-1-inicial`) | Corrida 2 (`…-llegada-masiva-2-sin-candado`) |
|---|---|---|
| Código | `dccd04a` | `97d9cd9` (las rutas privadas saltan la micro-caché) |
| Hora (UTC) | 06:22 a 06:46 | 06:59 a 07:23 |

## Criterios (V01 §4.2)

| Criterio | Meta | Corrida 1 | Corrida 2 |
|---|---|---|---|
| REN-06 errores visibles en la fila (tras 5 reintentos) | 0 | **2 632** | **4 809** |
| REN-06 activos simultáneos | ≤ 2 000 | 2 000 ✔ | 2 000 ✔ |
| ESP-02 admisiones por minuto | 500 ± 10 % (300 tras el cambio) | min 0: **587**; 1–4: 540, 498, 506, 494 ✔; 6: 301 ✔; desde el 7 el cupo está lleno | min 0: **381**, 1: **606**; 2–4: 496, 505, 506 ✔; 6–7: 301, 303 ✔; desde el 8 el cupo está lleno |
| ESP-02 cambio de ritmo efectivo | ≤ 2 s | 0,16 s ✔ | **4,96 s** |
| RN-40 tras abrir: ρ(llegada, ordinal) | ≥ 0,99 | **0,951** | **0,882** |
| RN-40 sala previa: \|ρ\| | < 0,05 | 0,017 ✔ | 0,018 ✔ |
| ESP-03 estado nuevo cada | ≤ 30 s | 147 s (ver duda 399) | 146 s (ver duda 399) |
| ESP-05 sin pase → `PASE_REQUERIDO` | 100 % | **962 / 1 000** (los 38 restantes: `502`) | **943 / 1 000** |
| ESP-04 aviso de agotado | ≤ 10 s | sin dato (no se agotó) | sin dato (no se agotó) |
| FIA-03-1 peticiones sin `5xx` | ≥ 99,9 % | **98,59 %** | **97,83 %** |
| Invariantes (`make invariantes`) y cuadre | sin filas; `ok` | 17 de 17 sin filas; `ok`; outbox vacío ✔ | 17 de 17 sin filas; `ok`; outbox vacío ✔ |

Ninguna petición sin pase pasó: lo que falta en ESP-05 son `502` en plena cascada (abajo), no un
hueco de seguridad. Recorridos `completada`: 1 310 y 1 458 de 20 000 (la mayoría quedó en
`error:fila`).

## Qué pasó: saturación de `api` en la apertura y cascada en el `proxy`

1. **CPU de `api` al tope en la apertura.** En el minuto de la apertura llegan ≈ 800 `POST …/turnos`
   por segundo más los 5 000 `GET …/turnos/mio` de la sala previa (repartidos en 10 s). Medido aparte
   (banco con 2 000 peticiones, CPU leída del cgroup de los contenedores): **un turno cuesta 5,3 ms de
   CPU de `api`**, `turnos/mio` 4,7–5,1 ms y el estado sin caché 3,6 ms. A04 §4.1 presupuesta ≈ 1 ms.
   El pico pide ≈ 6–7 núcleos y hay 4 procesos: las dos réplicas pasan 10 muestras seguidas a
   185–188 % (techo ≈ 200 %). Perfil (cProfile en un proceso): el código de `kuntur` es < 5 %; el resto
   es FastAPI (≈ 21 %: recorre ≈ 89 rutas por petición), Redis (≈ 15 %: 5 idas por turno), funciones
   de Python y la librería estándar (≈ 35 %) y SQLAlchemy/asyncpg (≈ 12 %: 2 consultas). No hay una
   pieza dominante (duda 401).
2. **El `proxy` marca caídas las dos réplicas.** Las peticiones que esperan más de 15 s reciben `504`
   (9 981 y 13 203 `upstream timed out`), y nginx cuenta cada tiempo agotado como falla del
   upstream. Con `max_fails=2 fail_timeout=5s` (E11 §2.2) las dos réplicas quedan fuera a la vez y
   todo lo que llega en esos 5 s recibe `502` al instante: **52 917 y 60 664 `no live upstreams`**,
   también el mapa, el SSE y los pagos de quienes ya compraban (duda 400). Los clientes reintentan
   (hasta 5 veces) y la avalancha se alimenta.
3. **RN-40 tras abrir** se rompe por lo mismo: el ordinal se asigna cuando la API atiende el turno,
   y con p50 de 5,7–7,1 s y reintentos tras un `502` el orden de atención ya no es el de llegada.
4. **`worker` al 92–95 %** (un proceso) en los minutos de más compras: probablemente explica que el
   cambio de ritmo tardara 4,96 s en la corrida 2 (el `tick` de `admitir_fila` es el que lo lleva a
   Redis). Hipótesis, no medida por separado.

## La corrección del candado (`97d9cd9`) y por qué la corrida 2 salió peor

En la corrida 1, `GET …/turnos/mio` tenía p50 1,5 s. En un banco aparte, con la API casi ociosa
(0,7 núcleos), solo atendía 178/s: `proxy_cache_lock on` (micro-caché de E11 §2.2) con una clave sin la cookie serializaba
**entre todos los usuarios** las rutas privadas (una petición a la vez por URL; las demás esperan
en pasos de 500 ms). Medido: `turnos/mio` 178/s → 738/s con la corrección, a igual CPU por
petición. Es un defecto real (afecta también al mapa y a `/yo/entradas` en la carga normal) y se
deja corregido.

En la 4.2, sin embargo, ese candado hacía de freno: al quitarlo llegan más `turnos/mio` a la vez a
una API que ya está al tope, y los errores visibles suben (2 632 → 4 809). Es una sola corrida de
cada una (no se midió la variación), pero la dirección es clara. El problema de fondo sigue siendo
el 1 y el 2 de arriba, que son decisiones del diseño (dudas 400 y 401).

## Limitaciones

- La CPU del generador no quedó registrada: `generador.llegada` no llena `cpu_generador` y
  `guiones/muestrear_cpu.sh` solo ve contenedores (duda 402). V01 §4.2 pide repetir en otra máquina
  si pasa de 80 %; no se puede afirmar ni descartar.
- ESP-02: `llegada.md` deja vacía la celda (el valor es una lista); las ventanas están en
  `llegada.json`. El análisis marca "no cumple" porque cuenta también los minutos sin cupo (desde
  que los activos llegan a 2 000, a los ≈ 8 min, se admite solo lo que se libera), y V01 pide
  medir "mientras hay espera y cupo" (duda 403). Con cupo, solo fallan los minutos de la apertura
  (cubeta llena con 10 s de ráfaga, E09 §6.4, y la cascada). ESP-04 no se midió porque la preventa
  no se agotó en 20 min.
- `pg_stat_activity.csv` (cada 5 s) no muestra esperas por bloqueo durante la carga; la base llegó
  a 133–144 % de CPU en el pico (de 1 200 %): no es el límite.

## Archivos

`llegada.md` / `llegada.json` (criterios), `resumen.md` / `resumen.json` (por ruta),
`bruto.tar.xz`, `cpu.csv` (CPU por contenedor cada ≈ 1 s), `pg_stat_activity.csv`,
`proxy-errores.txt` (solo en la 2: conteo de errores del registro del `proxy`),
`configuracion-entorno.txt`, `configuracion.json`, `invariantes-al-terminar.txt`,
`api-invariantes-al-terminar.json`, `cuadre-al-terminar.json`, `outbox-al-terminar.json`,
`cambio_ritmo.json`, `muestras_fila.csv`, `sin_pase.csv`, `preventa.json`, `generador.log`.
