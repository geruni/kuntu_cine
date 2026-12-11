#!/usr/bin/env bash
# Genera las llaves PROPIAS de Kuntur para `demo` (T-055). Las escribe en un archivo FUERA del
# repositorio, con permiso 600, para que las copie la persona a cargo a los paneles de Render y de
# GitHub. No las imprime y ninguna herramienta ni IA debe leer ese archivo. No reutiliza el .env.
set -euo pipefail
destino="${KC_LLAVES_DEMO:-$HOME/.config/kuntur-demo/llaves.env}"
if [[ -e "$destino" ]]; then
  echo "Ya existe $destino; no se pisa (borrarlo regenera TODAS las llaves y invalida los datos de la demo)." >&2
  exit 1
fi
mkdir -p "$(dirname "$destino")"
umask 077
b64() { openssl rand -base64 32; }
hex() { openssl rand -hex 24; }
{
  echo "# Llaves de demo. NO subir a git. Cada linea: NOMBRE=valor"
  echo "KC_CLAVE_DATOS=$(b64)"
  echo "KC_CLAVE_INDICE=$(b64)"
  echo "KC_CLAVE_SESION=$(b64)"
  echo "KC_PASARELA_CLAVE_SECRETA=$(hex)"
  echo "KC_PASARELA_CLAVE_PUBLICA=$(hex)"
  echo "KC_PASARELA_SECRETO_WEBHOOK=$(hex)"
  echo "KC_COMPROBANTES_TOKEN=$(hex)"
  echo "# Clave nueva del rol kuntur_app de la base (va dentro de KC_BD_URL)"
  echo "CLAVE_KUNTUR_APP=$(hex)"
} > "$destino"
echo "Llaves escritas en $destino (permiso 600). Abrelo en un editor y copia cada valor a su panel."
