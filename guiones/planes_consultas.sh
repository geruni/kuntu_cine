#!/usr/bin/env bash
# Planes de las consultas criticas de E06 §13 (RNF-REN-05, CA-RNF-REN-05-1), T-053.
#
#   guiones/planes_consultas.sh [carpeta]        # por omision docs/evidencias/planes
#
# 1. Reinicia el escenario `carga` (V03 §3.7) por la API de apoyo.
# 2. En UNA transaccion que al final se deshace (ROLLBACK): agrega el volumen que deja una prueba
#    de carga sostenida (V01 §4.1; E06 §15: ≈ 19 000 entradas), porque el escenario `carga` trae
#    `apartado`, `entrada` y `outbox_evento` vacias y un plan sobre una tabla vacia no dice nada.
#    Despues `ANALYZE` (permitido dentro de una transaccion) para que el planificador lo vea.
# 3. Cada consulta se explica dos veces con `EXPLAIN (ANALYZE, BUFFERS)`: con plan personalizado
#    (primera ejecucion de una sentencia preparada) y con plan generico (`force_generic_plan`), que
#    es el que PostgreSQL puede elegir tras 5 ejecuciones de la misma sentencia preparada; asyncpg
#    prepara todas las sentencias, asi que los dos planes pueden darse en produccion.
# 4. Un archivo por consulta (`qN-<nombre>.txt`) con la consulta de E06 §13 y, si el codigo usa
#    otra forma, tambien la del codigo.
#
# No toca datos: la base queda con el escenario `carga` recien cargado.
set -euo pipefail

RAIZ="$(git rev-parse --show-toplevel)"
cd "$RAIZ"
SALIDA="${1:-docs/evidencias/planes}"
mkdir -p "$SALIDA"
URL="${KC_URL_PUBLICA:-https://localhost:8443}"
CLAVE="${KC_CLAVE_PRUEBA:-$(grep '^KC_CLAVE_PRUEBA=' .env | cut -d= -f2-)}"

echo "== reinicio del escenario carga" >&2
curl -skf -X POST "$URL/api/prueba/reinicio" -H "X-KC-Clave-Prueba: $CLAVE" \
  -H 'Content-Type: application/json' -d '{"escenario":"carga"}' >/dev/null

crudo="$(mktemp)"
trap 'rm -f "$crudo"' EXIT

docker compose exec -T db sh -c 'psql -U "$POSTGRES_USER" -d kuntur -X -q -v ON_ERROR_STOP=1 -P pager=off' \
  > "$crudo" <<'SQL'
\pset format unaligned
\pset tuples_only on
BEGIN;
SELECT now() AS ahora \gset
-- Parametros: la primera funcion en venta de LOL, 10 de sus asientos, un dia de cartelera.
SELECT f.id AS fid, f.sede_id AS sede, date_trunc('day', f.inicia_en AT TIME ZONE 'America/Lima') AS dia
  FROM funcion f JOIN sede d ON d.id = f.sede_id
 WHERE d.codigo = 'LOL' AND f.estado = 'en_venta' ORDER BY f.inicia_en, f.id LIMIT 1 \gset
SELECT '{' || string_agg(asiento_id::text, ',' ORDER BY asiento_id) || '}' AS asientos
  FROM (SELECT asiento_id FROM asiento_funcion WHERE funcion_id = :'fid' ORDER BY asiento_id LIMIT 10) x \gset

-- Volumen de una prueba 4.1 (sintetico, se deshace al final) ---------------------------------
INSERT INTO llave_firma (kid, clave_publica, estado, creada_en)
VALUES ('plan-sintetica', '\x00', 'retirada', :'ahora');

-- 20 000 apartados: 1 000 activos (vencen entre -2 y +8 min: ≈ 200 ya vencidos, como cuando
-- `expirar_apartados` va atrasado) y 19 000 cerrados.
INSERT INTO apartado (id, funcion_id, canal, cuenta_id, estado, ambito_fila, version_precios_id,
                      creado_en, vence_en, cerrado_en)
