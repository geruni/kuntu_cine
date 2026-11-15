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

## Sesión del 2026-11-13 — Fase 3 de G01

Rama `pruebas-fase-3` (fusionada en `main` con `--no-ff`). Solo se tocaron `pruebas/` y este archivo.

### Qué se añadió

- `kc/simulador.py`: tokenizar con `KC_PASARELA_CLAVE_PUBLICA`, valores de prueba de E08 §5.1, `/control/*` (fallas, cargos, reembolsos, documentos, cargo desconocido, reenvío de avisos) y firma de avisos `t=…,v1=HMAC` (E08 §5.3).
- `kc/compras.py`: crear y pagar compras (siempre tokenizando primero), `nueva` (cliente con pase + apartado + compra `iniciada` en una función propia), `completada` (atajo `compras-completadas`), puntos de falla (`fallas`), `forzar` (ejecuta un trabajo y tolera que un `matar` tumbe el proceso), `esperar_estado_compra` (con conciliación forzada opcional), `completar_reembolsos`, cuadre de dinero e INV-04 a INV-09, RUC con dígito verificador, concurrencia (`clon`, `a_la_vez`, `en_segundo_plano`).
- `kc/correo.py` (Mailpit), `kc/qr.py` (formato y firma Ed25519 del token; dependencia nueva `cryptography`), `kc/config.variable` (lee variables `KC_*` del entorno o de `.env`).
- Accesorio `sim` en `conftest.py`: al terminar cada prueba desactiva las fallas del simulador y `DELETE /api/prueba/fallas`.
- E2E: `jsqr` y `pngjs` para leer el QR dibujado en pantalla.
- Marcador `fase3`: `cd pruebas && uv run pytest aceptacion -m fase3` (`-m "fase3 and not lento"` omite la de 5 min).

Notas de diseño de las pruebas:
- Los asientos de cada prueba se eligen en el borde de un segmento (p. ej. `E-1, E-2`) para no activar RN-11.
- Las pruebas que abren el cortacircuitos o crean cargos desconocidos reinician el escenario (`base_fresco`): el estado del cortacircuitos es global y el paso C de la conciliación depende del reloj (duda 25).
- Las pruebas que mueven el reloj muchos días van al final de su archivo.

### Criterio → prueba → estado

"Espera T-0xx" = usa una ruta de una tarea posterior a la fase 3.

