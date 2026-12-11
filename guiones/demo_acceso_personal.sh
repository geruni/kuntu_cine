#!/usr/bin/env bash
# Crea una cuenta de personal en `demo` con credenciales que ves una sola vez (T-055).
#   guiones/demo_acceso_personal.sh gerencia_comercial
#   guiones/demo_acceso_personal.sh supervisor_sede LOL
# Usa las llaves de ~/.config/kuntur-demo/llaves.env (las mismas que cargaste en Render) y pide el
# host de Neon con -pooler. Nada se guarda: el guion no escribe archivos ni muestra las llaves.
set -euo pipefail
cd "$(dirname "$0")/.."
LLAVES="${KC_LLAVES_DEMO:-$HOME/.config/kuntur-demo/llaves.env}"
[[ -r "$LLAVES" ]] || { echo "No encuentro $LLAVES" >&2; exit 1; }

set -a
# shellcheck disable=SC1090
source "$LLAVES"
set +a
: "${CLAVE_KUNTUR_APP:?falta CLAVE_KUNTUR_APP en llaves.env}"

read -rp "Host de Neon con -pooler (solo el host, ej. ep-xxx-pooler.c-N.us-east-1.aws.neon.tech): " HOST
[[ "$HOST" == *-pooler.* && "$HOST" != *"<"* && "$HOST" != */* ]] || {
  echo "El host debe contener -pooler antes del primer punto, sin < > ni /." >&2
  exit 1
}

export KC_ENTORNO=demo
export KC_BD_URL="postgresql+asyncpg://kuntur_app:${CLAVE_KUNTUR_APP}@${HOST}/neondb?sslmode=require"
cd servidor
exec uv run python -m semilla.acceso_demo "$@"
