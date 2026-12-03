#!/usr/bin/env bash
# Prueba 4.3 (V01) con la observabilidad ENCENDIDA (T-053). Repite los pasos de
# pruebas/carga/mismo_asiento.sh (de la verificadora, que no se edita) pero levanta ademas
# docker-compose.carga-obs.yml y el perfil obs: aquel guion levanta solo el perfil de carga, que
# apaga la exportacion OTLP, y al correrlo recrearia `api` sin ella.
#
#   PATH="$PWD/guiones/k6:$PATH" guiones/mismo_asiento_obs.sh docs/evidencias/carga/<fecha>-mismo-asiento-obs
#
# Al terminar deja el perfil de carga SIN obs (como lo dejaria mismo_asiento.sh) y apaga el
# contenedor `observabilidad`.
set -euo pipefail

SALIDA="${1:?uso: $0 <carpeta de evidencia>}"
RAIZ="$(git rev-parse --show-toplevel)"
cd "$RAIZ"
mkdir -p "$SALIDA"
SALIDA="$(cd "$SALIDA" && pwd)"
URL="${KC_URL_PUBLICA:-https://localhost:8443}"
CLAVE="${KC_CLAVE_PRUEBA:-$(grep '^KC_CLAVE_PRUEBA=' .env | cut -d= -f2-)}"
command -v k6 >/dev/null || { echo "falta k6 (PATH=\"\$PWD/guiones/k6:\$PATH\")" >&2; exit 2; }
CARGA=(-f docker-compose.yml -f docker-compose.carga.yml)

apoyo() { curl -sk -X "$1" "$URL/api/prueba$2" -H "X-KC-Clave-Prueba: $CLAVE" -H 'Content-Type: application/json' ${3:+-d "$3"}; }

echo "== perfil de carga + obs"
docker compose "${CARGA[@]}" -f docker-compose.carga-obs.yml --profile obs up -d --wait
docker compose restart proxy
INICIO="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
{ echo "commit: $(git rev-parse HEAD)"; echo "inicio: $INICIO"; echo "obs: encendida (OTLP a observabilidad:4318)"
  docker compose exec -T api-1 printenv KC_OTEL_ENDPOINT | sed 's/^/api-1 KC_OTEL_ENDPOINT=/'; docker compose ps; } > "$SALIDA/configuracion.txt"
apoyo POST /reinicio '{"escenario":"base"}' > /dev/null

echo "== k6"
set +e
k6 run -e KC_URL_PUBLICA="$URL" -e KC_CLAVE_PRUEBA="$CLAVE" -e KC_SALIDA="$SALIDA" -e KC_CAOS=0 \
  pruebas/carga/k6/mismo_asiento.js 2>&1 | tee "$SALIDA/k6.txt"
K6=${PIPESTATUS[0]}
set -e

echo "== invariantes y cuadre"
apoyo GET /invariantes | tee "$SALIDA/invariantes.json"; echo
apoyo GET /cuadre-dinero | tee "$SALIDA/cuadre.json"; echo
make invariantes | tee "$SALIDA/make-invariantes.txt" || INV=1
docker compose logs --no-color --since "$INICIO" db > "$SALIDA/db.log" 2>&1 || true
INTERBLOQUEOS=$(grep -c "deadlock detected" "$SALIDA/db.log" || true)
echo "interbloqueos en el registro de db: $INTERBLOQUEOS" | tee -a "$SALIDA/resumen.txt"
echo "k6 salio con $K6 (0 = todos los umbrales cumplidos)" | tee -a "$SALIDA/resumen.txt"

echo "== vuelta al perfil de carga sin obs"
docker compose "${CARGA[@]}" up -d --wait
docker compose --profile obs stop observabilidad
[[ "$K6" == 0 && "$INTERBLOQUEOS" == 0 && -z "${INV:-}" ]]
