#!/usr/bin/env bash
# Respaldo base de PostgreSQL con pg_basebackup en /respaldos/base (E11 §7).
#
#   infra/postgres/respaldar.sh            desde la PC: toma un respaldo base ahora (entra a `db`)
#   respaldar.sh --una-vez                 dentro de `db`: lo mismo
#   respaldar.sh --bucle                   dentro de `db` (lo lanza entrada.sh): uno al arrancar si no
#                                          hay ninguno, y despues uno diario a las 03:00 America/Lima
#
# Cada respaldo es una carpeta `base-AAAAMMDDTHHMMSSZ` (UTC, hora en que TERMINO). Se nombra por el fin
# y no por el inicio porque restaurar.sh necesita saber desde que instante es valido: recuperar a un
# instante anterior al fin del respaldo no es posible. Se escribe en `.parcial-*` y se renombra al
# terminar, asi que repetir la orden o cortarla a mitad nunca deja un respaldo a medias que parezca bueno.
set -euo pipefail

BASE=/respaldos/base
WAL=/respaldos/wal
CONSERVAR=${KC_RESPALDOS_CONSERVAR:-3}   # respaldos base que se guardan (cada uno trae su propio WAL)
HORA_UTC=${KC_RESPALDO_HORA_UTC:-08}     # 03:00 en Lima (UTC-5, sin horario de verano)

registrar() { echo "[respaldar $(date -u +%FT%TZ)] $*"; }

desde_la_pc() {
  cd "$(dirname "${BASH_SOURCE[0]}")/../.."
  exec docker compose exec -T -u postgres db bash /infra/postgres/respaldar.sh --una-vez
}

hay_respaldo() { compgen -G "$BASE/base-*" > /dev/null; }

esperar_servidor() {
  # Por TCP y no por el socket: durante la primera inicializacion el servidor temporal escucha solo
  # en el socket, y respaldar entonces dejaria un respaldo de una base a medio crear.
  until pg_isready -q -h 127.0.0.1 -U kuntur -d kuntur; do sleep 2; done
}

tomar() {
  # Un `.parcial` viejo es de un respaldo cortado: no sirve y estorba.
  rm -rf "$BASE"/.parcial-*
  local parcial="$BASE/.parcial-$$"
  registrar "iniciando pg_basebackup"
  # -X stream: el WAL que el respaldo necesita viaja dentro de el, asi no depende del archivo.
  # -c fast: el punto de control inmediato evita esperar hasta 5 min por el respaldo.
  pg_basebackup -h 127.0.0.1 -U kuntur -D "$parcial" -Fp -X stream -c fast
  local final="$BASE/base-$(date -u +%Y%m%dT%H%M%SZ)"
  mv "$parcial" "$final"
  registrar "listo: $final ($(du -sh "$final" | cut -f1))"
  podar
}

podar() {
  local todos
  mapfile -t todos < <(ls -d "$BASE"/base-* 2>/dev/null | sort)
  local sobran=$(( ${#todos[@]} - CONSERVAR ))
  (( sobran > 0 )) || return 0
  for ((i = 0; i < sobran; i++)); do rm -rf "${todos[i]}"; registrar "borrado el respaldo viejo ${todos[i]}"; done
  # El WAL anterior al respaldo mas viejo que queda ya no sirve para ninguno.
  local mas_viejo="${todos[sobran]}"
  local inicio
  inicio=$(sed -n 's/^START WAL LOCATION: .*(file \(.*\))$/\1/p' "$mas_viejo/backup_label")
  [[ -n $inicio ]] && pg_archivecleanup -x .gz "$WAL" "$inicio" && registrar "WAL anterior a $inicio borrado"
}

segundos_hasta_la_hora() {
  local ahora objetivo
  ahora=$(date -u +%s)
  objetivo=$(date -u -d "$(date -u +%F) $HORA_UTC:00:00" +%s)
  (( objetivo > ahora )) || objetivo=$(( objetivo + 86400 ))
  echo $(( objetivo - ahora ))
}

case "${1:-}" in
  "")        desde_la_pc ;;
  --una-vez) tomar ;;
  --bucle)
    esperar_servidor
    hay_respaldo || tomar
    while true; do
      sleep "$(segundos_hasta_la_hora)"
      # Si falla uno, se registra y se reintenta mañana: un fallo no debe tumbar el bucle.
      tomar || registrar "FALLO el respaldo base"
    done ;;
  *) echo "uso: respaldar.sh [--una-vez|--bucle]" >&2; exit 2 ;;
esac
