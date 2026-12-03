#!/usr/bin/env bash
# CPU de TODA la maquina (no solo contenedores) cada N s, en CSV, hasta que se corte. T-053.
#
#   guiones/muestrear_cpu_maquina.sh docs/evidencias/carga/<carpeta>/cpu_maquina.csv [segundos] &
#
# La decision sobre las dudas 393 y 401 pide elegir el numero de procesos de la API "sin pasar el
# 80 % de CPU de la maquina": aqui cuentan tambien k6, el generador y el escritorio. `ocupada_pct`
# es 0-100 sobre todos los hilos (de /proc/stat; iowait cuenta como libre).
set -euo pipefail
SALIDA="${1:?uso: $0 <archivo.csv> [segundos]}"
PASO="${2:-2}"
mkdir -p "$(dirname "$SALIDA")"
echo "instante,ocupada_pct" > "$SALIDA"
leer() { awk '/^cpu /{libre=$5+$6; total=0; for(i=2;i<=NF;i++) total+=$i; print total, libre}' /proc/stat; }
read -r t0 l0 < <(leer)
while true; do
  sleep "$PASO"
  read -r t1 l1 < <(leer)
  awk -v t="$(date -u +%H:%M:%S.%3N)" -v dt=$((t1 - t0)) -v dl=$((l1 - l0)) \
    'BEGIN { printf "%s,%.1f\n", t, (dt > 0 ? 100 * (dt - dl) / dt : 0) }' >> "$SALIDA"
  t0=$t1; l0=$l1
done
