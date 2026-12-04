#!/bin/sh
# Punto de entrada del contenedor segun KC_PROCESO (E02 §12).
set -eu
case "${KC_PROCESO:-api}" in
  api)
    # Procesos Uvicorn por contenedor: WEB_CONCURRENCY (la variable de Uvicorn), 2 si no se da
    # (E03 §9). La API la lee tambien para repartir las conexiones de la base (T-053).
    # `--timeout-keep-alive 65`: mayor que el `keepalive_timeout 60s` del upstream de nginx; con
    # los 5 s por omision uvicorn cerraba conexiones que nginx iba a reutilizar y algunos POST
    # terminaban en 502 (T-053).
    export WEB_CONCURRENCY="${WEB_CONCURRENCY:-2}"
    exec uvicorn --factory kuntur.principal:crear_app --host 0.0.0.0 --port 8000 \
      --workers "$WEB_CONCURRENCY" --loop uvloop --http httptools --proxy-headers --forwarded-allow-ips='*' \
      --no-access-log --timeout-keep-alive 65
    ;;
  worker)
    exec python -m kuntur.worker
    ;;
  todo)
    # Nube gratuita (E11 §3): migra y arranca la API con el worker dentro, en un solo proceso.
    # Las migraciones usan POSTGRES_USER/POSTGRES_PASSWORD (el propietario de la base de Neon) por
    # el punto de acceso directo (migraciones/env.py). Se quitan del entorno ANTES de arrancar la
    # API: el superusuario no debe llegar a la aplicacion (duda 19).
    alembic upgrade head
    # Semilla de demo (semilla/demo.py): idempotente; si falla, la API arranca igual y el siguiente
    # arranque la reintenta (un fallo aqui no debe tumbar el servicio).
    python -m semilla.demo || echo "semilla de demo fallo; se reintenta al reiniciar" >&2
    unset POSTGRES_USER POSTGRES_PASSWORD
    # Un solo proceso: con 0,1 de CPU y 512 MB no caben mas, y cada uno traeria su propio worker.
    export WEB_CONCURRENCY=1
    exec uvicorn --factory kuntur.principal:crear_app --host 0.0.0.0 --port "${PORT:-8000}" \
      --workers 1 --loop uvloop --http httptools --proxy-headers --forwarded-allow-ips='*' \
      --no-access-log --timeout-keep-alive 65
    ;;
  *)
    echo "KC_PROCESO=${KC_PROCESO} no es api, worker ni todo" >&2
    exit 64
    ;;
esac