| Criterio | Archivo | Estado |
|---|---|---|
| CA-RF-CLI-07-1 (Yape, tarjeta; mapa `vendido`, entradas con precio) | `aceptacion/test_fase3_compras.py` | escrita |
| CA-RF-CLI-07-2 | `aceptacion/test_fase3_limites.py` | ambigua (duda 20) |
| CA-RF-CLI-26-1 (+ el cliente no envía precios) | `aceptacion/test_fase3_compras.py` | escrita |
| CA-RF-CLI-26-2 RUC de 10 dígitos y dígito verificador; silla de ruedas con `adulto` | `aceptacion/test_fase3_compras.py` | escrita |
| CA-RF-CLI-26-2 boleta sin DNI sobre el límite | `aceptacion/test_fase3_limites.py` | ambigua (duda 20) |
| CA-RF-CLI-09-1 (formato, orden de claves, firma con la llave pública; carga alterada no verifica) | `aceptacion/test_fase3_compras.py` | escrita |
| CA-RF-CLI-11-1 | `aceptacion/test_fase3_compras.py` | escrita |
| CA-RNF-COM-02-1 (parte API) | `aceptacion/test_fase3_compras.py` | escrita |
| CA-RNF-COM-02-1 (parte Doc: prueba de contrato del puerto, `import-linter`) | — | manual (duda 33) |
| 7.3 de V02 §11: pagar `completada`, `expirada`, `fallida`, `reembolsada`; segunda compra del mismo apartado | `aceptacion/test_fase3_compras.py` | escrita; `reembolsada` espera T-025 |
| E07 §6.3: sin `Idempotency-Key` | `aceptacion/test_fase3_compras.py` | ambigua (duda 27) |
| E07 §6.3: efectivo en la web; compra ajena `NO_ENCONTRADO`; canal `compra:<id>` (`compra.actualizada`, ajeno → 404) | `aceptacion/test_fase3_compras.py` | escrita |
| CA-RF-SIS-01-1, 01-2 (misma clave con otro token; dos claves a la vez), 01-3 | `aceptacion/test_fase3_pagos.py` | escrita; 01-3 ambigua (duda 23) |
| E07 §6.3 rechazo reintentable (`intentos_restantes`); S-10 tres rechazos → `fallida` y asientos libres; `APARTADO_VENCIDO` | `aceptacion/test_fase3_pagos.py` | escrita |
| CA-RF-SIS-03-1 (sexto pago `503` con `Retry-After`, < 100 ms, sin cargo, apartado `activo`) | `aceptacion/test_fase3_pagos.py` | escrita (duda 34) |
| CA-RF-SIS-03-2 | `aceptacion/test_fase3_pagos.py` | ambigua (duda 22) |
| CA-RF-SIS-03-3 | `aceptacion/test_fase3_pagos.py` | ambigua (duda 21) |
| CA-RF-SIS-02-1 (otro secreto; `t` de hace 10 min; cuerpo alterado) | `aceptacion/test_fase3_avisos.py` | escrita |
| CA-RF-SIS-02-1 (sube `kc_avisos_firma_invalida_total`) | `aceptacion/test_fase3_avisos.py` | se omite (duda 26) |
| CA-RF-SIS-02-2 | `aceptacion/test_fase3_avisos.py` | escrita |
| CA-RNF-FIA-02-2 (dentro y fuera de la gracia) | `aceptacion/test_fase3_avisos.py` | escrita |
| CA-RNF-FIA-06-1 (F09 sin forzar, ≤ 5 min) | `aceptacion/test_fase3_avisos.py` | escrita (`lento`) |
| CA-RF-FIN-01-1 (reembolso completo una sola vez; repetir no duplica) | `aceptacion/test_fase3_avisos.py` | escrita (duda 25) |
| CA-RF-FIN-01-1 (notificación a finanzas) | `aceptacion/test_fase3_avisos.py` | escrita; espera T-027 |
| CA-RF-FIN-01-1 (diferencia `pago_sin_compra` `resuelta`) | `aceptacion/test_fase3_avisos.py` | escrita; espera T-046 |
| CA-RF-CLI-08-1 F01, F02, F04 a F13, F15, F17 a F19, F21 | `aceptacion/test_fase3_fallas.py` | escrita (F13: duda 35) |
| CA-RF-CLI-08-1 F03 | `aceptacion/test_fase3_fallas.py` | escrita |
| CA-RF-CLI-08-1 F14 | `aceptacion/test_fase3_pagos.py` | escrita |
| CA-RF-CLI-08-1 F16 | `aceptacion/test_fase3_fallas.py` | escrita; espera T-041 (cancelar funciones) |
| CA-RF-CLI-08-1 F20 (`docker compose restart db`) | — | pendiente: caos, fase 8 (duda 32) |
| CA-RF-CLI-08-2 (notificación, `reembolsada`, reembolso por el total) | `aceptacion/test_fase3_fallas.py` | escrita |
| CA-RF-CLI-08-2 (nota de crédito) | `aceptacion/test_fase3_fallas.py` | ambigua (duda 24) |
| CA-RNF-FIA-02-1 (cuadre al terminar la matriz) | `aceptacion/test_fase3_fallas.py` | escrita; la prueba 4.4 completa con F20 es de la fase 8 |
| CA-RF-CLI-16-1 (+ cancelar dos veces, compra `iniciada`, compra ajena) | `aceptacion/test_fase3_reembolsos.py` | escrita |
| CA-RF-CLI-16-2 `fn_pronto` | `aceptacion/test_fase3_reembolsos.py` | escrita |
| CA-RF-CLI-16-2 / CB-29 límite exacto | `aceptacion/test_fase3_reembolsos.py` | ambigua (duda 28) |
| CB-29 con una entrada `en_reventa` → `ESTADO_INVALIDO` | — | pendiente: fase 5 (T-040) |
| CA-RF-CLI-10-1 (+ ruta del comprobante y PDF) | `aceptacion/test_fase3_comprobantes.py` | escrita (duda 29) |
| CA-RF-CLI-10-2 | `aceptacion/test_fase3_comprobantes.py` | escrita |
| CA-RF-CLI-10-3 | `aceptacion/test_fase3_comprobantes.py` | escrita |
| CA-RNF-LEG-02-1 | `aceptacion/test_fase3_comprobantes.py` | escrita |
| CA-RF-CLI-13-1 | `aceptacion/test_fase3_notificaciones.py` | escrita |
| CA-RF-CLI-14-1 (compra completada, SSE `notificacion.nueva`, lectura, bandeja propia) | `aceptacion/test_fase3_notificaciones.py` | escrita (duda 30); función cancelada espera T-041 y reventa vendida T-040 |
| CA-RNF-USA-01-2, CA-RNF-COM-01-1, CA-RNF-SEG-03-2 | `e2e/pruebas/fase3-compra.spec.ts` | ambigua (duda 31); COM-01-1 en los tres motores solo con `KC_E2E_TODOS=1` |
| CA-RNF-USA-03-2 (flujo completo con teclado) | `e2e/pruebas/fase3-compra.spec.ts` | ambigua (duda 31) |
| CA-RF-SIS-03-4 | `e2e/pruebas/fase3-compra.spec.ts` | escrita (reemplaza la respuesta del pago con el `503` de E07 §6.3) |
| CA-RF-CLI-12-1 (sin conexión; el QR leído con `jsqr` es el `token_qr`) | `e2e/pruebas/fase3-compra.spec.ts` | ambigua (duda 31) |
| CA-RF-CLI-09-2, 09-3 (validación en puerta) | — | pendiente: fase 4 (T-032) |
| T-029 informe de carga "antes" (prueba 4.1 de V01 con una réplica) | `carga/generador/`, `docs/evidencias/carga/antes.md` | **hecha** el 2026-11-15 (ver la sesión de T-029 más abajo) |
| INV-04 a INV-09 | `invariantes/INV-*.sql` (ya escritas) | se exigen además en cada fila de la matriz con `GET /api/prueba/invariantes` |

