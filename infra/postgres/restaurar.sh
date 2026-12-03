#!/usr/bin/env bash
# Restaura PostgreSQL a un instante: el ultimo respaldo base anterior a <t> y el WAL hasta <t> (E11 §7).
#
#   infra/postgres/restaurar.sh --hasta "2026-12-03T15:30:00-05:00"
#
# Antes: `db` parada y su volumen `datos` destruido o vacio:
#   docker compose rm -sf db && docker volume rm kuntur_datos
# (`stop` no basta: el contenedor parado sigue usando el volumen y Docker no deja borrarlo.)
#
# Lo hace con los volumenes de compose (`docker compose run`), sin `docker run -v`. Redis no se
# restaura: guarda solo estado reconstruible (E06 §14).
# Las migraciones NO se aplican: el esquema vuelve dentro del respaldo (tabla alembic_version).
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/../.."
PGDATA=/var/lib/postgresql/data
BASE=/respaldos/base

# ---------------------------------------------------------------- dentro del contenedor (root)
dentro() {
  local t_utc=$1 t_nombre=$2
  [[ -z $(ls -A "$PGDATA" 2>/dev/null) ]] \
    || { echo "ERROR: el volumen de datos no esta vacio; restaurar no sobrescribe datos vivos." >&2; exit 3; }
  local elegido="" b
  # El nombre lleva la hora de FIN del respaldo: ordenar por nombre es ordenar en el tiempo.
  for b in $(ls -d "$BASE"/base-* 2>/dev/null | sort); do
    [[ ${b##*/base-} < $t_nombre ]] && elegido=$b
  done
  if [[ -z $elegido ]]; then
    echo "ERROR: no hay un respaldo base anterior a $t_utc UTC. Disponibles:" >&2
    ls "$BASE" 2>/dev/null | sed 's/^/  /' >&2 || true
    exit 4
  fi
  echo "Respaldo base elegido: ${elegido##*/}"
  echo "Recuperando hasta:     $t_utc UTC"

  cp -a "$elegido/." "$PGDATA/"
  chown -R postgres:postgres "$PGDATA"
  chmod 700 "$PGDATA"
  touch "$PGDATA/recovery.signal"
  cat >> "$PGDATA/postgresql.auto.conf" <<CONF
restore_command = 'bash /infra/postgres/traer_wal.sh %f %p'
recovery_target_time = '$t_utc+00'
recovery_target_action = 'promote'
CONF
  chown postgres:postgres "$PGDATA/postgresql.auto.conf"

  local registro=/tmp/recuperacion.log
  # archive_mode=off: este servidor temporal no debe archivar nada; el definitivo archivara en la linea
  # de tiempo nueva. listen_addresses vacio: nadie se conecta mientras se recupera.
  gosu postgres pg_ctl -D "$PGDATA" -l "$registro" -o "-c config_file=/infra/postgres/postgresql.conf -c archive_mode=off -c listen_addresses=''" start -w || true
  local intentos=0
  while true; do
    if ! gosu postgres pg_ctl -D "$PGDATA" status > /dev/null; then
      echo "ERROR: PostgreSQL se detuvo durante la recuperacion. Lo mas probable: el WAL archivado no llega a $t_utc UTC" >&2
      echo "(el archivo avanza cada archive_timeout = 5 min). Elija un instante anterior. Registro:" >&2
      tail -n 15 "$registro" >&2
      gosu postgres pg_ctl -D "$PGDATA" -m immediate stop > /dev/null 2>&1 || true
      rm -rf "${PGDATA:?}"/* "$PGDATA"/.[!.]* 2>/dev/null || true
      echo "Volumen de datos vaciado otra vez; puede reintentar." >&2
      exit 5
    fi
    if [[ $(gosu postgres psql -h /var/run/postgresql -U kuntur -d kuntur -Atc "select pg_is_in_recovery()" 2>/dev/null) == f ]]; then break; fi
    (( ++intentos < 1800 )) || { echo "ERROR: la recuperacion no termino en 1 h" >&2; exit 6; }
    sleep 2
  done
  echo "--- registro de la recuperacion ---"
  grep -E "restored log file|recovery stopping|redo done|selected new timeline|archive recovery complete|ready to accept" "$registro" | tail -n 12 || true
  # Que no queden los ajustes de recuperacion: ya cumplieron y no deben sobrevivir al reinicio.
  gosu postgres pg_ctl -D "$PGDATA" -m fast -w stop
  sed -i '/^restore_command\|^recovery_target_/d' "$PGDATA/postgresql.auto.conf"
  echo "Datos restaurados."
}

if [[ ${1:-} == --dentro ]]; then dentro "$2" "$3"; exit 0; fi

# ---------------------------------------------------------------- en la PC
[[ ${1:-} == --hasta && -n ${2:-} ]] || { echo 'uso: restaurar.sh --hasta "<instante ISO 8601 con zona>"' >&2; exit 2; }
# Sin zona, `date` supondria la hora local: se exige para no restaurar a un instante equivocado.
[[ $2 =~ (Z|[+-][0-9]{2}:?[0-9]{2})$ ]] || { echo "ERROR: el instante debe llevar zona (Z o -05:00)" >&2; exit 2; }
t_utc=$(date -u -d "$2" '+%Y-%m-%d %H:%M:%S').$(date -u -d "$2" +%N | cut -c1-6)
t_nombre=$(date -u -d "$2" +%Y%m%dT%H%M%SZ)

INICIO=$(date +%s)
docker compose run --rm --no-deps -T --entrypoint bash db /infra/postgres/restaurar.sh --dentro "$t_utc" "$t_nombre"

echo "Levantando db..."
docker compose up -d --wait db
# Las API y el worker conservan conexiones de la base destruida: se reinician las que esten corriendo.
en_marcha=$(docker compose ps --status running --services | grep -E '^(api-1|api-2|worker)$' || true)
# shellcheck disable=SC2086
[[ -z $en_marcha ]] || docker compose restart $en_marcha
echo "Listo en $(( $(date +%s) - INICIO )) s."
