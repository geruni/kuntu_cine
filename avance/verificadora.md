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
| CA-RF-OPE-01-5 | `aceptacion/test_fase2_precios.py` | escrita en la fase 2 |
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

Después de esta sesión, la implementadora terminó la fase 1 y Chromium quedó instalado. Su resultado: aceptación 75/80 (1 omitida), E2E 4/4, invariantes 17/17. De los 5 fallos, CA-RNF-USA-04-1 falla por el historial (el informe heurístico se confirmó después de `web/src/areas/cliente/Inicio.tsx`; no se reescribe el historial, duda 59 de la implementadora). Los otros 4 esperan tareas futuras (T-018, T-036, T-041, T-047).

## Sesión del 2026-11-13 — Fase 2 de G01

Rama `pruebas-fase-2` (fusionada en `main`). Solo se tocaron `pruebas/` y este archivo.

### Qué se añadió

- `kc/asientos.py`: pase directo, mapa, apartar, `ocupar_filas` (llena filas con segmentos enteros para no activar RN-11).
- `kc/precios.py`: borrador, `PUT`, publicación con aprobación automática por `gerente2`, reglas, lectura de precios con espera por la caché de 10 s.
- `kc/sse.py`: lector de `GET /eventos` en un hilo.
- `Apoyo.funcion(...)`: función propia y vacía con `POST /api/prueba/funciones`. Se reparte en las salas 1 a 7 de LOL desde el día 20, así no choca con la semilla. Cada prueba de apartados usa la suya.
- Marcador `fase2`: `cd pruebas && uv run pytest aceptacion -m fase2`.
- Las pruebas que publican precios reinician el escenario (`base_fresco`, unos 7 s cada una). Los precios "de ahora" se leen del mapa, que no tiene caché.

### Criterio → prueba → estado

"Espera T-0xx" = la prueba usa una ruta de una tarea posterior. Fallará hasta esa tarea, aunque la de la fase 2 esté bien.

