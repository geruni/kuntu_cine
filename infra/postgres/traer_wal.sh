#!/usr/bin/env bash
# restore_command: devuelve un segmento de WAL archivado. Uso: traer_wal.sh <nombre> <ruta-destino>
# Si no existe, sale con error: asi PostgreSQL sabe que llego al final del archivo.
set -euo pipefail
origen=/respaldos/wal/$1.gz
[[ -f $origen ]] || exit 1
gzip -dc "$origen" > "$2"