SELECT gen_random_uuid(), f.id, 'web', c.id,
       CASE WHEN c.n <= 1000 THEN 'activo' ELSE (ARRAY['convertido','vencido','cancelado'])[1 + c.n % 3] END,
       'general', (SELECT id FROM version_precios LIMIT 1),
       :'ahora'::timestamptz - interval '10 min',
       :'ahora'::timestamptz + make_interval(secs => (c.n % 600) - 120),
       CASE WHEN c.n <= 1000 THEN NULL ELSE :'ahora'::timestamptz END
  FROM (SELECT id, row_number() OVER (ORDER BY id) AS n FROM cuenta) c
  JOIN LATERAL (SELECT id FROM funcion WHERE estado = 'en_venta'
                ORDER BY id OFFSET (c.n % 160) LIMIT 1) f ON true
 WHERE c.n <= 20000;

-- 19 000 entradas vigentes (E06 §15) sobre asientos de funciones en venta.
INSERT INTO entrada (id, funcion_id, asiento_id, asiento_etiqueta, tipo_entrada, precio_centimos,
                     requiere_documento, kid, emitida_en)
SELECT gen_random_uuid(), af.funcion_id, af.asiento_id, 'S-1', 'adulto', 2000, false,
       'plan-sintetica', :'ahora'
  FROM asiento_funcion af JOIN funcion f ON f.id = af.funcion_id
 WHERE f.estado = 'en_venta'
 ORDER BY af.funcion_id, af.asiento_id LIMIT 19000;
SELECT id AS entrada FROM entrada ORDER BY id OFFSET 9500 LIMIT 1 \gset

-- 60 000 eventos ya procesados (≈ 6 por compra, A04 §3.1) y 300 pendientes (la mitad ya
-- disponibles).
INSERT INTO outbox_evento (id, tipo, agregado_id, datos, creado_en, disponible_en, procesado_en)
SELECT gen_random_uuid(), 'compra.completada', g::text, '{}'::jsonb,
       :'ahora'::timestamptz - interval '20 min', :'ahora'::timestamptz - interval '20 min',
       CASE WHEN g <= 60000 THEN :'ahora'::timestamptz - interval '19 min' END
  FROM generate_series(1, 60300) g;
UPDATE outbox_evento SET disponible_en = :'ahora'::timestamptz + make_interval(secs => (agregado_id::int % 120) - 60)
 WHERE procesado_en IS NULL;

ANALYZE apartado; ANALYZE entrada; ANALYZE outbox_evento;
ANALYZE asiento_funcion; ANALYZE funcion; ANALYZE pelicula;

\echo ==VOLUMEN==
SELECT 'funcion ' || count(*) FROM funcion;
SELECT 'asiento_funcion ' || count(*) FROM asiento_funcion;
SELECT 'apartado ' || count(*) || ' (activos ' || count(*) FILTER (WHERE estado = 'activo') || ')' FROM apartado;
SELECT 'entrada ' || count(*) FROM entrada;
SELECT 'outbox_evento ' || count(*) || ' (pendientes ' || count(*) FILTER (WHERE procesado_en IS NULL) || ')' FROM outbox_evento;
SELECT 'pelicula ' || count(*) FROM pelicula;
\echo ==PARAMETROS==
\echo funcion_id = :fid
\echo sede_id = :sede
\echo dia (America/Lima) = :dia
\echo asientos = :asientos
\echo entrada_id = :entrada
\echo ahora = :ahora

-- Cada bloque: ==Qn:<forma>== y luego el plan personalizado y el generico.
\echo ==Q1:E06==
PREPARE q1(uuid) AS SELECT asiento_id, estado, version FROM asiento_funcion WHERE funcion_id = $1;
\echo --personalizado--
EXPLAIN (ANALYZE, BUFFERS) EXECUTE q1(:'fid');
SET plan_cache_mode = force_generic_plan;
\echo --generico--
EXPLAIN (ANALYZE, BUFFERS) EXECUTE q1(:'fid');
RESET plan_cache_mode;

