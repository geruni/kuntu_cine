#!/usr/bin/env bash
# Genera .env con llaves aleatorias y el certificado TLS local. Idempotente: no pisa lo existente.
set -euo pipefail
raiz="$(cd "$(dirname "$0")/.." && pwd)"
cd "$raiz"

aleatorio_b64() { openssl rand -base64 32; }
aleatorio_hex() { openssl rand -hex 24; }

if [[ -f .env ]]; then
  # Variables que llegaron despues de generar el .env (p. ej. KC_GRAFANA_CLAVE, T-052): se agregan
  # las que falten, con su valor aleatorio. Lo que ya esta no se toca.
  agregadas=0
  while IFS= read -r linea; do
    nombre="${linea%%=*}"
    if [[ "$linea" == *=__GENERAR__ ]] && ! grep -q "^${nombre}=" .env; then
      umask 077
      echo "${nombre}=$(aleatorio_hex)" >> .env
      agregadas=$((agregadas + 1))
    fi
  done < .env.ejemplo
  echo ".env ya existe; no se modifica (variables nuevas agregadas: ${agregadas})."
else
  umask 077
  clave_bd="$(aleatorio_hex)"
  while IFS= read -r linea; do
    case "$linea" in
      POSTGRES_PASSWORD=*) echo "POSTGRES_PASSWORD=${clave_bd}" ;;
      # Contrasena propia para kuntur_app: distinta de la del superusuario.
      KC_BD_URL=*) echo "${linea/__GENERAR__/$(aleatorio_hex)}" ;;
      KC_CLAVE_DATOS=*|KC_CLAVE_INDICE=*|KC_CLAVE_SESION=*) echo "${linea%%=*}=$(aleatorio_b64)" ;;
      *=__GENERAR__) echo "${linea%%=*}=$(aleatorio_hex)" ;;
      *) echo "$linea" ;;
    esac
  done < .env.ejemplo > .env
  echo ".env generado."
fi

certs=infra/nginx/certs
mkdir -p "$certs"
if [[ -f "$certs/local.pem" && -f "$certs/local-key.pem" ]]; then
  echo "Certificado local ya existe."
elif command -v mkcert >/dev/null 2>&1; then
  mkcert -cert-file "$certs/local.pem" -key-file "$certs/local-key.pem" localhost 127.0.0.1 ::1
else
  echo "mkcert no esta instalado: se usa un certificado autofirmado (el navegador avisara)."
  openssl req -x509 -newkey rsa:2048 -nodes -days 825 -subj "/CN=localhost" \
    -addext "subjectAltName=DNS:localhost,IP:127.0.0.1" \
    -keyout "$certs/local-key.pem" -out "$certs/local.pem" 2>/dev/null
fi
# El maestro de nginx corre como root en el contenedor: la llave puede quedar privada.
chmod 644 "$certs/local.pem"
chmod 600 "$certs/local-key.pem"