Corrección de una prueba de la fase 2: `test_CA_RF_CLI_05_3_delete_libera_de_inmediato` apartaba `E-1, E-2, E-3` y dejaba solo `E-4`; el servidor respondía, con razón, `ASIENTO_AISLADO` (E09 §3.1). Ahora usa `E-5, E-6, E-7` y pasa. Era un error de la prueba, no del código.

### Resultado de la ejecución (2026-11-13, con T-001 a T-020 hechas y la fase 3 sin empezar)

- `make probar-aceptacion` (completa, 13 min): 136 pasan, 2 se omiten, 93 fallan; además 21 `ERROR` en el cierre de las filas F (el accesorio que exige el cuadre llama a `GET /api/prueba/cuadre-dinero`, que da `404`: son las mismas pruebas que ya fallaron, no fallos nuevos).
- **Fase 3 (83 pruebas): 82 fallan, 1 se omite (métrica, duda 26), 0 pasan.**
  - **Fallan porque aún no está implementado (82):** `POST /compras` da `404` (T-023) en 60 pruebas; `POST /api/prueba/compras-completadas` da `404` (T-023) en 19; `GET /entradas/llaves-publicas` da `404` (T-022) en 1; los trabajos `conciliar_pagos`, `procesar_reembolsos`, `emitir_comprobantes` y `enviar_correos` dan `404` (T-024 a T-027), y por eso F21 y CA-RF-FIN-01-1 agotan su espera; `GET /yo/notificaciones` da `404` (T-027) en 1.
  - **Fallan porque el código está mal: 0.** Hubo un fallo por la elección de asientos de una prueba nueva (`test_E08_3_canal_de_una_compra_ajena…` dejaba solo `J-5`); se corrigió y ahora falla por `404` de `POST /compras`.
- Fallos fuera de la fase 3 (11): los 5 ya conocidos de las fases 0 y 1, `05_3` (prueba corregida; ahora pasa) y 5 de la fase 2 que esperan rutas de tareas posteriores (`compras-completadas` y `POST /compras` T-023; bloqueos T-042; notificación T-027; auditoría T-046).
- `make probar-e2e` de la fase 3 (`fase3-compra.spec.ts`, Chromium): 4 fallan, todas por "aún no implementado". La compra en 5 pantallas y la de teclado ya recorren el paso 1 (sede, día, horario, "Elegir asientos") y el paso 2 (mapa y "Apartar"), pero la web no pasa a `/compra/entradas` (paso 3, T-028). SIS-03-4 y CLI-12-1 fallan al preparar los datos (`POST /compras` y `compras-completadas` dan `404`). La cabecera CSP falta (la pone el `proxy` completo, T-039); se comprueba al final de la prueba para no tapar el resto.
- `make invariantes`: pasa. INV-04 a INV-10, INV-13, INV-14 e INV-18 se omiten porque sus tablas aún no existen.
- **T-029 (informe de carga "antes"): pendiente de ejecución.** No se corrió en esta sesión. Hace falta la fase 3 terminada (T-028) y el generador de carga de V01 §4.1 en `pruebas/carga/`, que aún no existe.

