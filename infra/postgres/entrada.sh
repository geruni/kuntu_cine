#!/usr/bin/env bash
# Entrada del contenedor `db`: prepara el volumen `respaldos`, programa el respaldo base y arranca
# PostgreSQL con la entrada oficial de la imagen.
# Por que aqui y no en un servicio aparte o en un trabajo del `worker`: pg_basebackup por la red
# exige abrir pg_hba a la replicacion, y E02 no tiene un nombre de trabajo para el respaldo. Dentro de
# `db` se conecta por el socket local, sin claves ni nombres nuevos.
set -euo pipefail

# El volumen nuevo es de root; el archivado corre como `postgres`.
mkdir -p /respaldos/wal /respaldos/base
chown postgres:postgres /respaldos /respaldos/wal /respaldos/base

# El bucle espera a que el servidor este listo; si `db` se reinicia, vuelve a lanzarse aqui.
# gosu: el respaldo debe ser de `postgres` para poder leer y escribir sin permisos de mas.
if [[ ${KC_RESPALDO_AUTOMATICO:-1} == 1 ]]; then
  gosu postgres bash /infra/postgres/respaldar.sh --bucle >> /respaldos/respaldar.log 2>&1 &
fi

exec docker-entrypoint.sh "$@"