\echo ==Q1:codigo==
\echo -- inventario/repositorio.py::estados (agrega apartado_id)
PREPARE q1c(uuid) AS SELECT asiento_id, estado, version, apartado_id FROM asiento_funcion WHERE funcion_id = $1;
\echo --personalizado--
EXPLAIN (ANALYZE, BUFFERS) EXECUTE q1c(:'fid');
SET plan_cache_mode = force_generic_plan;
\echo --generico--
EXPLAIN (ANALYZE, BUFFERS) EXECUTE q1c(:'fid');
RESET plan_cache_mode;

\echo ==Q2:E06==
\echo -- igual en inventario/repositorio.py::bloquear_libres
PREPARE q2(uuid, uuid[]) AS SELECT asiento_id FROM asiento_funcion
  WHERE funcion_id = $1 AND asiento_id = ANY($2) AND estado = 'libre'
  ORDER BY asiento_id FOR UPDATE SKIP LOCKED;
\echo --personalizado--
EXPLAIN (ANALYZE, BUFFERS) EXECUTE q2(:'fid', :'asientos');
SET plan_cache_mode = force_generic_plan;
\echo --generico--
EXPLAIN (ANALYZE, BUFFERS) EXECUTE q2(:'fid', :'asientos');
RESET plan_cache_mode;

\echo ==Q3:E06==
PREPARE q3(uuid, timestamptz, timestamptz) AS
  SELECT id, pelicula_id, sala_id, inicia_en, estado FROM funcion
   WHERE sede_id = $1 AND estado IN ('en_venta','en_preventa') AND inicia_en >= $2 AND inicia_en < $3
   ORDER BY inicia_en;
\echo --personalizado--
EXPLAIN (ANALYZE, BUFFERS) EXECUTE q3(:'sede', (:'dia'::timestamp AT TIME ZONE 'America/Lima'), (:'dia'::timestamp AT TIME ZONE 'America/Lima') + interval '1 day');
SET plan_cache_mode = force_generic_plan;
\echo --generico--
EXPLAIN (ANALYZE, BUFFERS) EXECUTE q3(:'sede', (:'dia'::timestamp AT TIME ZONE 'America/Lima'), (:'dia'::timestamp AT TIME ZONE 'America/Lima') + interval '1 day');
RESET plan_cache_mode;

\echo ==Q3:codigo==
\echo -- cartelera/repositorio.py::funciones_en_venta como la llama cartelera/servicio.py::cartelera (sede y dia; sin limite)
PREPARE q3c(timestamptz, uuid, timestamptz, timestamptz, int) AS
SELECT f.id, f.formato, f.idioma, f.inicia_en, f.termina_en, f.estado, f.capacidad, f.preventa_id,
       p.id AS pelicula_id, p.titulo, p.clasificacion, p.duracion_min, p.poster_url,
       d.id AS sede_id, d.codigo AS sede_codigo, d.nombre AS sede_nombre, d.zona_precio,
       s.id AS sala_id, s.numero AS sala_numero, s.tipo AS sala_tipo,
       (SELECT count(*) FROM asiento_funcion af WHERE af.funcion_id = f.id AND af.estado = 'libre') AS libres,
       (SELECT count(*) FROM asiento_funcion af WHERE af.funcion_id = f.id AND af.estado IN ('apartado','vendido')) AS ocupados,
       (SELECT count(*) FROM asiento_funcion af WHERE af.funcion_id = f.id AND af.estado = 'bloqueado') AS bloqueados
  FROM funcion f JOIN pelicula p ON p.id = f.pelicula_id JOIN sede d ON d.id = f.sede_id JOIN sala s ON s.id = f.sala_id
 WHERE f.estado IN ('en_venta','en_preventa') AND f.inicia_en > $1 AND p.activa
   AND f.sede_id = $2 AND f.inicia_en >= $3 AND f.inicia_en < $4
 ORDER BY f.inicia_en, f.id LIMIT $5;
\echo --personalizado--
EXPLAIN (ANALYZE, BUFFERS) EXECUTE q3c(:'ahora', :'sede', (:'dia'::timestamp AT TIME ZONE 'America/Lima'), (:'dia'::timestamp AT TIME ZONE 'America/Lima') + interval '1 day', NULL);
SET plan_cache_mode = force_generic_plan;
\echo --generico--
EXPLAIN (ANALYZE, BUFFERS) EXECUTE q3c(:'ahora', :'sede', (:'dia'::timestamp AT TIME ZONE 'America/Lima'), (:'dia'::timestamp AT TIME ZONE 'America/Lima') + interval '1 day', NULL);
RESET plan_cache_mode;

