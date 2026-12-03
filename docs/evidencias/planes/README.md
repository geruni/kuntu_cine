# Planes de las consultas críticas (E06 §13, CA-RNF-REN-05-1)

T-053, sesión A (2026-12-02). Se generan con `guiones/planes_consultas.sh` (unos 5 s; deja la base con el escenario `carga` recién cargado).

## Cómo se midió

- **Datos:** escenario `carga` (V03 §3.7: 290 funciones, 43 500 `asiento_funcion`, 8 películas). Ese escenario trae `apartado`, `entrada` y `outbox_evento` vacías, y un plan sobre una tabla vacía no dice nada. Por eso, **dentro de una transacción que al final se deshace**, el guion agrega el volumen que deja una prueba de carga sostenida (V01 §4.1; E06 §15 habla de ≈ 19 000 entradas): 20 000 apartados (1 000 activos, ≈ 200 ya vencidos), 19 000 entradas vigentes y 60 300 eventos de la bandeja de salida (300 pendientes), y hace `ANALYZE`.
- **Dos planes por consulta:** asyncpg prepara todas las sentencias. PostgreSQL usa un plan *personalizado* (con los valores) las primeras 5 veces y después puede pasar a un plan *genérico* (sin valores). Por eso cada consulta se explica con los dos (`plan_cache_mode = force_generic_plan` para el segundo).
- **Dos formas:** la consulta tal como la escribe E06 §13 y, cuando el código usa otra, también la del código (el archivo dice la función de origen).
- `EXPLAIN (ANALYZE, BUFFERS)` en PostgreSQL 17.12, con la caché caliente (las tablas caben en `shared_buffers`).

## Resultado (meta: < 50 ms y el índice de E06 §13)

| Consulta | Archivo | Índice de E06 §13 | Peor tiempo | ¿Usa el índice? |
|---|---|---|---|---|
| Q1 mapa | `q1-mapa.txt` | `asiento_funcion_pkey` | 0,06 ms | sí, en todas las formas y planes (*Index Scan*, 150 filas) |
| Q2 apartar | `q2-apartar.txt` | `asiento_funcion_pkey` | 0,03 ms | sí (*Index Scan* + *LockRows*, 10 filas) |
| Q3 cartelera | `q3-cartelera.txt` | `funcion_cartelera_idx` | 1,76 ms (forma del código) | sí, tras la corrección (abajo) |
| Q4 apartados vencidos | `q4-apartados-vencidos.txt` | `apartado_vence_idx` | 0,20 ms | sí |
| Q5 validar | `q5-validar.txt` | `entrada_pkey` | 0,02 ms | sí (1 fila) |
| Q6 bandeja de salida | `q6-bandeja-de-salida.txt` | `outbox_pendiente_idx` | 0,08 ms | sí (el índice parcial solo tiene los 300 pendientes, no los 60 000 procesados) |
| Q7 búsqueda | `q7-busqueda.txt` | `pelicula_titulo_trgm` | 0,08 ms | **no**: recorrido secuencial (ver abajo) |

Las cinco críticas de RNF-REN-05 (Q1 a Q5) cumplen las dos condiciones, con dos órdenes de magnitud de margen.

## Qué se corrigió

1. **Q3, plan genérico sin el índice** (commit `fbccfe0`). La cartelera escribía cada filtro opcional como `(:sede IS NULL OR f.sede_id = :sede)`. Con el plan personalizado da igual, pero el plan genérico no sabe si `:sede` es nulo, así que no puede usar `funcion_cartelera_idx (sede_id, inicia_en)`: iba por `funcion_reloj_idx` y filtraba 160 funciones para quedarse con 35 (`q3-cartelera-antes.txt`, forma del código, plan genérico). Ahora solo se escriben los filtros presentes, y los dos planes usan el índice.
2. **Q3, tres pasadas por los mismos asientos** (commit `bd3e2a9`). Cada función de la cartelera tenía tres subconsultas `count(*)` (libres, ocupados, bloqueados) sobre sus 150 asientos: 708 de los 786 buffers. Con un `CROSS JOIN LATERAL` y `count(*) FILTER` se recorren una vez: 236 buffers y **de 3,0 a 1,75 ms**.

## Lo que no se corrigió

- **Q7 no usa `pelicula_titulo_trgm`.** Con 8 películas (una página), el recorrido secuencial es el plan correcto: el planificador lo elige aunque el índice exista. Con el recorrido secuencial apagado, la forma de E06 usa el índice (*Bitmap Index Scan*, en el mismo archivo). La forma del código, además, filtra con `GREATEST(similarity, word_similarity) >= 0,3` para que "andez" encuentre "Los Andes en llamas" (con el `%` de E06 no aparece ninguna película). Esa expresión no puede usar el índice. Con un catálogo de cine (decenas de películas) no importa; queda como duda para el diseño.
- La forma del código de Q4 y Q6 lee los identificadores **sin** `FOR UPDATE SKIP LOCKED` y bloquea cada fila después, una por una (E09 §4.3; `plataforma/outbox.py`). El plan es el mismo índice.