### Dudas y notas de la fase 3

20. **CA-RF-CLI-07-2 y CA-RF-CLI-26-2 (montos):** con la semilla no se puede armar una compra de más de S/ 700 ni de más de S/ 2 000: 10 asientos (RN-10) al techo más alto (52,50, prime, V03 §3.4) suman 525,00. Las pruebas bajan `yape_max_cargo_centimos` y `boleta_monto_dni_centimos` a 1 000 (S/ 10) con `PUT /admin/parametros` y después los devuelven. Por la caché de parámetros (duda 4) esperan 11 s fijos tras cada cambio. Pido corregir el criterio o la semilla.
21. **CA-RF-SIS-03-3 "`error_500` una sola vez":** E08 §5.4 no tiene un modo de una sola vez. Se usa `error_500` con `duracion_seg: 1`, que es menor que los reintentos de E09 §5.4 (0,5 s y 1,5 s). Pido un modo "una vez" o un número de respuestas.
22. **Cortacircuitos (E09 §5.4):** no dice si los 30 s de "abierto" corren con el reloj de negocio o con el real (E03 §7.4). CA-RF-SIS-03-2 espera 31 s reales.
23. **CA-RF-SIS-01-3 "la misma respuesta":** no se fija si se repite la respuesta guardada o si se recalcula (en ese caso `comprobantes` puede haber cambiado). Se comparan `id`, `estado`, `total`, `codigo`, las entradas y el intento.
24. **CA-RF-CLI-08-2, nota de crédito:** una compra que pasa por `reembolsando` nunca llegó a `completada`, así que no tuvo boleta (E08 §1.2: la crea `compra.completada`). E09 §17.1 emite la nota de crédito "sobre el comprobante de la compra", y el simulador (E08 §5.5) rechaza una nota sin `documento_afectado`. El criterio pide la nota igual. Se prueba como está escrito, en una prueba aparte.
25. **`conciliar_pagos` paso C (E09 §5.7) y el reloj:** "cargos aprobados de los últimos 15 min" se calcula con el reloj de negocio, pero el simulador fecha los cargos con el reloj real (V03 §2). Con el reloj de prueba adelantado más de 15 min, un cargo desconocido no se vería. F21 corre primero en su archivo y CA-RF-FIN-01-1 reinicia el escenario. Pido aclarar con qué reloj se consulta la pasarela.
26. **`kc_avisos_firma_invalida_total` (CA-RF-SIS-02-1):** las métricas salen por OTLP (E11 §6) y no hay ruta de caja negra para leerlas. La prueba se omite salvo que exista `KC_URL_PROMETHEUS`. Se verifica a mano en Grafana (perfil `obs`).
27. **Pago sin `Idempotency-Key`:** E07 §1 dice que es obligatoria, pero no fija el código de error. La prueba espera `VALIDACION`.
28. **CB-29 "exactamente 120 min":** el desfase del reloj es entero y el reloj sigue corriendo, así que la prueba se acerca al límite con 1 s de precisión: entre 1,5 y 0,5 s antes (se acepta) y entre 1 y 2 s después (`FUERA_DE_PLAZO`). Para probar el instante exacto haría falta poder congelar el reloj (`POST /reloj {fijo}`).
29. **Base imponible (CA-RF-CLI-10-1):** "base = total / 1,18 redondeado" no dice cómo se redondea. Se supone mitad hacia arriba al céntimo.
30. **`tipo` de las notificaciones de bandeja:** E08 no fija sus valores. Se acepta el nombre de la plantilla (`compra_completada`) o el del evento (`compra.completada`); para reembolsos se busca `reembols`.
31. **E2E (E12 §2, §7):** no se fijan los nombres de los controles de los pasos 3 y 4 ("Continuar", Yape, celular, código, "Pagar S/ …"), la ruta de "Mis entradas" ni cómo se expone el QR (se busca `role=img` con nombre "QR"). Los del paso 1 se tomaron de la pantalla ya hecha (combo "Sede", grupos "Día" y "Horario", enlace "Elegir asientos").
32. **F20 (`docker compose restart db`):** ninguna tarea de G01 la asigna. Queda para la fase 8 (caos, V01 §5).
33. **CA-RNF-COM-02-1, parte Doc:** la prueba de contrato del puerto y la regla de `import-linter` viven en `servidor/`, que la verificadora no abre. Quedan para revisión manual (por ejemplo, la salida de `make revisar`).
34. **CA-RF-SIS-03-1, "5 pagos fallidos":** E09 §5.4 no dice si cada reintento cuenta como una falla del cortacircuitos. Si cuenta, se abre en el segundo pago. La prueba solo exige que el sexto se rechace al instante sin llamar a la pasarela.
35. **F13 "avisos rechazados con `401`":** el simulador no expone el resultado de sus envíos. La prueba comprueba que la compra no cambia en 4 s reales y que luego la completa la conciliación.

