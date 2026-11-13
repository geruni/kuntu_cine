#!/bin/sh
# Punto de entrada del contenedor segun KC_PROCESO (E02 §12).
set -eu
case "${KC_PROCESO:-api}" in
  api)
    # 2 procesos Uvicorn por contenedor (E03 §9).
    exec uvicorn --factory kuntur.principal:crear_app --host 0.0.0.0 --port 8000 \
      --workers 2 --loop uvloop --http httptools --proxy-headers --forwarded-allow-ips='*' \
      --no-access-log
    ;;
  worker)
    exec python -m kuntur.worker
    ;;
  *)
    # todo (api y worker en un proceso, nube gratuita) llega con T-055.
    echo "KC_PROCESO=${KC_PROCESO} aun no implementado" >&2
    exit 64
    ;;
esac
