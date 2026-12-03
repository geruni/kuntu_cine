#!/usr/bin/env bash
# archive_command de PostgreSQL: copia un segmento de WAL al volumen `respaldos`.
# Uso: archivar.sh <ruta-del-segmento> <nombre>
# Reglas de PostgreSQL: salir con 0 solo si el archivo quedo a salvo, y no pisar uno que ya existe
# (un segmento distinto con el mismo nombre seria corrupcion: se prefiere fallar y que se note en
# pg_stat_archiver). Se comprime porque los segmentos que fuerza archive_timeout casi no tienen datos.
set -euo pipefail
origen=$1 nombre=$2
destino=/respaldos/wal/$nombre.gz
if [[ -e $destino ]]; then
  # Reintento tras un fallo anterior: es valido solo si el contenido es identico.
  gzip -dc "$destino" | cmp -s - "$origen" && exit 0
  echo "archivar: $destino ya existe y es distinto" >&2
  exit 1
fi
# Se escribe en un nombre temporal y se renombra: nunca queda un .gz a medias que parezca valido.
gzip -c "$origen" > "$destino.tmp"
mv "$destino.tmp" "$destino"