| Criterio | Archivo | Estado |
|---|---|---|
| CA-RF-CLI-03-1 apartado en vivo en ≤ 2 s | `aceptacion/test_fase2_apartados.py` | escrita |
| CA-RF-CLI-03-1 `vendido` | `aceptacion/test_fase2_apartados.py` | escrita; espera T-023 (`compras-completadas`); usa otro asiento (`F-12`) y otra cuenta |
| CA-RF-CLI-03-1 `bloqueado` | `aceptacion/test_fase2_apartados.py` | escrita; espera T-042 (bloqueos) |
| CA-RF-CLI-03-2 (API) `resincronizar` primero; sin pase → `PASE_REQUERIDO` | `aceptacion/test_fase2_apartados.py` | escrita (duda 15) |
| CA-RF-CLI-03-2 (web) instantánea y versión vieja ignorada | `e2e/pruebas/fase2-asientos.spec.ts` | escrita; reemplaza la respuesta de `/eventos` para controlar los mensajes |
| CA-RNF-USA-03-2 (parte del mapa: nombre accesible, flechas, Inicio, Fin, Espacio) | `e2e/pruebas/fase2-asientos.spec.ts` | escrita; el flujo completo con teclado, en la fase 3 |
| CA-RF-CLI-04-1 | `aceptacion/test_fase2_sugerencias.py` | escrita |
| CA-RF-CLI-04-2 (pasillo, presupuesto, nunca ocupados, especiales ni aislantes; `SIN_BLOQUE`) | `aceptacion/test_fase2_sugerencias.py` | escrita (comprueba E09 §3.1, no la heurística exacta) |
| CA-RF-CLI-05-1, 05-3, 05-4 (+ CB-11), 05-5 | `aceptacion/test_fase2_apartados.py` | escrita |
| CA-RF-CLI-05-2 | `aceptacion/test_fase2_apartados.py` | escrita; la parte "compra `iniciada` → `expirada`" espera T-023 |
| RN-08 / S-14 | `aceptacion/test_fase2_apartados.py` | escrita; "la compra se completa" espera T-023 |
| RN-11 (+ excepción CB-13) | `aceptacion/test_fase2_apartados.py` | escrita (nota 10) |
| RN-12 | `aceptacion/test_fase2_apartados.py` | escrita |
| CA-RNF-FIA-01-1 (versión reducida: 50 hilos) | `aceptacion/test_fase2_apartados.py` | escrita; la completa (1 000, k6) es la prueba 4.3 de la fase 8 |
| CA-RNF-FIA-01-2 (200 solapadas; sin interbloqueo en el registro de `db`) | `aceptacion/test_fase2_apartados.py` | escrita |
| E07 §6 sin pase, venta cerrada en web, apartado ajeno → 404 | `aceptacion/test_fase2_apartados.py` | escrita (reglas sin CA propio) |
| CA-RF-GER-01-1 | `aceptacion/test_fase2_precios.py` | escrita |
| CA-RF-GER-02-1 (6 funciones; adulto y los 3 tipos reducidos) | `aceptacion/test_fase2_precios.py` | escrita |
| CA-RF-GER-02-2 (120 de 150 apartados) | `aceptacion/test_fase2_precios.py` | escrita |
| CA-RF-GER-02-3 (piso y techo) | `aceptacion/test_fase2_precios.py` | escrita |
| CA-RF-GER-03-1, 03-2, 03-3 | `aceptacion/test_fase2_precios.py` | escrita (03-2 acepta el rechazo al guardar o al publicar, E09 §2.5) |
| CA-RF-GER-04-1, 04-2 | `aceptacion/test_fase2_precios.py` | ambigua (duda 18) |
| CA-RF-GER-05-1 | `aceptacion/test_fase2_precios.py` | ambigua (duda 13) |
| CA-RF-GER-06-1, 06-2 | `aceptacion/test_fase2_precios.py` | escrita |
| CA-RF-GER-07-1 (apartado viejo 18, nuevo 25) | `aceptacion/test_fase2_precios.py` | escrita |
| CA-RF-GER-07-1 (la compra cobra 18) | `aceptacion/test_fase2_precios.py` | escrita; espera T-023 |
| CA-RF-GER-08-1 | `aceptacion/test_fase2_precios.py` | escrita; la notificación a `gerente2` espera T-027 |
| CA-RF-GER-08-2 (+ CB-63) | `aceptacion/test_fase2_precios.py` | escrita; la auditoría espera T-046 (duda 14) |
| CA-RF-GER-08-3 | `aceptacion/test_fase2_precios.py` | escrita |
| CA-RF-GER-15-1 | `aceptacion/test_fase2_precios.py` | escrita (duda 12) |
| CA-RF-GER-15-2 (crear, precio 14,50, inválidos) | `aceptacion/test_fase2_precios.py` | escrita (duda 12) |
| CA-RF-GER-15-2 `NO_REVENDIBLE` y `verificar.documento` | — | pendiente: fase 4 (T-032) y fase 6 (T-040) |
| CA-RF-OPE-01-5 | `aceptacion/test_fase2_precios.py` | escrita (duda 17) |
| CA-RF-GER-16-1 (de la fase 0) | `aceptacion/test_fase0_parametros.py` | ya escrita; se podrá cumplir desde T-018 |

### Resultado de la ejecución (2026-11-13, con la fase 1 hecha y la fase 2 sin empezar)

- Fase 2 (`-m fase2`): 66 fallan y 1 pasa (OPE-01-5: código repetido y cajero).
  - **Fallan porque aún no está implementado (65):** 31 por `POST /api/prueba/pases` o el mapa (`404`, T-018); 27 por versiones y tipos de entrada (`404`) o por los precios provisionales, sin descuentos por tipo (T-017); 1 porque en PIU se crea una función sin precios (OPE-01-5, T-017); los demás, por las mismas rutas en la preparación.
  - **Fallan porque el código está mal:** ninguno con seguridad. A revisar en T-018: hoy el canal SSE sin pase responde `SIN_PERMISO`, y E08 §3.1 pide `PASE_REQUERIDO` (duda 15).
