#!/usr/bin/env bash
# Crea una cuenta de personal en `demo` con credenciales que ves una sola vez (T-055).
#   guiones/demo_acceso_personal.sh gerencia_comercial
#   guiones/demo_acceso_personal.sh supervisor_sede LOL
# Cifra el TOTP con las llaves de ~/.config/kuntur-demo/llaves.env (las mismas que cargaste en Render)
# y se conecta con la cadena de Neon que tengas COPIADA en el portapapeles (Neon -> Connect). Usa el
# usuario propietario: asi no depende de la clave de `kuntur_app`. Nada se guarda ni se muestra.
set -euo pipefail
cd "$(dirname "$0")/.."
LLAVES="${KC_LLAVES_DEMO:-$HOME/.config/kuntur-demo/llaves.env}"
[[ -r "$LLAVES" ]] || { echo "No encuentro $LLAVES" >&2; exit 1; }

set -a
# shellcheck disable=SC1090
source "$LLAVES"
set +a

read -rp "En Neon -> Connect copia la cadena postgresql://... y pulsa Enter: "
URL="$(wl-paste | tr -d '\n\r ')"
[[ "$URL" == postgresql://* && "$URL" == *@*/* ]] || {
  echo "El portapapeles no tiene una cadena postgresql://usuario:clave@host/base (largo: ${#URL})." >&2
  exit 1
}
# asyncpg: otro esquema y solo sslmode (channel_binding no lo entiende).
URL="postgresql+asyncpg://${URL#postgresql://}"
URL="${URL%%\?*}?sslmode=require"

export KC_ENTORNO=demo
export KC_BD_URL="$URL"
cd servidor
exec uv run python -m semilla.acceso_demo "$@"
