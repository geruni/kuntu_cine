#!/usr/bin/env bash
# CPU y memoria por contenedor cada ~1 s, en CSV, hasta que se corte (Ctrl+C o kill). T-053.
#
#   guiones/muestrear_cpu.sh docs/evidencias/carga/<carpeta>/cpu.csv &
#   ...prueba...
#   kill %1
#
# Incluye el contenedor de k6 (kc-k6-*) del envoltorio guiones/k6/k6: A04 §3.4 y §7 piden mirar
# la CPU del generador, porque si esta al 100 % se mide al generador y no al sistema.
# `CPUPerc` de docker es relativo a un nucleo (12 hilos = 1200 %).
set -euo pipefail
SALIDA="${1:?uso: $0 <archivo.csv>}"
mkdir -p "$(dirname "$SALIDA")"
echo "instante,contenedor,cpu_pct,memoria" > "$SALIDA"
while true; do
  t="$(date -u +%H:%M:%S)"
  docker stats --no-stream --format '{{.Name}},{{.CPUPerc}},{{.MemUsage}}' 2>/dev/null \
    | sed -e "s/^/$t,/" -e 's/%//' -e 's| / [^,]*$||' >> "$SALIDA" || true
done
