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

## Observabilidad (opcional)

```bash
make levantar-obs   # lo mismo, más Grafana, Prometheus, Tempo y Loki (perfil `obs`, ~1 GB de memoria)
make bajar-obs      # apaga solo ese perfil
```

Grafana en <http://localhost:3000> (usuario `admin`, clave `KC_GRAFANA_CLAVE` de `.env`), Prometheus en
`:9090` y Tempo en `:3200`, solo en `127.0.0.1`. Las alertas llegan por correo a `mailpit`
(<http://localhost:8025>). Sin este perfil nada se exporta (`KC_OTEL_ENDPOINT` vacío). Los tableros y las
reglas viven en `infra/observabilidad/` (`guiones/tableros_grafana.py` y `guiones/reglas_grafana.py` los
regeneran).
