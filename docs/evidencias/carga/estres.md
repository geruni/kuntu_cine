# Prueba de estrés (V01 §4.6, CA-RNF-REN-08-1)

T-053, sesión C (2026-12-03). Configuración final de la rama: 2 réplicas de `api` × 2 procesos,
micro-caché, límite por origen con `X-KC-Origen-Simulado`, descarte de carga (`503`), `obs`
apagado, escenario `carga`. Generador en la misma PC (12 hilos, no dedicada).

```bash
guiones/carga_sostenida.sh docs/evidencias/carga/2026-12-03-estres-1 --estres                          # fila general con su cupo (2 000)
FILA_MAX_ACTIVOS=20000 guiones/carga_sostenida.sh docs/evidencias/carga/2026-12-03-estres-2-fila-alta --estres  # variante
(cd pruebas/carga && uv run python -m generador.estres ../../docs/evidencias/carga/<carpeta>)
```

`--estres`: llegada de 500 recorridos/min que sube 250 cada 3 min (500, 750, …, 2 750), sin
ráfagas, 30 min. En la variante, `fila_max_activos` se subió a 20 000 con `PUT
/admin/parametros/fila_max_activos` **solo para esa corrida** y se devolvió a 2 000 al terminar
(`configuracion.txt`: `2000 -> 20000` y `20000 -> 2000`; leído otra vez después: 2 000). Al terminar
cada corrida: `make invariantes` 17 de 17 sin filas, cuadre `ok`, bandeja de salida vacía
(`resumen.md`, sección "Al terminar").

## Por escalón

Punto de quiebre (V01 §4.6): primer escalón con p95 de apartar > 600 ms **o** errores > 1 %.
CPU: `docker stats` por contenedor, media del escalón (100 % = un núcleo; cada réplica de `api` tiene
2 procesos, techo ≈ 200 %).

**Con la fila general normal** (`2026-12-03-estres-1`):

| Escalón | Llegadas/min | Compras/min | Peticiones/s | p95 apartar (ms) | Errores % | `api-1` / `api-2` | `db` | `worker` | ¿Quiebre? |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 500 | 96 | 216 | 52 | 0,0 | 54 / 56 | 35 | 16 | no |
| 1 | 750 | 482 | 378 | **620** | 0,0 | 148 / 155 | 121 | 71 | **sí** |
| 2 | 1 000 | 496 | 620 | 1 850 | 0,0 | **188 / 188** | 150 | 90 | sí |
| 3 | 1 250 | 507 | 809 | 2 873 | 0,0 | 111 / 117 | 100 | 72 | sí |
| 4–9 | 1 500 – 2 750 | 55 → 0 | 894 → 1 670 | sin apartados | 0,0 | ≤ 20 | ≤ 16 | ≤ 18 | (no medible) |

**Variante con `fila_max_activos` = 20 000** (`2026-12-03-estres-2-fila-alta`):

| Escalón | Llegadas/min | Compras/min | Peticiones/s | p95 apartar (ms) | Errores % | `api-1` / `api-2` | `db` | `worker` | ¿Quiebre? |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 500 | 100 | 217 | 32 | 0,0 | 46 / 45 | 27 | 12 | no |
| 1 | 750 | 481 | 378 | 497 | 0,0 | 153 / 153 | 126 | 74 | no |
| 2 | 1 000 | 439 | 615 | **4 414** | 0,83 | **187 / 186** | 137 | 89 | **sí** |
| 3 | 1 250 | 436 | 806 | 5 573 | 0,03 | 124 / 106 | 99 | 69 | sí |
| 4–9 | 1 500 – 2 750 | 68 → 0 | 895 → 1 672 | sin apartados | 0,0 | ≤ 20 | ≤ 16 | ≤ 18 | (no medible) |

**Los escalones 4 a 9 no miden el servidor.** El análisis automático (`estres.md` de cada carpeta)
dice "capacidad máxima sostenida 2 750 llegadas/min, margen × 5,5", y **eso es falso**: toma como
"sin quiebre" los escalones en que ya no hubo ningún apartado (p95 `None`). Desde el escalón 4 los
recorridos nuevos se quedan en la fila: `error:fila` en 44 276 de 49 250 recorridos de la variante
("sin admitir en el tiempo máximo"). Aun con `fila_max_activos` alto, la fila general admite a lo
sumo `fila_ritmo_general_por_min` = **500 por minuto** (E02 §9), así que la variante tampoco puede
pasar de ≈ 500 compras/min. Las peticiones/s de esos escalones son casi todas `GET …/estado`, que
sirve la micro-caché del `proxy` sin llegar a la API (CPU de `api` ≤ 20 %). Lo anoto como duda para
la verificadora (el análisis) y para el diseño (V01 §4.6 sube el cupo pero no el ritmo).