\echo ==Q4:E06==
PREPARE q4(timestamptz) AS SELECT id FROM apartado WHERE estado = 'activo' AND vence_en <= $1
  ORDER BY vence_en LIMIT 200 FOR UPDATE SKIP LOCKED;
\echo --personalizado--
EXPLAIN (ANALYZE, BUFFERS) EXECUTE q4(:'ahora');
SET plan_cache_mode = force_generic_plan;
\echo --generico--
EXPLAIN (ANALYZE, BUFFERS) EXECUTE q4(:'ahora');
RESET plan_cache_mode;

\echo ==Q4:codigo==
\echo -- inventario/repositorio.py::vencidos (sin bloqueo; cada apartado se bloquea despues, uno por uno)
PREPARE q4c(timestamptz, int) AS SELECT id FROM apartado WHERE estado = 'activo' AND vence_en <= $1
  ORDER BY vence_en LIMIT $2;
\echo --personalizado--
EXPLAIN (ANALYZE, BUFFERS) EXECUTE q4c(:'ahora', 200);
SET plan_cache_mode = force_generic_plan;
\echo --generico--
EXPLAIN (ANALYZE, BUFFERS) EXECUTE q4c(:'ahora', 200);
RESET plan_cache_mode;

\echo ==Q5:E06==
\echo -- igual en entradas/repositorio.py::obtener(bloquear=True)
PREPARE q5(uuid) AS SELECT id, compra_id, compra_item_id, cortesia_id, funcion_id, asiento_id,
  asiento_etiqueta, cuenta_id, tipo_entrada, es_cortesia, precio_centimos, estado, requiere_documento,
  entrada_origen_id, motivo_anulacion, fuera, kid, emitida_en, usada_en, anulada_en
  FROM entrada WHERE id = $1 FOR UPDATE;
\echo --personalizado--
EXPLAIN (ANALYZE, BUFFERS) EXECUTE q5(:'entrada');
SET plan_cache_mode = force_generic_plan;
\echo --generico--
EXPLAIN (ANALYZE, BUFFERS) EXECUTE q5(:'entrada');
RESET plan_cache_mode;

\echo ==Q6:E06==
PREPARE q6(timestamptz) AS SELECT id, tipo, agregado_id, datos FROM outbox_evento
  WHERE procesado_en IS NULL AND disponible_en <= $1 ORDER BY disponible_en LIMIT 50 FOR UPDATE SKIP LOCKED;
\echo --personalizado--
EXPLAIN (ANALYZE, BUFFERS) EXECUTE q6(:'ahora');
SET plan_cache_mode = force_generic_plan;
\echo --generico--
EXPLAIN (ANALYZE, BUFFERS) EXECUTE q6(:'ahora');
RESET plan_cache_mode;

\echo ==Q6:codigo==
\echo -- plataforma/outbox.py::ciclo (ids sin bloqueo; cada evento se bloquea al entregarlo)
PREPARE q6c(timestamptz, int, int) AS SELECT id FROM outbox_evento
  WHERE procesado_en IS NULL AND disponible_en <= $1 AND intentos < $2 ORDER BY disponible_en LIMIT $3;
\echo --personalizado--
EXPLAIN (ANALYZE, BUFFERS) EXECUTE q6c(:'ahora', 10, 100);
SET plan_cache_mode = force_generic_plan;
\echo --generico--
EXPLAIN (ANALYZE, BUFFERS) EXECUTE q6c(:'ahora', 10, 100);
RESET plan_cache_mode;

\echo ==Q7:E06==
PREPARE q7(text) AS SELECT id, titulo FROM pelicula WHERE titulo_busqueda % $1
  ORDER BY similarity(titulo_busqueda, $1) DESC LIMIT 10;
