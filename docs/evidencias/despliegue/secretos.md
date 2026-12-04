# Secretos y variables de `demo` (T-055)

Los **valores** nunca van en el chat, en un archivo del repositorio, en un commit ni en un
registro. Aquí solo hay **nombres** y de dónde sale cada valor.

Las llaves propias de Kuntur se generan con `guiones/generar_llaves_demo.sh` (escribe
`~/.config/kuntur-demo/llaves.env`, fuera del repositorio, permiso 600). No se reutiliza el `.env`.

## GitHub → Settings → Secrets and variables → Actions → **Secrets**

| Nombre | De dónde sale |
|---|---|
| `RENDER_API_KEY` | Render → Account Settings → API Keys → Create |
| `CLOUDFLARE_API_TOKEN` | Cloudflare → My Profile → API Tokens → Create Token → *Custom*, permiso **Account · Cloudflare Pages · Edit** |
| `CLOUDFLARE_ACCOUNT_ID` | Cloudflare → Workers & Pages (panel derecho: *Account ID*) |
| `KC_PASARELA_CLAVE_PUBLICA` | `llaves.env` (el mismo valor que en Render) |
| `KC_DEMO_SESION`, `KC_DEMO_CSRF` | Cookies `kc_sesion` y `kc_csrf` de una sesión de cliente en `demo` (ver `operacion.md`) |
| `NEON_URL_DIRECTA` | Neon → Connect → conexión **sin** *Pooled connection*, rol `kuntur_app`… o el propietario (la usa el `pg_dump` semanal) |

## GitHub → … → **Variables** (no son secretas)

`RENDER_SERVICIO_API`, `RENDER_SERVICIO_SIMULADOR` (ids `srv-…` de la URL de cada servicio en
Render), `URL_API` (`https://kuntur-api….onrender.com`), `URL_SIMULADOR`, `URL_DEMO`
(`https://<proyecto>.pages.dev`) y `PAGES_PROYECTO` (nombre del proyecto de Pages).

## Render → `kuntur-api` → Environment (las pide el Blueprint al crearlo)

`KC_URL_PUBLICA` (= `URL_DEMO`), `KC_BD_URL` (Neon **con** `-pooler`, usuario `kuntur_app` y
`CLAVE_KUNTUR_APP`), `POSTGRES_USER` y `POSTGRES_PASSWORD` (propietario de Neon; solo migraciones),
`KC_CLAVE_DATOS`, `KC_CLAVE_INDICE`, `KC_CLAVE_SESION`, `KC_PASARELA_URL`
(`<URL_SIMULADOR>/pasarela/v1`), `KC_PASARELA_CLAVE_SECRETA`, `KC_PASARELA_CLAVE_PUBLICA`,
`KC_PASARELA_SECRETO_WEBHOOK`, `KC_COMPROBANTES_URL` (`<URL_SIMULADOR>/comprobantes/v1`),
`KC_COMPROBANTES_TOKEN`, `KC_CORREO_HTTP_TOKEN` (Brevo), `KC_CORREO_REMITENTE` (remitente
verificado en Brevo), `KC_OTEL_ENDPOINT` y `OTEL_EXPORTER_OTLP_HEADERS` (Grafana Cloud).

## Render → `kuntur-simulador` → Environment

`KC_REDIS_URL` (URL interna del Key Value **+ `/1`**), `KC_PASARELA_CLAVE_SECRETA`,
`KC_PASARELA_CLAVE_PUBLICA`, `KC_PASARELA_SECRETO_WEBHOOK`, `KC_COMPROBANTES_TOKEN` (los mismos
valores que en la API) y `KC_URL_PUBLICA` (= `URL_API`: a ese servicio llegan los avisos).