## Sesión del 2026-11-15 — T-029, informe de carga "antes"

Rama `pruebas-t029` (fusionada en `main` con `--no-ff`). Solo se tocaron `pruebas/carga/`, `docs/evidencias/carga/` y este archivo.

### Estado de T-029: **hecha**

- Condición previa: T-028 está hecha según `avance/implementadora.md`. `cd pruebas && uv run pytest aceptacion -m "fase3 and not lento"`: **65 pasan, 16 fallan, 1 se omite, 5 `ERROR`** (cierre del cuadre tras `matar`). La compra feliz funciona con Yape y con tarjeta. Las 2 fallas de CA-RF-CLI-07-1 son de la prueba (duda 36). Las demás no están en el recorrido de la carga: avisos que reciben `200` donde la prueba espera `202`, la matriz F con `502` en `cuadre-dinero` tras `matar` (duda 117 de la implementadora), F16 (espera T-041), la nota de crédito (duda 24) y un cuadre con `cobros_sin_destino` en una fila F que falta revisar (duda 44).
- Generador: `pruebas/carga/generador/` (entorno `uv` propio en `pruebas/carga/pyproject.toml`: `aiohttp`, `uvloop`, `psutil`). Recorrido de V01 §4.1 con SSE (E08 §3.3), `Idempotency-Key`, mitad Yape y mitad tarjeta, y tokenización directa en el simulador. Mide por ruta, latencia de eventos (correlación por `(funcion_id, asiento_id, version)`), conexiones SSE por segundo, CPU del generador y `docker stats`.
- Corrida de humo (`--humo`, 20 recorridos): limpia después de corregir 4 errores del generador. (1) La ruta de la fila no existe: ahora se detecta y se usa `POST /api/prueba/pases`. (2) Las instantáneas seguían después de completar la compra: ahora se cierra el canal, como pide E08 §3.3, regla 6. (3) La correlación de eventos era solo por `asiento_id`, que se repite entre funciones. (4) El motivo de cierre del SSE estaba mal etiquetado.
- Configuración "antes" (la eligió el estudiante): `docker compose stop api-2` y un `proxy` con una copia de `nginx.conf` sin `api-2` (`pruebas/carga/antes/`). Restaurado al terminar. Sin micro-caché ni límite por origen (no existen hasta T-039). La agrupación de eventos no se pudo quitar (duda 37).
- Resultado: `docs/evidencias/carga/antes.md`; evidencia en `docs/evidencias/carga/2026-11-15-carga-sostenida-antes/`. Ningún umbral de rendimiento se cumple: errores 5,87 %, p95 del mapa 23,9 s, 4 925 compras completadas de 9 250 llegadas y como máximo 1 675 conexiones SSE. **Invariantes y cuadre correctos.** El primer componente saturado es la CPU de `api-1` (≈ 200 % con 2 procesos) a ≈ 250 peticiones/s; le sigue el pool de la base (`QueuePool limit of size 10 overflow 5`, 17 805 veces). La base no es el límite (53 % de CPU). El generador no fue el límite: p95 de 17 % de un núcleo por proceso.

### Cómo repetir la medición

