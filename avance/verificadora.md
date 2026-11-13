# Avance de la IA verificadora

## Sesión del 2026-11-12 — Fases 0 y 1 de G01

Rama `pruebas-fase-0-1` (fusionada en `main`). Solo se tocaron `pruebas/` y este archivo.

### Cómo se ejecutan

| Comando | Qué corre |
|---|---|
| `make probar-aceptacion` | `pruebas/aceptacion` (pytest + httpx; `uv` con `pruebas/pyproject.toml`) |
| `make invariantes` | `pruebas/invariantes/INV-*.sql` |
| `make probar-e2e` | `pruebas/e2e` (Playwright; solo Chromium salvo `KC_E2E_TODOS=1`) |
| Solo una fase | `cd pruebas && uv run pytest aceptacion -m fase1` |

- La clave de la API de apoyo se lee de `KC_CLAVE_PRUEBA` o, si falta, de `.env`. TLS: certificado raíz de `mkcert` si existe.
- Cada archivo empieza con `POST /api/prueba/reinicio` (escenario `base`). Las pruebas que mueven el reloj muchos días reinician por su cuenta.
- Las pruebas marcadas `lento` usan el TOTP real: pueden esperar hasta 30 s por un paso nuevo.
- **Invariantes:** cada consulta se **omite con un aviso** (`\warn`) mientras no existan sus tablas, para no bloquear `make invariantes` en las tareas tempranas. Las consultas con `:ahora` usan `now()` si no se pasa `-v ahora=...`; con el reloj de prueba adelantado eso solo detecta menos casos, nunca da falsos positivos (ver duda 6).

### Criterio → prueba → estado

Estados: **escrita** (lista; falla mientras su tarea no esté hecha) · **pendiente** (no escrita) · **ambigua** (escrita con una suposición que el diseño no fija; ver dudas).

| Criterio / tarea | Archivo | Estado |
|---|---|---|
| T-001 salud `vivo` | `aceptacion/test_fase0_plataforma.py` | escrita (**pasa**) |
| T-002 `salud/listo`, `X-Traza-Id`, `problem+json` (E07 §1–2, §15) | `aceptacion/test_fase0_plataforma.py` | escrita |
| T-007 API de apoyo: reinicio, reloj, sesiones, sesiones-personal, semilla, trabajos, invariantes, outbox | `aceptacion/test_fase0_plataforma.py` | escrita |
| T-007 / CS-35 `/api/prueba` responde 404 en `demo` | `aceptacion/test_fase0_plataforma.py` | escrita; se omite salvo que exista `KC_URL_DEMO` (necesita un entorno `demo`) |
| CA-RF-GER-16-1 | `aceptacion/test_fase0_parametros.py` | ambigua (duda 4); necesita apartar (T-018) |
| CA-RF-GER-16-2 | `aceptacion/test_fase0_parametros.py` | escrita |
| T-003, T-004, T-005, T-008 | — | sin criterios CA para caja negra; sus pruebas son de integración (implementadora) |
| CA-RF-CLI-17-1 | `aceptacion/test_fase1_cuentas_cliente.py` | escrita |
| CA-RF-CLI-17-2 (+ CB-67: otro código invalida el anterior) | `aceptacion/test_fase1_cuentas_cliente.py` | escrita |
| CA-RF-CLI-17-3 | `aceptacion/test_fase1_cuentas_cliente.py` | escrita (sin medir tiempos: duda 5) |
| CA-RF-CLI-17-4 (llave de acceso) | `e2e/pruebas/fase1-cuentas.spec.ts` | ambigua (duda 3); **sin ejecutar** |
| CA-RF-CLI-19-1 | `aceptacion/test_fase1_cuentas_cliente.py` | escrita |
| CA-RF-CLI-20-1 | `aceptacion/test_fase1_cuentas_cliente.py` | escrita |
| CA-RF-CLI-21-1 | `aceptacion/test_fase1_cuentas_cliente.py` | escrita |
| CSRF y campos desconocidos (E07 §1, V01 §6) | `aceptacion/test_fase1_cuentas_cliente.py` | escrita |
| CA-RF-ADM-01-2 (+ CB-66) | `aceptacion/test_fase1_personal.py` | escrita; "ya no puede vender" usa `POST /apartados` (T-018) |
| CA-RF-ADM-01-3 | `aceptacion/test_fase1_personal.py` | escrita |
| CA-RF-ADM-02-1 | `aceptacion/test_fase1_personal.py` | escrita |
| CA-RF-ADM-02-2 | `aceptacion/test_fase1_personal.py` | escrita |
| CA-RF-OPE-01-1 | `aceptacion/test_fase1_catalogo.py` | ambigua (duda 2) |
| CA-RF-OPE-01-2 | `aceptacion/test_fase1_catalogo.py` | escrita |
| CA-RF-OPE-01-3 (+ CB-72) | `aceptacion/test_fase1_catalogo.py` | escrita |
| CA-RF-OPE-01-4 (+ INV-12) | `aceptacion/test_fase1_catalogo.py` | escrita |
| CA-RF-OPE-01-5 | — | pendiente (T-017, fase 2) |
| RN-04 (V02 §11) | `aceptacion/test_fase1_catalogo.py` | ambigua (dudas 2 y 7) |
| 7.4 (V02 §11) | `aceptacion/test_fase1_catalogo.py` | ambigua (duda 2) |
| CA-RF-CLI-01-1 | `aceptacion/test_fase1_cartelera.py` | escrita |
| CA-RF-CLI-01-2 | `aceptacion/test_fase1_cartelera.py` | escrita |
| CA-RF-CLI-01-3 | `aceptacion/test_fase1_cartelera.py` | escrita |
| CA-RF-CLI-02-1 | `aceptacion/test_fase1_cartelera.py` | escrita (el valor exacto de `precio_desde` se verifica en la fase 2) |
| RN-18 (V02 §11) | `aceptacion/test_fase1_cartelera.py` | ambigua (duda 8) |
| CA-RNF-USA-04-1 (Doc) | `aceptacion/test_fase1_documentos.py` | escrita (busca `docs/evidencias/usabilidad/heuristica.md`) |
| CA-RNF-USA-01-1 | `e2e/pruebas/fase1-pwa.spec.ts` | escrita; **sin ejecutar** |
| CA-RNF-USA-05-1 | `e2e/pruebas/fase1-pwa.spec.ts` | escrita; **sin ejecutar** |
| T-014: registrarse e ingresar con código (E2E) | `e2e/pruebas/fase1-cuentas.spec.ts` | ambigua (duda 3); **sin ejecutar** |
| INV-01 a INV-16, INV-18 | `invariantes/INV-*.sql` | escrita (verificada con tablas temporales) |
| INV-17 | — | pendiente: se verifica con `GET /admin/auditoria/verificacion` (CA-RF-ADM-03-1, fuera de estas fases) |
| V01 §4.4 filas F.. | — | ninguna fila F corresponde a las fases 0 y 1 |

