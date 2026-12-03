#!/usr/bin/env bash
# Agrega al resumen.md de una corrida el resultado de invariantes, cuadre y bandeja de salida que
# quedo en sus archivos *-al-terminar (V01 §12 pide ese resultado junto al resumen). T-053.
#
#   guiones/resumen_al_terminar.sh docs/evidencias/carga/<carpeta>
set -euo pipefail
D="${1:?uso: $0 <carpeta>}"
grep -q "^## Al terminar: invariantes y cuadre" "$D/resumen.md" 2>/dev/null && exit 0
{
  echo
  echo "## Al terminar: invariantes y cuadre"
  echo
  echo "- \`make invariantes\`: $(grep -c '^ok' "$D/invariantes-al-terminar.txt") sin filas, $(grep -vc '^ok' "$D/invariantes-al-terminar.txt") lineas que no son \`ok\` (\`invariantes-al-terminar.txt\`)."
  echo "- Invariantes por la API de apoyo: \`$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print({k: (len(v) if isinstance(v, list) else v) for k, v in d.items()})' "$D/api-invariantes-al-terminar.json")\`"
  echo "- Cuadre de dinero: \`$(cat "$D/cuadre-al-terminar.json")\`"
  echo "- Bandeja de salida: \`$(cat "$D/outbox-al-terminar.json")\`"
} >> "$D/resumen.md"
