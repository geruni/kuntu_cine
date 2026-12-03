#!/usr/bin/env bash
# Muestrea pg_stat_activity cada ~5 s (T-053): conexiones por estado y evento de espera, en CSV.
# Solo conteos: nunca el texto de las consultas (pueden llevar datos de la peticion).
#   guiones/muestrear_pg.sh <archivo.csv> [segundos]   (se corta con Ctrl+C o kill)
set -euo pipefail
SALIDA="${1:?uso: $0 <archivo.csv> [segundos]}"
CADA="${2:-5}"
echo "instante,estado,tipo_espera,evento_espera,conexiones,mas_antigua_ms" > "$SALIDA"
while true; do
  docker compose exec -T db psql -U kuntur -d kuntur -AtF, -c "
    SELECT to_char(clock_timestamp() AT TIME ZONE 'UTC','YYYY-MM-DD\"T\"HH24:MI:SS'),
           coalesce(state,''), coalesce(wait_event_type,''), coalesce(wait_event,''), count(*),
           coalesce(round(1000 * max(extract(epoch FROM clock_timestamp() - query_start)) FILTER (WHERE state = 'active')), 0)
    FROM pg_stat_activity WHERE datname = 'kuntur' AND pid <> pg_backend_pid()
    GROUP BY 2, 3, 4" >> "$SALIDA" 2>/dev/null || true
  sleep "$CADA"
done