## Resultado

- **Punto de quiebre:** escalón 1 (**750 llegadas/min**) con la fila normal (p95 de apartar 620 ms);
  escalón 2 (**1 000 llegadas/min**) en la variante (p95 4,4 s, errores 0,83 %).
- **Capacidad máxima sostenida:** ≈ **480 compras/min** y ≈ **378 peticiones/s** (escalón 1 de la
  variante: p95 de apartar 497 ms, 0 errores). Es también el techo de la admisión (500/min), así que
  con la fila activa no se puede medir más arriba.
- **Margen sobre la meta:** la meta de V01 §4.1 / RNF-REN-01 es 500 recorridos/min (≥ 7 400 compras
  en 15 min, ≈ 493 compras/min). 480 / 493 ≈ **× 0,97: no hay margen**. Y los escalones de 3 min no
  llegan al régimen (un recorrido dura ≈ 4–5 min): en la 4.1 de 15 min a 500/min con ráfagas, el p95
  de apartar es 4,8 s (`2026-12-03-carga-sostenida-despues-1`), muy por encima del umbral de quiebre.
  En régimen, **el quiebre está en la meta misma o por debajo**.
- **Primer componente que se satura: `api`** (CPU). Evidencia:
  - `docker stats`: `api-1` y `api-2` llegan a 187–188 % en el escalón 2 (techo ≈ 200 %, 2 procesos
    cada una; máximo 213–214 %), mientras `db` está en 137–150 % de 12 núcleos, `redis` en 16 %, el
    `proxy` en ≈ 50 % y el `simulador` en ≈ 25 %.
  - `pg_stat_activity` (cada 5 s, `pg_stat_activity.csv`): **0** muestras con esperas de tipo
    `Lock` en las dos corridas; lo activo espera `ClientRead` (la base espera a la API) o escribe el
    WAL. 0 interbloqueos.
  - Conexiones de la base: el grupo de cada proceso no se agota: sin `QueuePool` ni `TimeoutError`
    en los registros de `api` de la variante (`registro-errores.txt`, solo conteos; en
    `estres-1` ese conteo no se guardó porque el guion se cortó tras el generador). Sí hay 10
    `Exception terminating connection` (conexiones que SQLAlchemy cierra cuando se cancela una
    petición en curso).
  - Retraso del bucle de eventos: no hay métrica directa (E11 §6.2 no la define). Se ve de forma
    indirecta: en la 4.2, las peticiones esperaron más de 5 s **antes** de entrar a la app (las
    descartó el middleware por `X-KC-Enviada`; ver `antes-y-despues.md`), y en este estrés la
    latencia sube igual en todas las rutas que llegan a Python y no en las que sirve la micro-caché.
  - El segundo en saturarse es el `worker` (un solo proceso): 89–90 % en el escalón 2.
- **Qué se haría para subir el límite**, en orden de costo:
  1. Más núcleos para `api`: 3 procesos por réplica dieron −9 % de p99 en la 4.3 y −48 % de errores
     visibles en la 4.2 (`experimento-procesos.md`), pero en esta PC pasan el 80 % de CPU de la
     máquina. En una máquina sin el generador es lo primero (anotado para T-055).
  2. Recortar CPU por petición: hoy ≈ 20 ms de CPU por petición que llega a la API en la mezcla de
     la 4.1 (≈ 5 ms un apartado perdedor o un turno; A04 suponía 1 a 3 ms). Sin una pieza dominante
     (FastAPI ≈ 21 %, Redis ≈ 15 %, Python ≈ 35 %): menos idas a Redis por petición (sesión, dos
     límites, reloj), el mapa cacheado por versión de la función (un tercio de las peticiones de la
     API) y menos trabajo por evento en el reparto del SSE.
  3. Un segundo proceso de `worker` o repartir sus trabajos, porque es el siguiente en saturarse.
  4. Para medir el servidor por encima de 500/min: una variante que suba también
     `fila_ritmo_general_por_min`, y escalones de al menos 6 min para llegar al régimen.

## Limitaciones de esta medición

- El generador corre en la misma PC que el sistema: en el escalón 2, la PC entera pasa de 88 %
  (p95 de `cpu_generador.pc_entera_pct`), aunque cada proceso del generador queda bajo 80 % (≤ 51 %).
- Los escalones de 3 min (V01 §4.6) son más cortos que un recorrido, así que cada escalón mide una
  transición y no un régimen.
