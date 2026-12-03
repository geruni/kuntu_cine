#!/usr/bin/env bash
# Al terminar una prueba de carga que no lo hace sola (4.2, 4.6): invariantes (API y make),
# cuadre de dinero y bandeja de salida, en la carpeta de evidencia. T-053.
#
#   guiones/cierre_prueba.sh docs/evidencias/carga/<carpeta>
set -uo pipefail
SALIDA="${1:?uso: $0 <carpeta>}"
RAIZ="$(git rev-parse --show-toplevel)"
cd "$RAIZ"
URL="${KC_URL_PUBLICA:-https://localhost:8443}"
CLAVE="${KC_CLAVE_PRUEBA:-$(grep '^KC_CLAVE_PRUEBA=' .env | cut -d= -f2-)}"
apoyo() { curl -sk "$URL/api/prueba$1" -H "X-KC-Clave-Prueba: $CLAVE"; }
# La bandeja puede tardar en vaciarse tras la carga: hasta 2 min (como carga_sostenida.sh).
for _ in $(seq 60); do
  ob=$(apoyo /outbox); [[ "$ob" == *'"pendientes":0'* ]] && break; sleep 2
done
echo "$ob" > "$SALIDA/outbox-al-terminar.json"
apoyo /invariantes > "$SALIDA/api-invariantes-al-terminar.json"
apoyo /cuadre-dinero > "$SALIDA/cuadre-al-terminar.json"
make invariantes > "$SALIDA/invariantes-al-terminar.txt" 2>&1
echo "outbox: $ob"
echo "make invariantes: $(grep -c '^ok' "$SALIDA/invariantes-al-terminar.txt") ok, $(grep -vc '^ok' "$SALIDA/invariantes-al-terminar.txt") otras lineas"
echo "cuadre: $(cat "$SALIDA/cuadre-al-terminar.json")"
