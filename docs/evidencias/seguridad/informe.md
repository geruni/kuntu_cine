# Informe de seguridad de T-054 (E11 §5.2, V01 §6)

Fecha: 2026-12-02. Rama `t-054-seguridad`. Entorno: `make levantar` en la PC (https://localhost:8443).

## Cómo se repite

```bash
make levantar      # imágenes y entorno
make seguridad     # los cinco análisis + el umbral; deja todo en docs/evidencias/seguridad/
```

Cada análisis también corre solo (`make seguridad-secretos`, `-sast`, `-sca`, `-imagenes`, `-dast`, `-umbral`). En GitHub Actions lo hace `.github/workflows/seguridad.yml` con los mismos objetivos (en cada cambio a `main`, los lunes 07:00 UTC y a mano). **Ese flujo no se ha probado en GitHub**: desde la PC no hay `push` (duda 370).

## Herramientas y versiones

| Análisis | Herramienta | Versión | Dónde corre | Informe crudo |
|---|---|---|---|---|
| Secretos | gitleaks (historial completo) | 8.30.1 | binario del sistema (pacman) | `gitleaks.json` |
| SAST | semgrep (`p/python`, `p/typescript`, `p/owasp-top-ten`, `p/react`) | 1.131.0 | imagen `semgrep/semgrep` | `semgrep.json` |
| SAST | bandit | 1.9.4 | grupo `seguridad` de `servidor/pyproject.toml` | `bandit.json` |
| SCA | pip-audit (servidor y simulador, desde `uv.lock`) | 2.9.0 | grupo `seguridad` | `pip-audit-servidor.json`, `pip-audit-simulador.json` |
| SCA | pnpm audit (web) | pnpm 11.18.0 | sistema | `pnpm-audit.json` |
| Imágenes | trivy image (servidor, worker, simulador) | 0.65.0 | imagen `aquasec/trivy` | `trivy-*.json` |
| DAST | OWASP ZAP baseline | 2.16.1 | imagen `zaproxy/zap-stable` | `zap.json`, `zap.html` |

semgrep no va en el grupo `seguridad`: sus versiones actuales fijan `opentelemetry-api<1.38` y el servidor usa `>=1.45.2`; la única que resolvía (1.79) no entiende la sintaxis de genéricos de Python 3.12 ni `satisfies` de TypeScript y dejaba tres archivos a medio analizar.

## Umbral

`guiones/umbral_seguridad.py` lee todos los informes y escribe `resumen.md` con **cada** hallazgo y su estado. Falla si queda uno alto o crítico sin excepción, o si falta el informe de algún análisis. Las excepciones están en `excepciones.toml`: una por hallazgo (herramienta, regla, archivo o paquete y, en el código, un fragmento de la línea), cada una con tipo (`falso positivo` o `riesgo aceptado`) y razón. Ninguna silencia una regla entera: un SQL nuevo armado con texto vuelve a salir aunque la regla tenga excepciones en otras líneas (`servidor/pruebas/unitarias/seguridad/test_umbral.py`).

## Resultado final

| Herramienta | Crítica | Alta | Media | Baja | Info | Abiertos |
|---|---|---|---|---|---|---|
| gitleaks | 0 | 0 | — | — | — | 0 |
| semgrep | 0 | 100 | 6 | 0 | 0 | 0 |
| bandit | 0 | 0 | 93 | 45 | 0 | 0 |
| pip-audit | 0 | 0 | 0 | 0 | 0 | 0 |
| pnpm audit | 0 | 0 | 3 | 0 | 0 | 0 |
| trivy | 0 | 159 | 0 | 0 | 0 | 0 |
| ZAP | 0 | 0 | 0 | 2 | 5 | 0 |
| **Total** | **0** | **259** | **102** | **47** | **5** | **0** |

Los 159 de trivy son 13 CVE de Debian 13 sin parche publicado, repetidos en las tres imágenes (misma base). Los 100 altos de semgrep son la regla de auditoría `avoid-sqlalchemy-text` (marca todo `text()` con un argumento no literal).

## Hallazgos reales corregidos (7)

| # | Origen | Hallazgo | Corrección | Prueba |
|---|---|---|---|---|
| 1 | gitleaks | 3 hallazgos en el historial | Eran valores de prueba y un falso positivo (ver `gitleaks.md`); `.gitleaksignore` con huella y razón. No se reescribió el historial | `test_CA_RNF_SEG_06_1_gitleaks_…` (aceptación); `test_cada_huella_de_gitleaksignore_lleva_su_razon` |
| 2 | trivy | urllib3, msgpack y setuptools vulnerables (5 altos) **vendidos dentro del `pip`** de la imagen base | `pip` fuera de las imágenes de ejecución (instala `uv`) | `servidor/pruebas/unitarias/seguridad/test_endurecimiento.py`; trivy ya no los ve |
| 3 | trivy | zlib y libzstd con parche de Debian sin aplicar (2 altos) | `apt-get upgrade` en `servidor/Dockerfile` y `simulador/Dockerfile` | Ídem |
| 4 | pnpm audit | cross-spawn 7.0.6 (**crítica**, inyección de órdenes en Windows) y terser 5.51.2 (moderada), vía eslint y vite | Subidas dentro de sus rangos en `web/pnpm-lock.yaml` (7.1.2 y 5.51.4); `package.json` sin cambios | `pnpm audit` (en el umbral) |
| 5 | Revisión contra E10 §9 | La API no limitaba el cuerpo a 64 KB (1 MB en la sincronización del lector); nginx dejaba pasar 1 MB a todo | `servidor/kuntur/plataforma/limites.py` (middleware ASGI): `VALIDACION` 422 con campo `cuerpo` (decidido con la persona a cargo; duda 372) | `servidor/pruebas/unitarias/plataforma/test_limites.py` (7 casos); comprobado a través del proxy |
| 6 | Revisión contra E10 §9 | No había tiempo límite de 15 s por petición | `infra/nginx/kc/tiempo.conf` en las rutas de la API (SSE conserva el suyo); 504 problem+json `ERROR_INTERNO` (duda 373) | Comprobado a mano: con una demora de 17 s en `antes_de_cobrar`, 504 a los 15,0 s con las cabeceras de E10 §8, y la compra terminó `completada` |
| 7 | Revisión ASVS V14.2.2 / E10 §1 | `/api/v1/docs` (Swagger UI) y `/api/v1/openapi.json`: rutas públicas que E07 no declara | Solo existen en `local` y `prueba`; `make openapi` no cambia | `servidor/pruebas/unitarias/plataforma/test_documentacion_api.py` |

## Justificados (uno por uno en `excepciones.toml` y en `resumen.md`)

- **SQL armado con texto** (100 de semgrep, 92 de bandit, casi todos la misma sentencia vista por los dos): 100 entradas. En cada una lo interpolado es un fragmento fijo del código (columnas de una constante del módulo, `' FOR UPDATE'`, una condición literal o columnas de una lista blanca); todo valor va como parámetro. Se comprobó con el árbol de sintaxis que cada constante citada es un literal. Ya llevaban `# noqa: S608`.
- **`assert`** (bandit B101, 44): 38 entradas (algunas líneas se repiten). Estrechan el tipo para mypy; ninguno decide permisos. Ninguna imagen corre con `-O`.
- **SHA-1 en TOTP** (bandit y semgrep): lo fija RFC 6238 y E10 §2.2.
- **Prefijo `sim:token:`** (bandit B105): nombre de clave de Redis.
- **`$host` en nginx** (semgrep, 5): el servidor no usa `Host` para armar URL ni decidir.
- **pnpm, 3 moderadas** (minimatch ×2, glob): solo herramientas de compilación; el parche exige un salto de versión mayor fuera del rango de eslint y workbox-build.
- **trivy, 13 CVE sin parche de Debian** (ncurses, OpenSSL QUIC ×2, SQLite ×3, systemd-homed, libacl, util-linux ×4, Perl Archive::Tar): cada uno con la razón de por qué la aplicación no toca ese código.
- **ZAP, 7 alertas** bajas o informativas (aislamiento Spectre, versión de ZAP, comentarios en el JS minificado, aplicación moderna, caché de recursos estáticos).

**Total: 7 hallazgos reales corregidos, 413 hallazgos justificados (167 entradas en `excepciones.toml` y 3 en `.gitleaksignore`), 0 abiertos.**

## DAST: alcance y límites

ZAP *baseline* es pasivo y recorre lo que encuentra enlazado desde la portada. Con una SPA eso es el HTML, los JS, las fuentes y el manifiesto: **las rutas de la API casi no se visitan**. La API la cubren las pruebas de aceptación de V01 §6 (permisos, recursos ajenos, CSRF, manipulación, avisos). Un análisis activo con `zap-api-scan.py` contra `docs/api/openapi.json` daría más, pero E11 §5.2 pide el *baseline* (duda 371).

## Lo que no se probó

- `seguridad.yml` y `dependabot.yml` en GitHub (no hay `push` ni `gh`): solo se validó el YAML y que cada `make seguridad-*` funcione en local.
- El trabajo `dast` de `seguridad.yml` levanta el entorno en el ejecutor con un certificado autofirmado (sin `mkcert`); no se pudo comprobar.
- Las cabeceras, el TLS y el límite de cuerpo en la nube (`demo`, T-055).
