#!/usr/bin/env bash
# Prueba 4.1 de V01 (carga sostenida) en la configuracion "despues" (T-053): perfil
# docker-compose.carga.yml (2 replicas de api, micro-cache, limite por origen con
# X-KC-Origen-Simulado), escenario `carga` y el generador de pruebas/carga (de la verificadora).
#
#   guiones/carga_sostenida.sh docs/evidencias/carga/<fecha>-carga-sostenida-despues
#   OBS=1 guiones/carga_sostenida.sh docs/evidencias/carga/<fecha>-carga-sostenida-despues-obs
#   HUMO=1 guiones/carga_sostenida.sh <carpeta temporal>           # ~20 recorridos en 1 min
#
# Con OBS=1 suma docker-compose.carga-obs.yml y el perfil obs (exportacion OTLP al contenedor
# `observabilidad`). Al terminar deja el perfil de carga SIN obs y el contenedor `observabilidad`
# apagado. Lo que se registra al final es lo mismo que en la corrida "antes" (T-029).
set -euo pipefail

SALIDA="${1:?uso: $0 <carpeta de evidencia>}"
shift
RAIZ="$(git rev-parse --show-toplevel)"
cd "$RAIZ"
mkdir -p "$SALIDA"
SALIDA="$(cd "$SALIDA" && pwd)"
URL="${KC_URL_PUBLICA:-https://localhost:8443}"
SIM="${KC_URL_SIMULADOR:-http://localhost:9000}"
CLAVE="${KC_CLAVE_PRUEBA:-$(grep '^KC_CLAVE_PRUEBA=' .env | cut -d= -f2-)}"
CARGA=(-f docker-compose.yml -f docker-compose.carga.yml)
if [[ "${OBS:-0}" == 1 ]]; then PERFIL=("${CARGA[@]}" -f docker-compose.carga-obs.yml --profile obs); else PERFIL=("${CARGA[@]}"); fi

apoyo() { curl -sk -X "$1" "$URL/api/prueba$2" -H "X-KC-Clave-Prueba: $CLAVE" -H 'Content-Type: application/json' ${3:+-d "$3"}; }

echo "== perfil de carga (obs=${OBS:-0})"
if [[ "${OBS:-0}" != 1 ]]; then docker compose --profile obs stop observabilidad 2>/dev/null || true; fi
docker compose "${PERFIL[@]}" up -d --wait
docker compose restart proxy
sleep 3
INICIO="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
{ echo "commit: $(git rev-parse HEAD)"; echo "inicio: $INICIO"; echo "obs: ${OBS:-0}"
  echo "compose: ${PERFIL[*]}"
  docker compose exec -T api-1 printenv KC_OTEL_ENDPOINT | sed 's/^/api-1 KC_OTEL_ENDPOINT=/' || true
  docker compose exec -T api-1 sh -c 'cat /proc/1/cmdline | tr "\0" " "' | sed 's/^/api-1 cmd: /' || true
  echo; docker compose ps; } > "$SALIDA/configuracion.txt"
docker compose exec -T proxy cat /etc/nginx/nginx.conf > "$SALIDA/nginx.conf" 2>/dev/null || true

echo "== reinicio del escenario carga"
apoyo POST /reinicio '{"escenario":"carga"}' > "$SALIDA/reinicio.txt"; echo >> "$SALIDA/reinicio.txt"
# Tras el reinicio el worker trabaja varios segundos con varios nucleos (sesion A): se espera a que
# baje de 20 % en dos muestras seguidas para no medir ese trabajo como parte de la carga.
quietas=0
for _ in $(seq 1 60); do
  cpu=$(docker stats --no-stream --format '{{.CPUPerc}}' kuntur-worker-1 | tr -d '%')
  if awk -v c="$cpu" 'BEGIN{exit !(c < 20)}'; then quietas=$((quietas + 1)); else quietas=0; fi
  [[ $quietas -ge 2 ]] && break
  sleep 2
done
echo "worker en reposo (ultima CPU ${cpu} %)" | tee -a "$SALIDA/configuracion.txt"