- E2E de la fase 2: las 2 fallan en la preparación (`/pases` da `404`, T-018). TypeScript compila.
- Ejecución completa (`make probar-aceptacion`): 76 pasan, 1 se omite, 71 fallan. Son los mismos 5 de las fases 0 y 1 que reportó la implementadora (GER-16-1, RN-04, 7.4 y ADM-01-2 esperan T-018 u otras posteriores; USA-04-1, por el historial) más los 66 de la fase 2 descritos arriba.
- `make invariantes`: pasa (las de tablas que aún no existen se omiten).

### Dudas y notas de la fase 2

10. **RN-11 (V02 §11)** pide `F-8` vendido. La prueba lo ocupa con el apartado de otro cliente, porque para E09 §3.1 "ocupado" es todo asiento que no está `libre`. Así no depende de la fase 3. No es una duda: es una nota.
11. **E07 §13 `PUT` de "la versión completa":** no dice si se aceptan los campos de solo lectura que trae el `GET` (`id`, `numero`, `estado`, `vigente_desde`, `basada_en_id`) o si cuentan como campos desconocidos (`VALIDACION`). Las pruebas envían el objeto tal como lo da el `GET`, con los cambios. Las reglas nuevas van sin `id`.
12. **`descuento_pct` de los tipos de entrada:** E07 §13 no dice si es texto (`"40.00"`, como `tope_descuento_pct`) o número. Las pruebas imitan el tipo que devuelve `GET /admin/tipos-entrada`.
13. **`semana_inicio` de la simulación:** E07 §13.2 no dice si debe ser jueves. La prueba usa el jueves de la semana de cine (jueves a miércoles, E09 §15.3) de `fn_normal`.
14. **CA-RF-GER-08-2, "registros de auditoría de la solicitud y de la aprobación":** E02 §15 no tiene una acción para la solicitud (solo `precio.version_publicada`, `…_aprobada`, `…_rechazada`). La prueba exige 2 registros o más sobre la versión o la solicitud, y que uno sea `precio.version_aprobada`. Pido fijar qué acción registra la solicitud.
15. **SSE sin pase:** E08 §3.1 dice `403 PASE_REQUERIDO`. Hoy responde `SIN_PERMISO`, probablemente porque el pase llega en T-018. Si sigue así después de T-018, es un error del código.
16. **`LIMITE_ASIENTOS` frente a `asiento_ids: [1..10]` (E07 §6):** con 11 asientos, ¿`LIMITE_ASIENTOS` (E09 §3 regla 1) o `VALIDACION` del esquema? No se prueba en esta fase (no hay CA). Queda para CA-RF-TAQ-01-3 y CA-RF-GER-10-2.
17. **CA-RF-OPE-01-5:** para crear la sala de PIU hace falta `catalogo.administrar` de esa sede, y ninguna cuenta semilla la tiene. La prueba hace que el admin pase a `operaciones.cus` a PIU (`PATCH /admin/personal`) y pide una sesión nueva. Si el diseño esperaba otra vía, pido aclararla.
18. **CA-RF-GER-04-1:** con el piso de la semilla (9,00), el resultado esperado (9,00) sale igual por el piso, con o sin tope, y el criterio no puede detectar un tope roto. La prueba baja el piso de Lima a 5,00: sin tope daría 7,50 y con tope da 9,00. 04-2 usa el mismo arreglo. Pido corregir el criterio (o la semilla) para que el piso no coincida con el tope.
19. **Publicar "ahora":** E07 §13 no dice si `vigente_desde` puede estar en el pasado. Las pruebas usan el reloj de prueba + 1 s.

### Fase siguiente

**Fase 3 (T-021 a T-029), PC3:** pagos, idempotencia y cortacircuitos (CA-RF-CLI-07, SIS-01 a 03), emisión y QR (CLI-09), flujo de compra (CLI-26, 7.3), avisos y conciliación (filas F de V01 §4.4), reembolsos y cancelación (CLI-16), comprobantes (CLI-10), notificaciones (CLI-14), web de pago (CA-RNF-USA-03-2 completo). T-029 (informe de carga "antes") la ejecuta la verificadora.
