# Despliegue de `demo` en la nube (T-055)

Registro de CA-RNF-OPE-02-1 (despliegue sin intervención). **Estado: parcial.** Lo que sí se probó en la
nube real está abajo; lo que falta, en "Qué no se probó".

## Dónde está

| Pieza | Dónde | URL |
|---|---|---|
| Web (PWA, cuatro áreas) y proxy `/api` y `/simulador` | Cloudflare Pages (proyecto `kuntur-demo`) | https://kuntur-demo.pages.dev |
| API y worker (modo `todo`, una instancia) | Render, Virginia, plan gratuito | https://kuntur-api-98r5.onrender.com |
| Simulador de pasarela y comprobantes | Render, Virginia | https://kuntur-simulador.onrender.com |
| Redis (Key Value) | Render, Virginia | interno |
| PostgreSQL | Neon, AWS us-east, por el agrupador (`-pooler`) | interno |
| Correo | Brevo (API HTTP) | — |
| Trazas | Grafana Cloud (OTLP, 10 % de muestreo) | — |

Imágenes: `ghcr.io/geruni/kuntur-servidor` y `ghcr.io/geruni/kuntur-simulador` (públicas).

## Corrida del 2026-12-11 (disparada a mano con `workflow_dispatch`)

Flujo `despliegue`, ejecución https://github.com/geruni/kuntu_cine/actions/runs/48818860741, sobre el commit
`c64001d` de la rama `t-055-despliegue`:

| Trabajo | Resultado |
|---|---|
| `imagenes` (GHCR) | verde |
| `render` (API y simulador hasta `live`) | verde |
| `pages` (build, `wrangler pages deploy`) | verde |
| `humo` (Playwright contra la URL real, `fase8-humo-demo`) | verde, **4 de 4** |

Las 4 pruebas de humo: `salud/listo` responde (con el despertar de Render), `/api/prueba` no existe en
`demo` (CS-35), la cartelera carga con TLS y PWA, y **una compra completa con el simulador** (6,5 s) con
una cuenta de cliente real de `demo` (cookies en `KC_DEMO_SESION` y `KC_DEMO_CSRF`).

Flujo `seguridad`, ejecución https://github.com/geruni/kuntu_cine/actions/runs/48819696171: verde en los siete
trabajos, incluido el umbral.

## Prueba manual con celular

La persona a cargo la hizo el 2026-12-11 sobre https://kuntur-demo.pages.dev: instaló la PWA, compró entradas
con el simulador y vio el QR, también con el modo avión activado. Funcionó. **Capturas: pendientes de
copiar a esta carpeta.**

## Qué no se probó (por eso es parcial)

1. **El disparo automático.** `despliegue.yml` corre solo tras `ci` en verde sobre `main` (`workflow_run`).
   Hoy `ci` está en rojo por el umbral de cobertura unitaria (E11 §5.1): `compras` 66,2 % y `pagos` 68,2 %
   frente al 70 % exigido. Es anterior a T-055 (falla igual en `main`). Mientras siga así, el despliegue
   **no se dispara solo**; todas las corridas de arriba fueron manuales.
2. **El paso 3 del guion:** un cambio con una prueba en rojo para ver que `despliegue.yml` no corre.
3. **La prueba de humo corre con un parche temporal.** `fase8-humo-demo.spec.ts` llama a
   `GET /api/v1/cartelera` sin `sede_id` y E07 §4 lo exige (422). `pruebas/` no se edita desde
   implementación: el flujo corrige solo la copia del ejecutor (paso «Parche temporal»). Sin el parche, 2 de las
   4 pruebas fallan. Está reportado como duda para la verificadora.
4. **La web y la API de la PC no se compararon byte a byte** con las de la nube; solo se comprobó el humo.

## Cómo se repite

`gh workflow run despliegue --ref <rama>` (el archivo debe existir en la rama por defecto) y
`gh run watch`. Secretos, variables y renovación de las cookies de la prueba de humo: `secretos.md` y
`operacion.md`.