# Variante de estres (V01 §4.6): `fila_max_activos` elevado SOLO para esta prueba. Se cambia despues
# del reinicio (que lo devuelve al de la semilla) y se devuelve a su valor al terminar, pase lo que pase.
if [[ -n "${FILA_MAX_ACTIVOS:-}" ]]; then
  FILA_ORIGINAL="$(cd pruebas && uv run python ../guiones/parametro_fila.py)"
  (cd pruebas && uv run python ../guiones/parametro_fila.py "$FILA_MAX_ACTIVOS") | tee -a "$SALIDA/configuracion.txt"
  devolver_fila() { (cd "$RAIZ/pruebas" && uv run python ../guiones/parametro_fila.py "$FILA_ORIGINAL") | tee -a "$SALIDA/configuracion.txt"; }
fi

echo "== generador"
EXTRA=()
[[ "${HUMO:-0}" == 1 ]] && EXTRA=(--humo)
guiones/muestrear_pg.sh "$SALIDA/pg_stat_activity.csv" 5 &
PG=$!
trap 'kill $PG 2>/dev/null || true; if declare -F devolver_fila >/dev/null; then devolver_fila || true; fi' EXIT
set +e
(cd pruebas/carga && uv run python -m generador --salida "$SALIDA" "${EXTRA[@]}" "$@") 2>&1 | tee "$SALIDA/generador.log"
GEN=${PIPESTATUS[0]}
set -e
kill $PG 2>/dev/null || true
if declare -F devolver_fila >/dev/null; then devolver_fila; unset -f devolver_fila; fi
FIN="$(date -u +%Y-%m-%dT%H:%M:%SZ)"

echo "== al terminar: invariantes, cuadre, outbox, simulador"
# El outbox puede tener eventos pendientes justo al terminar (correos, comprobantes): se espera
# hasta 2 min a que se vacie antes del cuadre.
for _ in $(seq 1 60); do
  ob=$(apoyo GET /outbox); [[ "$ob" == *'"pendientes":0'* ]] && break; sleep 2
done
echo "$ob" > "$SALIDA/outbox-al-terminar.json"
apoyo GET /invariantes > "$SALIDA/api-invariantes-al-terminar.json"
apoyo GET /cuadre-dinero > "$SALIDA/cuadre-al-terminar.json"
INV=0
make invariantes > "$SALIDA/invariantes-al-terminar.txt" 2>&1 || INV=1
"$RAIZ/guiones/resumen_al_terminar.sh" "$SALIDA" || true
python3 - "$SIM" > "$SALIDA/simulador-al-terminar.txt" <<'PY'
import collections, json, sys, urllib.request
base = sys.argv[1]
c = json.load(urllib.request.urlopen(f"{base}/control/cargos"))["items"]
r = json.load(urllib.request.urlopen(f"{base}/control/reembolsos"))["items"]
print("cargos en el simulador:", len(c), dict(collections.Counter(x.get("estado") for x in c)))
print("reembolsos en el simulador:", len(r), dict(collections.Counter(x.get("estado") for x in r)))
print("claves de idempotencia distintas:", len({x.get("clave_idempotencia") for x in c}))
PY
# Solo conteos: nunca se copian lineas del registro (pueden tener datos de la peticion).
{
  for s in api-1 api-2 worker; do
    echo "# $s: eventos de nivel error o warning ($INICIO a $FIN), por evento"
    docker compose logs --no-color --no-log-prefix --since "$INICIO" --until "$FIN" "$s" 2>/dev/null \
      | python3 -c '
import collections, json, sys
n = collections.Counter()
for l in sys.stdin:
    try: d = json.loads(l)
    except ValueError: continue
    if d.get("level") in ("error", "warning", "critical"):
        n[(d.get("level"), d.get("event"), d.get("tipo", ""))] += 1
for k, v in n.most_common(20): print(f"{v:8d}", *k)
' || true
  done
  echo "# db: deadlock detected"
  docker compose logs --no-color --since "$INICIO" db 2>/dev/null | grep -c "deadlock detected" || true
} > "$SALIDA/registro-errores.txt"

echo "inicio $INICIO fin $FIN; generador salio con $GEN; make invariantes salio con $INV" | tee -a "$SALIDA/configuracion.txt"
cat "$SALIDA/cuadre-al-terminar.json"; echo; tail -3 "$SALIDA/invariantes-al-terminar.txt"

if [[ "${OBS:-0}" == 1 ]]; then
  echo "== vuelta al perfil de carga sin obs"
  docker compose "${CARGA[@]}" up -d --wait
  docker compose --profile obs stop observabilidad
fi
[[ "$INV" == 0 ]]
