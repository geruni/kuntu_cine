#!/usr/bin/env bash
# Corre una prueba de carga con el muestreo de CPU de T-053 alrededor (T-053, sesion C).
#
#   WEB_CONCURRENCY=3 guiones/con_muestreo.sh <carpeta> <comando> [args...]
#
# Mientras corre <comando>: CPU por contenedor (cpu.csv), CPU de la maquina entera
# (cpu_maquina.csv) y pg_stat_activity (pg_stat_activity.csv, solo conteos). Al terminar escribe
# procesos.txt con los procesos Uvicorn por replica que de verdad corrian (WEB_CONCURRENCY y el
# numero de procesos hijos de api-1 y api-2) y el maximo y el p95 de la CPU de la maquina.
# Devuelve el codigo de salida de <comando>.
set -uo pipefail
SALIDA="${1:?uso: $0 <carpeta> <comando> [args...]}"
shift
RAIZ="$(git rev-parse --show-toplevel)"
mkdir -p "$SALIDA"
SALIDA="$(cd "$SALIDA" && pwd)"

"$RAIZ/guiones/muestrear_cpu.sh" "$SALIDA/cpu.csv" & M1=$!
"$RAIZ/guiones/muestrear_cpu_maquina.sh" "$SALIDA/cpu_maquina.csv" "${PASO_MAQUINA:-0.5}" & M2=$!
if [[ ! -e "$SALIDA/pg_stat_activity.csv" ]]; then
  "$RAIZ/guiones/muestrear_pg.sh" "$SALIDA/pg_stat_activity.csv" 5 & M3=$!
fi
trap 'kill ${M1:-} ${M2:-} ${M3:-} 2>/dev/null' EXIT

INICIO="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
"$@"
CODIGO=$?

kill ${M1:-} ${M2:-} ${M3:-} 2>/dev/null
{
  echo "WEB_CONCURRENCY (shell): ${WEB_CONCURRENCY:-sin definir (2)}"
  for r in api-1 api-2; do
    n=$(docker compose -f "$RAIZ/docker-compose.yml" exec -T "$r" sh -c \
      'for p in /proc/[0-9]*; do tr "\0" " " < "$p/cmdline" 2>/dev/null; echo; done' 2>/dev/null \
      | grep -c "spawn_main")
    w=$(docker compose -f "$RAIZ/docker-compose.yml" exec -T "$r" printenv WEB_CONCURRENCY 2>/dev/null || echo "?")
    echo "$r: WEB_CONCURRENCY=$w procesos_hijos=$n"
  done
  python3 - "$SALIDA/cpu_maquina.csv" <<'PY'
import csv, os, sys
if not os.path.exists(sys.argv[1]): sys.exit(0)
v = sorted(float(f["ocupada_pct"]) for f in csv.DictReader(open(sys.argv[1])))
if v:
    print(f"cpu_maquina: max {v[-1]:.1f} %, p95 {v[int(0.95 * (len(v) - 1))]:.1f} %, muestras {len(v)}")
PY
} | tee "$SALIDA/procesos.txt"
# Conteos por replica: estado HTTP de cada peticion (registro "peticion" de la API) y tipo de error
# del proxy. Solo conteos: nunca lineas del registro. Se guardan antes de que otra prueba recree
# los contenedores y se pierda el registro.
{
  for r in api-1 api-2; do
    echo "== $r (estado: cantidad)"
    docker compose -f "$RAIZ/docker-compose.yml" logs --no-color --since "$INICIO" "$r" 2>/dev/null \
      | grep '"event": "peticion"' | grep -o '"estado": [0-9]*' | sort | uniq -c | sed 's/"estado": //'
  done
  echo "== proxy (errores por tipo)"
  docker compose -f "$RAIZ/docker-compose.yml" logs --no-color --since "$INICIO" proxy 2>/dev/null \
    | grep -o '\[error\].*' | sed -E 's/^\[error\] [0-9#*]+ //; s/, client:.*//; s/[0-9]+\.[0-9.:]+/N/g' \
    | sort | uniq -c | sort -rn | head -20
} > "$SALIDA/estados.txt"
exit $CODIGO
