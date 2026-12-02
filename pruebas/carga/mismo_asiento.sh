#!/usr/bin/env bash
# Prueba 4.3 de V01 (CA-RNF-FIA-01-1) con k6, de punta a punta:
#   1. levanta el perfil de carga (docker-compose.carga.yml: 2 replicas, limite por origen con
#      X-KC-Origen-Simulado) y reinicia el escenario `base` (`fn_normal` vacia);
#   2. corre k6/mismo_asiento.js (1 000 VU, 20 rondas + 3 de la variante);
#   3. revisa INV-01, INV-03 e INV-11 (y el resto), el cuadre y que el registro de PostgreSQL no
#      tenga "deadlock detected"; guarda todo en la carpeta de evidencia.
#
# Uso (desde la raiz del repositorio):
#   pruebas/carga/mismo_asiento.sh docs/evidencias/carga/<fecha>-mismo-asiento
#   CAOS=1 pruebas/carga/mismo_asiento.sh docs/evidencias/carga/<fecha>-mismo-asiento-caos   # V01 §5
#
# Necesita k6 (`sudo pacman -S k6`). No corre en `make probar-aceptacion`.
set -euo pipefail

SALIDA="${1:?uso: $0 <carpeta de evidencia>}"
RAIZ="$(git rev-parse --show-toplevel)"
cd "$RAIZ"
mkdir -p "$SALIDA"
SALIDA="$(cd "$SALIDA" && pwd)"
URL="${KC_URL_PUBLICA:-https://localhost:8443}"
CLAVE="${KC_CLAVE_PRUEBA:-$(grep '^KC_CLAVE_PRUEBA=' .env | cut -d= -f2-)}"
command -v k6 >/dev/null || { echo "falta k6: sudo pacman -S k6" >&2; exit 2; }

apoyo() { curl -sk -X "$1" "$URL/api/prueba$2" -H "X-KC-Clave-Prueba: $CLAVE" -H 'Content-Type: application/json' ${3:+-d "$3"}; }

echo "== perfil de carga"
docker compose -f docker-compose.yml -f docker-compose.carga.yml up -d --wait
docker compose restart proxy
INICIO="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
{ echo "commit: $(git rev-parse HEAD)"; echo "inicio: $INICIO"; echo "caos: ${CAOS:-0}"; docker compose ps; } > "$SALIDA/configuracion.txt"
apoyo POST /reinicio '{"escenario":"base"}' > /dev/null

if [[ "${CAOS:-0}" == "1" ]]; then
  # Ronda 5 (la barrera es t0 + 5 x 8 s; t0 = fin del setup + 15 s): matar api-1 en ese instante.
  ( sleep "${CAOS_ESPERA_S:-75}"; echo "== caos: kill api-1 $(date -u +%T)" | tee -a "$SALIDA/acciones.txt"
    docker compose kill api-1; sleep 20; docker compose start api-1
    echo "== caos: start api-1 $(date -u +%T)" | tee -a "$SALIDA/acciones.txt" ) &
fi

echo "== k6"
set +e
k6 run -e KC_URL_PUBLICA="$URL" -e KC_CLAVE_PRUEBA="$CLAVE" -e KC_SALIDA="$SALIDA" -e KC_CAOS="${CAOS:-0}" \
  pruebas/carga/k6/mismo_asiento.js 2>&1 | tee "$SALIDA/k6.txt"
K6=${PIPESTATUS[0]}
set -e
wait || true

echo "== invariantes y cuadre"
apoyo GET /invariantes | tee "$SALIDA/invariantes.json"; echo
apoyo GET /cuadre-dinero | tee "$SALIDA/cuadre.json"; echo
make invariantes | tee "$SALIDA/make-invariantes.txt" || INV=1
docker compose logs --no-color --since "$INICIO" db > "$SALIDA/db.log" 2>&1 || true
INTERBLOQUEOS=$(grep -c "deadlock detected" "$SALIDA/db.log" || true)
echo "interbloqueos en el registro de db: $INTERBLOQUEOS" | tee -a "$SALIDA/resumen.txt"
python3 - "$SALIDA" <<'EOF' | tee -a "$SALIDA/resumen.txt"
import json, sys
inv = json.load(open(f"{sys.argv[1]}/invariantes.json"))
malas = [v["id"] for v in inv.get("violaciones", []) if v.get("id") in ("INV-01", "INV-03", "INV-11")]
print("INV-01, INV-03, INV-11:", "sin filas" if not malas else f"VIOLADAS {malas}")
EOF
echo "k6 salio con $K6 (0 = todos los umbrales cumplidos)" | tee -a "$SALIDA/resumen.txt"
[[ "$K6" == 0 && "$INTERBLOQUEOS" == 0 && -z "${INV:-}" ]]