```bash
docker compose stop api-2
docker compose -f docker-compose.yml -f pruebas/carga/antes/compose.antes.yml up -d --no-deps proxy
K=$(grep ^KC_CLAVE_PRUEBA= .env | cut -d= -f2-)
curl -sk -X POST https://localhost:8443/api/prueba/reinicio -H "X-KC-Clave-Prueba: $K" -H 'Content-Type: application/json' -d '{"escenario":"carga"}'
cd pruebas/carga && uv run python -m generador --salida ../../docs/evidencias/carga/<fecha>-carga-sostenida-antes && cd ../..
make invariantes
curl -sk https://localhost:8443/api/prueba/invariantes   -H "X-KC-Clave-Prueba: $K"
curl -sk https://localhost:8443/api/prueba/cuadre-dinero -H "X-KC-Clave-Prueba: $K"
docker compose up -d api-2 && docker compose up -d --no-deps --force-recreate proxy
```

- Corrida de humo (≈ 1,5 min): `cd pruebas/carga && uv run python -m generador --humo --salida /tmp/humo`.
- La medición "después" (V01 §4.7) usa el mismo generador sin el paso de una réplica, con `docker-compose.carga.yml` (T-039). El informe final va en `docs/evidencias/carga/antes-y-despues.md`.
- Para recalcular un resumen: `tar -xJf bruto.tar.xz` en la carpeta de la corrida y `uv run python -m generador.analisis <carpeta>`.

### Dudas nuevas

36. **CA-RF-CLI-07-1 (dos pruebas de `test_fase3_compras.py`) está mal escrita.** Tras completar la compra pide el mapa con el mismo cliente para ver `vendido`, pero el pase ya se consumió (S-40, E09 §5, `fila.liberar_cupo`) y la respuesta correcta es `403 PASE_REQUERIDO`. Es un error de la prueba, no del código. Hay que comprobar el mapa con otro cliente con pase. No se corrigió en esta sesión porque solo se podía escribir en `pruebas/carga/`.
37. **V01 §4.7 pide "antes" sin agrupación de eventos**, pero no hay parámetro ni opción para desactivarla sin tocar `servidor/`. La medición muestra que el servidor ya agrupa (p50 de 489 ms, mensajes con hasta 9 cambios). Hay que decidir si se acepta "antes" con agrupación, o si la implementadora expone una opción solo para `local` y `prueba`.
38. **La fila `general` (T-036) no existe todavía.** El turno se reemplazó por `POST /api/prueba/pases`. El generador lo detecta solo: después de T-036 usará `POST /filas/general/turnos` sin cambios.
39. **"Confirmar compra (tiempo propio)"** exige restar la duración del cargo tomada de la traza. Con la observabilidad apagada no se puede, y solo se informó la cota superior. ¿Se repite "después" con el perfil `obs` y muestreo al 10 %, que V01 §4 permite?
40. **E11 §2.3 (configuración de PostgreSQL) no está aplicada:** `log_min_duration_statement` vale `-1` (debería ser 200 ms) y no existe `infra/postgres/postgresql.conf`. Se reporta a la implementadora; sin eso no hay registro de consultas lentas en las pruebas de carga.
41. **V01 §4.1 no cuadra consigo mismo:** "≈ 48 peticiones en ≈ 4 min" y "SSE desde el mapa hasta terminar ≥ 2 000 simultáneas" con 500 llegadas/min exigirían tener el SSE abierto los 4 min completos. El generador usa navegación corta (≈ 30 s) y fase de mapa de ≈ 190 s, unas 42 peticiones. Pido fijar los tiempos del recorrido.
42. **"≥ 7 400 completadas en los 15 min"** no se puede medir desde fuera: no hay una ruta con la hora en que una compra pasó a `completada`. Se usó la hora del cargo en el simulador. Se sugiere un campo `completada_en` en la compra, o una ruta de apoyo.
43. **El generador espera sus respuestas** (cada usuario es secuencial). Con el sistema saturado, la carga ofrecida baja sola: se ofrecían ≈ 400 peticiones/s y se atendieron 244. Es lo que haría una persona, pero oculta la carga que no se llegó a ofrecer. Se informa así en `antes.md`.
44. **Fila F con `cobros_sin_destino`.** En la corrida de la fase 3 de esta sesión, una prueba de `test_fase3_fallas.py` terminó con el cuadre `ok: false` (`cobros_sin_destino` con un cargo de 360 céntimos). No se investigó porque está fuera de T-029. Queda para la próxima sesión de la verificadora.