### Resultado de la ejecución (2026-11-12, con solo T-001 hecha)

- `make probar-aceptacion`: 2 pasan, 1 se omite (`demo`) y 78 fallan o dan error.
  - **Fallan porque aún no está implementado (78):** 74 por rutas que responden `404 {"detail":"Not Found"}` (T-002, T-006, T-007, T-009 a T-012); 2 por T-002 (falta `X-Traza-Id`; el 404 no es `application/problem+json`); 2 por T-013 (falta el informe heurístico).
  - **Fallan porque el código está mal: 0.**
- `make invariantes`: pasa. Las 17 consultas se omiten porque sus tablas aún no existen.
- `make probar-e2e`: **sin ejecutar**. La descarga del navegador de Playwright quedó incompleta. Para instalarlo: `cd pruebas/e2e && pnpm install && pnpm exec playwright install chromium`. Aunque se ejecuten, fallarían hasta T-014 y T-015.

### Dudas del diseño (para el estudiante)

1. **V03 §2 `GET /semilla`:** dice que devuelve "el identificador de cada alias", pero no fija la forma (¿objeto alias → id, o lista de objetos?) ni los alias de las salas. Las pruebas aceptan ambas formas y prueban `LOL-1`, `LOL_1`… Si falta, toman la sala de una función con alias. Pido fijar la forma en V03.
2. **E07 §12 `GET /admin/funciones` y `POST /admin/funciones`:** no se define el cuerpo de la respuesta. Se supone `{items: [{id, estado, …}]}` y que el `201` trae la función (`id`, `termina_en`). Como respaldo se usa `GET /funciones/{id}`, que tiene caché de 10 s y obliga a consultar hasta 15 s.
3. **E12 no fija la ruta ni los nombres de los controles de ingreso, y E07 §3 no fija la forma JSON de "respuesta del autenticador" de WebAuthn.** La prueba E2E de registro busca los controles por nombre accesible con expresiones amplias. La de llave de acceso usa la serialización estándar de WebAuthn (base64url, como `PublicKeyCredential.toJSON`) más `nombre` en el mismo objeto, y la llama desde el navegador sin pasar por la interfaz.
4. **CA-RF-GER-16-1 frente a T-006 ("lectura con caché corta"):** el criterio dice "el siguiente apartado vence en 120 s", pero la caché de parámetros puede retrasar el cambio. La prueba tolera hasta 10 s. Pido fijar el máximo.
5. **CA-RF-CLI-17-3 / E10 §2.1 ("tarda lo mismo"):** no hay umbral medible. Solo se compara el estado y el cuerpo.
6. **`make invariantes` y `:ahora`:** el `Makefile` no pasa el instante del reloj de prueba a `psql`, así que INV-05 e INV-09 usan `now()`. Propongo que el `Makefile` lea `GET /api/prueba/reloj` y lo pase con `-v ahora="'<iso>'::timestamptz"`. Mientras tanto, `GET /api/prueba/invariantes` es la verificación completa. Además, el `Makefile` conecta como `kuntur`, no como `kuntur_lectura` (V03 §1).
7. **RN-04:** no se conoce la `venta_desde` de `fn_programada` (S-19: martes 10:00 previo). La prueba avanza el reloj hasta 3 h antes del inicio, suponiendo `venta_desde < inicia_en`.
8. **RN-18:** V02 dice "la ficha de una película `APT` trae `aviso_menores`", pero E07 §4.1 lo pone en `funcion_detalle`. Se prueba en `GET /funciones/{id}`.
9. **`X-KC-Clave-Prueba` ausente o equivocada:** V03 no fija la respuesta. Se acepta 401, 403 o 404.

### Fase siguiente

**Fase 2 (T-016 a T-020):** precios (ejemplos de V03 §3.4 por API), versiones y aprobaciones (CA-RF-GER-01 a 08, 15; CA-RF-OPE-01-5), apartados (CA-RF-CLI-03-1, 05-1 a 5; RN-08, RN-11, RN-12; GER-07-1), sugerencia (CA-RF-CLI-04-1, 2) y mapa web (CA-RF-CLI-03-2). También queda pendiente ejecutar las E2E cuando esté instalado Chromium.
