# Kuntur Cines

Plataforma de venta de entradas de cine (proyecto de curso, UNI). El diseño está en `docs/diseno/`
(empezar por `00-INDICE.md`); la guía para las IA, en `CLAUDE.md`.

## Levantar en 5 minutos

Requisitos: Docker con `docker compose`, `uv`, `pnpm` y, opcionalmente, `mkcert`
(sin él se usa un certificado autofirmado y el navegador avisa).

```bash
make preparar   # dependencias, .env con llaves aleatorias y certificado local
make levantar   # https://localhost:8443
curl https://localhost:8443/api/v1/salud/vivo   # {"estado":"ok"}
make bajar      # detiene y borra contenedores y volúmenes
```

`make` sin argumentos lista todos los comandos.