\echo --personalizado--
EXPLAIN (ANALYZE, BUFFERS) EXECUTE q7('andez');
SET plan_cache_mode = force_generic_plan;
\echo --generico--
EXPLAIN (ANALYZE, BUFFERS) EXECUTE q7('andez');
RESET plan_cache_mode;
\echo --personalizado, con el recorrido secuencial apagado (para ver que el indice sirve)--
SET enable_seqscan = off;
EXPLAIN (ANALYZE, BUFFERS) EXECUTE q7('andez');
RESET enable_seqscan;

\echo ==Q7:codigo==
\echo -- cartelera/repositorio.py::peliculas con q (umbral UMBRAL_SIMILITUD)
PREPARE q7c(text, real) AS SELECT p.id, p.titulo,
  GREATEST(similarity(p.titulo_busqueda, $1), word_similarity($1, p.titulo_busqueda)) AS puntaje
  FROM pelicula p WHERE p.activa
   AND GREATEST(similarity(p.titulo_busqueda, $1), word_similarity($1, p.titulo_busqueda)) >= $2
  ORDER BY puntaje DESC, p.titulo;
\echo --personalizado--
EXPLAIN (ANALYZE, BUFFERS) EXECUTE q7c('andez', 0.3);
\echo ==FIN==
ROLLBACK;
SQL

COMMIT_ID="$(git rev-parse --short HEAD)"
FECHA="$(date +%F)"
VERSION="$(docker compose exec -T db sh -c 'psql -U "$POSTGRES_USER" -d kuntur -X -A -t -c "SHOW server_version"')"

python3 - "$crudo" "$SALIDA" "$COMMIT_ID" "$FECHA" "$VERSION" <<'PY'
import re, sys
from pathlib import Path

crudo, salida, commit, fecha, version = sys.argv[1:]
texto = Path(crudo).read_text()
partes = re.split(r"^==(.+?)==$", texto, flags=re.M)
bloques = dict(zip(partes[1::2], (p.strip("\n") for p in partes[2::2])))
NOMBRES = {"Q1": "mapa", "Q2": "apartar", "Q3": "cartelera", "Q4": "apartados-vencidos",
           "Q5": "validar", "Q6": "bandeja-de-salida", "Q7": "busqueda"}
INDICE = {"Q1": "asiento_funcion_pkey", "Q2": "asiento_funcion_pkey", "Q3": "funcion_cartelera_idx",
          "Q4": "apartado_vence_idx", "Q5": "entrada_pkey", "Q6": "outbox_pendiente_idx",
          "Q7": "pelicula_titulo_trgm"}
encabezado_comun = (
    f"Escenario: `carga` (V03 §3.7), reiniciado por la API de apoyo, mas el volumen de una prueba de\n"
    f"carga sostenida sembrado en una transaccion que se deshace (guiones/planes_consultas.sh).\n"
    f"Fecha: {fecha}. Commit: {commit}. PostgreSQL {version}.\n\n"
    f"Volumen al medir:\n{bloques['VOLUMEN']}\n\nParametros:\n{bloques['PARAMETROS']}\n"
)
resumen = []
for q, nombre in NOMBRES.items():
    formas = [k for k in bloques if k.startswith(q + ":")]
    cuerpo = []
    for k in formas:
        cuerpo.append(f"\n===== {q}, forma {k.split(':')[1]} =====\n{bloques[k]}\n")
        for tipo, plan in re.findall(r"^--(personalizado|generico)[^\n]*--\n(.*?)(?=^--|\Z)", bloques[k], flags=re.M | re.S):
            t = re.search(r"Execution Time: ([\d.]+) ms", plan)
            usa = INDICE[q] in plan
            resumen.append(f"| {q} | {k.split(':')[1]} | {tipo} | {t.group(1) if t else '?'} ms | "
                           f"{'si' if usa else 'NO'} |")
    archivo = Path(salida) / f"{q.lower()}-{nombre}.txt"
    archivo.write_text(
        f"{q} ({nombre}), E06 §13. Indice esperado: {INDICE[q]}. Meta: < 50 ms.\n" + encabezado_comun + "".join(cuerpo)
    )
    print(archivo)
print("\n| Consulta | Forma | Plan | Execution Time | Usa el indice de E06 §13 |\n|---|---|---|---|---|")
print("\n".join(resumen))
PY
