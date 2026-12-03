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

## Sesión del 2026-11-15 — Fase 4 de G01 (taquilla e ingreso, T-030 a T-035)

Rama `pruebas-fase-4` (fusionada en `main` con `--no-ff`). Solo se tocaron `pruebas/` (salvo `pruebas/carga/`) y este archivo.

### 0. Pendientes de sesiones anteriores

| Pendiente | Qué se hizo | Resultado |
|---|---|---|
| Duda 36 (CA-RF-CLI-07-1) | Las dos pruebas (`…pagar_con_yape…` y `…el_mapa_muestra_vendido…`) miran el mapa con **otro** cliente con pase (`_vendidos_para_otro`). F05 de `test_fase3_fallas.py` tenía el mismo error y se corrigió igual | `test_fase3_compras.py`: **22/22 pasan** |
| Duda 44 (`cobros_sin_destino`) | La fila es **F16**. La prueba lanza el pago en segundo plano con `despues_de_cobrar: demorar:5000` y aborta en `POST /admin/funciones/{id}/cancelacion` (`404`, T-041) **sin esperar el pago**; el cierre mide el cuadre mientras la compra sigue `iniciada` con su cargo ya hecho. En esta sesión salió con 2 500 céntimos (2 × 12,50); el de 360 de la sesión anterior es, con toda probabilidad, el mismo caso. **Error de la prueba**, no del código: ahora F16 espera su pago en un `finally` | F16 falla solo por el `404` de T-041; el cuadre queda bien |
| Duda 117 de la implementadora (`esperar_listo`) | Causa: `infra/nginx/nginx.conf` usa los valores por defecto del `upstream` (`max_fails=1`, `fail_timeout=10s`) y `keepalive`. Tras un `matar`, las conexiones reutilizadas hacia el proceso muerto fallan, nginx saca esa réplica 10 s y, si caen las dos, responde `502 no live upstreams`. Un `200` de `/salud/listo` no basta, porque nginx reintenta los `GET` en la otra réplica. `esperar_listo` exige ahora **11 s seguidos en `200`** (más que `fail_timeout`) y el cierre de cada fila de la matriz lo llama si la fila activó un `matar` | Antes: 9 a 17 fallos y hasta 16 `ERROR` por `502` en cascada. Después: **F17 y F18 pasan**, sin ningún `502` en dos corridas seguidas |

Matriz de fallas sin las lentas (`-m "fase3 and not lento" -k fallas`), tras las correcciones: **20 pasan, 3 fallan**; el cuadre es correcto en todas las filas.
- F16: aún no implementado (`404` de `POST /admin/funciones/{id}/cancelacion`, T-041).
- F09 (traza `a5264b412358bf617399137769c01f79`) y F13 (traza `28cdfa279be9cf96f046f90500b95df4`): `POST /compras/{id}/pagos` con la tarjeta `…0135` o `…0127` responde **`200 completada` en ≈ 0,5 s**, donde la prueba espera `202`. Ver duda 46: el reintento con la misma clave (E09 §5.4) recibe el cargo ya creado (E08 §5.2), así que la compra nunca llega a la conciliación que piden V01 §4.4 (F09, F13) y E08 §5.1 ("solo lo encuentra la conciliación"). Las pruebas no se cambiaron.
- F07 con `…0119`: el `202` llega a los 10 s pero ya trae la compra `completada` (el aviso entra al segundo). La prueba exigía `iniciada`/`en_proceso` en el cuerpo, una suposición suya que no está en el criterio. Ahora acepta los dos cuerpos (duda 45).

### Qué se añadió

- `kc/caja.py` (`Caja`): sesión de cajero por `POST /api/prueba/sesiones-personal`; abrir, consultar y cerrar el turno; apartar y comprar con el canal deducido por el rol; efectivo con `monto_recibido`; Yape o tarjeta tokenizando en el simulador; búsqueda por código; cancelación, reembolso `pendiente_en_taquilla` y su pago en efectivo; regularización. Recuerda los apartados que crea y los libera al cerrar: hay un solo cajero por sede (V03 §3.5) y un turno abierto por cajero.
- `kc/ingreso.py`: `Lector` (registro del dispositivo, funciones del día, manifiesto, validación en línea de `ingreso`, `salida` y `reingreso`, validaciones hechas sin conexión, sincronización, latidos y reloj lógico híbrido de E02 §14), aforo y lectores del supervisor. `Almacen` compra segmentos enteros de una fila al empezar cada archivo: la web deja de vender `fn_ingreso` y `fn_m18` a los 10 min del reinicio (RN-06).
- `kc/qr.py`: `con_carga_alterada` y `firmado_con_otra_llave` (par Ed25519 propio con el `kid` existente, V03 §4).
- `kc/compras.py`: `esperar_listo` estable, `hubo_matar`.
- Marcador `fase4` en `pyproject.toml`.
- Aceptación: `test_fase4_caja.py`, `test_fase4_taquilla.py`, `test_fase4_ingreso.py`, `test_fase4_sincronizacion.py`, `test_fase4_aforo.py` (81 pruebas).
- E2E: `apoyo-fase4.ts`, `fase4-taquilla.spec.ts`, `fase4-lector.spec.ts`, `fase4-aforo.spec.ts`.
  - **Cámara simulada:** un lienzo hace de cámara. `addInitScript` cambia `getUserMedia` por `canvas.captureStream()`, y `window.__kcCamara.mostrar(png)` cambia el QR en cada lectura. En Chromium existe `--use-file-for-fake-video-capture`, pero admite un solo archivo por proceso y cada lectura necesita otro QR. El lienzo sirve igual en **Firefox y WebKit** (los dos tienen `captureStream`), y `grantPermissions(['camera'])` se ignora donde no existe (Firefox). **No se corrió en Firefox ni en WebKit** (ver la nota de navegadores en memoria: WebKit solo en Docker).
  - **Imagen del QR:** no hay ningún codificador QR entre las dependencias, y agregar `qrcode` no se pudo en esta sesión (instalarlo queda a decisión del estudiante). La imagen la dibuja la propia web del cliente en "Mis entradas" (E12 §7). Para un token falsificado, la prueba cambia `token_qr` en la respuesta interceptada, con el service worker bloqueado en ese contexto para que la intercepción aplique. Cada imagen se verifica con `jsqr`: debe decir exactamente el token pedido.

Notas de diseño de las pruebas:
- Las pruebas del lector **no mueven el reloj de prueba** (V03 §2) y usan `fn_ingreso`.
- Las que mueven el reloj usan `fn_normal` o `fn_prime` y van al final de su archivo: RN-36, la entrada anulada, 7.2, CA-RF-SUP-01-2 y la regularización tras el cierre del ingreso. Las que reinician el escenario van detrás de ellas: CA-RF-SUP-02-1, la regularización con diferencia 0 y CA-RNF-REN-04-1.
- Los asientos están en el borde de un segmento o son segmentos enteros, para no activar RN-11.

### Criterio → prueba → estado

"Espera T-0xx" = la prueba también usa una ruta de una tarea posterior a la fase 4. Todas fallan hoy porque T-030 a T-035 aún no están hechas (ver el resultado).

| Criterio | Archivo | Estado |
|---|---|---|
| CA-RF-TAQ-01-1 | `aceptacion/test_fase4_taquilla.py` | escrita |
| CA-RF-TAQ-01-2 (+ CB-08: el cajero ve `apartado`), en los dos sentidos | `aceptacion/test_fase4_taquilla.py` | escrita |
| CA-RF-TAQ-01-3 `ASIENTO_AISLADO` | `aceptacion/test_fase4_taquilla.py` | escrita |
| CA-RF-TAQ-01-3 `LIMITE_ASIENTOS` (11 asientos; mismo código en los dos canales) | `aceptacion/test_fase4_taquilla.py` | ambigua (duda 16) |
| CA-RF-TAQ-01-4 `fn_empezada` y `fn_tardia` (CB-19, RN-06) | `aceptacion/test_fase4_taquilla.py` | escrita |
| Permisos por sede: cajero de LOL contra `fn_cusco` (mapa, apartar, buscar y regularizar → `SIN_PERMISO`) | `aceptacion/test_fase4_taquilla.py` | escrita |
| CA-RF-TAQ-02-1 (vuelto 14,00; movimiento `venta` visto en el arqueo) | `aceptacion/test_fase4_taquilla.py` | escrita |
| CA-RF-TAQ-02-2 web con `efectivo` → `VALIDACION` | `aceptacion/test_fase4_taquilla.py` | escrita (**pasa**) |
| CA-RF-TAQ-02-2 `monto_recibido` menor al total → `VALIDACION` (sin movimiento; luego se paga bien) | `aceptacion/test_fase4_taquilla.py` | escrita |
| CA-RF-TAQ-03-1 (QR verificado con la llave pública; `GET /taquilla/compras?codigo=`; `GET /entradas/{id}`) | `aceptacion/test_fase4_taquilla.py` | escrita |
| CA-RF-TAQ-04-1 | `aceptacion/test_fase4_caja.py` | escrita |
| CA-RF-TAQ-04-2 (RN-46; reembolso en efectivo de 18,00, CB-30) | `aceptacion/test_fase4_caja.py` | ambigua (duda 51) |
| CA-RF-TAQ-04-3 `VALIDACION` sin motivo, `-6.00`, notificación a finanzas | `aceptacion/test_fase4_caja.py` | escrita |
| CA-RF-TAQ-04-3 registro `caja.turno_cerrado` en auditoría | `aceptacion/test_fase4_caja.py` | escrita; espera T-046 (`GET /admin/auditoria`) |
| CB-65 cierre con un apartado activo → `ESTADO_INVALIDO` | `aceptacion/test_fase4_caja.py` | escrita |
| RN-27 reembolso en efectivo pagado una sola vez; compra `reembolsada` | `aceptacion/test_fase4_caja.py` | escrita |
| CA-RF-TAQ-06-1 (RN-26) | `aceptacion/test_fase4_taquilla.py` | escrita (la cuenta nula se lee de `cuenta_id`, ausente o `null`) |
| RN-17 regularización 5,50 (entrada `adulto`, `precio` 12,50, `d & 1 = 0` en el QR, boleta de 5,50, `efectivo_esperado` +5,50) | `aceptacion/test_fase4_taquilla.py` | escrita |
| RN-17 "el turno muestra un movimiento `diferencia_tarifa`" | `aceptacion/test_fase4_taquilla.py` | ambigua (duda 47) |
| RN-17 adulto, `usada` y sin turno → `ESTADO_INVALIDO` / `TURNO_CAJA_REQUERIDO`; tras el cierre del ingreso → `VENTA_CERRADA` | `aceptacion/test_fase4_taquilla.py` | escrita |
| RN-17 cortesía → `ESTADO_INVALIDO` | `aceptacion/test_fase4_taquilla.py` | escrita; espera T-042 (`POST /admin/cortesias`) |
| RN-17 / E09 §17.3 diferencia 0 → `200 entrada` sin compra | `aceptacion/test_fase4_taquilla.py` | ambigua (duda 52) |
| E10 §2.2 MFA del personal (cajero y personal de ingreso sin TOTP → `MFA_REQUERIDO`) | `test_fase4_caja.py`, `test_fase4_ingreso.py` | escrita |
| E10 §4 sin `caja.operar` / `ingreso.validar` / `aforo.ver` → `SIN_PERMISO` | `test_fase4_caja.py`, `test_fase4_ingreso.py`, `test_fase4_sincronizacion.py`, `test_fase4_aforo.py` | escrita |
| E07 §8 dispositivo (repetirlo no duplica), funciones del día (ventana de ±30 min; 6 h), manifiesto (todas las entradas, parámetros, llaves, sin datos personales; otra sede → `SIN_PERMISO`) | `aceptacion/test_fase4_ingreso.py` | escrita |
| CA-RF-ING-01-1 | `aceptacion/test_fase4_ingreso.py` | escrita |
| CA-RF-ING-01-2 usada, `OTRA_FUNCION` (`fn_m18`), `OTRA_SEDE` (`fn_cusco`), `FUERA_DE_HORARIO` (`fn_normal`) | `aceptacion/test_fase4_ingreso.py` | escrita; la sala correcta en `OTRA_FUNCION`, ambigua (duda 53) |
| CA-RF-ING-01-2 anulada (se cancela `fn_normal` y se adelanta el reloj) | `aceptacion/test_fase4_ingreso.py` | escrita |
| CA-RF-ING-01-2 en reventa | `aceptacion/test_fase4_ingreso.py` | escrita; espera T-040 (`POST /reventas`) |
| CA-RF-CLI-09-2 (carga alterada; firmado con otra llave) + `QR_ILEGIBLE` | `aceptacion/test_fase4_ingreso.py` | escrita |
| CA-RF-CLI-09-3 (+ CB-41 en otra puerta) | `aceptacion/test_fase4_ingreso.py` | escrita |
| E07 §8.2 mismo `id` repetido: mismo resultado, sin efecto en el aforo | `aceptacion/test_fase4_ingreso.py` | escrita |
| CA-RF-ING-04-1, 04-2 (CB-47, RN-37) | `aceptacion/test_fase4_ingreso.py` | escrita |
| CA-RF-ING-05-1 | `aceptacion/test_fase4_ingreso.py` | escrita |
| RN-36 (31 min antes, 30 min antes, 31 min después; bordes con 5 a 15 s de margen) | `aceptacion/test_fase4_ingreso.py` | escrita |
| 7.2 (`vencer_entradas`; la `usada` sigue `usada`) | `aceptacion/test_fase4_ingreso.py` | escrita |
| CA-RNF-REN-04-1 parte en línea (200 validaciones seguidas: 146 ingresos y 54 salidas; p99 ≤ 1 s) | `aceptacion/test_fase4_ingreso.py` | escrita (`lento`; duda 54) |
| CA-RF-ING-02-1, 02-2 (+ CB-45 cortada a la mitad) | `aceptacion/test_fase4_sincronizacion.py` | escrita |
| CA-RF-ING-02-3 (+ RN-39: aceptada sin red de una entrada ya usada en línea → `duplicada`) | `aceptacion/test_fase4_sincronizacion.py` | escrita |
| CA-RF-ING-02-4 (CB-43) | `aceptacion/test_fase4_sincronizacion.py` | escrita |
| E09 §10.3 rechazada sin red solo se registra; salida y reingreso sin red mueven el aforo; INV-16 | `aceptacion/test_fase4_sincronizacion.py` | escrita |
| CA-RF-SUP-02-1 (CB-49) | `aceptacion/test_fase4_sincronizacion.py` | ambigua (duda 48) |
| CA-RF-SUP-01-1 (3 `aforo.actualizado` con `dentro` 1, 2, 3; `GET /sedes/{LOL}/aforo` con `dentro: 3`; INV-16) | `aceptacion/test_fase4_aforo.py` | escrita |
| CA-RF-SUP-01-2 (Prime: 54 → una `aforo.alerta` y una notificación; 55 → ninguna más) | `aceptacion/test_fase4_aforo.py` | escrita (duda 55) |
| CA-RF-SUP-01-3 (+ SSE `aforo:<LOL>` → `403 SIN_PERMISO`; quién ve el aforo según E10 §4) | `aceptacion/test_fase4_aforo.py` | escrita |
| T-031 venta en efectivo completa y cierre de caja | `e2e/pruebas/fase4-taquilla.spec.ts` | ambigua (duda 49) |
| CA-RF-ING-01-3 sin red: vigente, segunda lectura, firma inválida, ≤ 1 s cada una; sincroniza al volver la red | `e2e/pruebas/fase4-lector.spec.ts` | ambigua (duda 49) |
| CA-RF-ING-01-3 sin red: anulada del manifiesto | `e2e/pruebas/fase4-lector.spec.ts` | ambigua (dudas 49 y 50); espera T-040 |
| CA-RF-ING-01-4 (CB-42; el manifiesto se intercepta para quitar la entrada "anterior") | `e2e/pruebas/fase4-lector.spec.ts` | ambigua (duda 49) |
| CA-RF-ING-05-2 (CB-48) | `e2e/pruebas/fase4-lector.spec.ts` | ambigua (duda 49) |
| CA-RNF-REN-04-1 parte del lector (cada decisión ≤ 1 s) | `e2e/pruebas/fase4-lector.spec.ts` | escrita, dentro de CA-RF-ING-01-3 y 01-4 |
| T-035 el aforo cambia en pantalla al validar | `e2e/pruebas/fase4-aforo.spec.ts` | ambigua (duda 49) |
| Vitest "tabla de decisión sin conexión completa" (T-034) | — | de la implementadora (`web/`), no de caja negra |

### Resultado de la ejecución (2026-11-15, con T-001 a T-029 hechas y la fase 4 sin empezar)

- **Aceptación de la fase 4** (`-m fase4`, 81 pruebas, 1 min): **2 pasan, 17 fallan, 62 `ERROR`** (los `ERROR` son la preparación de cada archivo, que ya llama a rutas de la fase 4).
  - **Fallan porque aún no está implementado (79):** todos con `404 NO_ENCONTRADO`. 46 en `POST /ingreso/dispositivos` (T-032; tapa también T-033) y 33 en `/taquilla/turnos` y `/taquilla/turnos/actual` (T-030). La preparación anterior (compras con `compras-completadas`, almacenes de entradas, sesiones de personal) ya funciona.
  - **Pasan:** CA-RF-TAQ-02-2 en la web (`efectivo` → `VALIDACION`, ya hecho en T-023) e INV-16 (en vacío: aún no hay validaciones).
  - **Fallan porque el código está mal: 0.**
- **E2E de la fase 4** (Chromium, 6 pruebas): **6 fallan, todas por "aún no implementado".** `/taquilla`, `/puerta` y `/gestion` son marcadores ("todavía no está disponible"; T-031, T-034, T-035); `GET /taquilla/turnos/actual` da `404` (T-030); `POST /reventas` da `404` (T-040). La preparación del lector sí funciona: compra las entradas, y el "pintor" genera y verifica con `jsqr` todas las imágenes QR (también la falsificada). TypeScript compila.
- **Regresión de la fase 3** (`-m "fase3 and not lento"`, 9 min): **71 pasan, 10 fallan, 1 se omite, 0 `ERROR`.** Antes de esta sesión eran 65, 16, 1 y 5.
  - Aún no implementado (2): F16 (T-041) y CA-RF-FIN-01-1 (`GET /admin/conciliacion/diferencias`, T-046).
  - Por la duda 46 (6): F09 y F13, más CA-RF-SIS-02-1 (×2), SIS-02-2 y CA-RNF-FIA-02-2. Estas usan una tarjeta cuyo pago debería quedar sin resolver, y el reintento con la misma clave lo deja `completada` antes de que el aviso o la conciliación actúen.
  - Intermitente (1): F03 (duda 57).
  - Las otras dos de SIS-02-1 (`t` de hace 10 min, cuerpo alterado) fallan igual que la primera, por el `200` del pago.
- **`make invariantes`:** pasa, con 0 violaciones. Se omiten INV-13, INV-14 e INV-18 porque faltan tablas de tareas posteriores (`oferta_reventa`, `cortesia`, `validacion`).
- **Sin ejecutar:** la E2E en Firefox y WebKit (`KC_E2E_TODOS=1`) y la medición de CA-RNF-REN-04-1 contra rutas reales (falla en la preparación hasta T-032).

### Cómo se corre cada parte

| Qué | Comando |
|---|---|
| Aceptación de la fase 4 | `cd pruebas && uv run pytest aceptacion -m fase4` (sin la de rendimiento: `-m "fase4 and not lento"`) |
| Un archivo | `cd pruebas && uv run pytest aceptacion/test_fase4_ingreso.py` (cada archivo reinicia el escenario y compra sus entradas al empezar; tarda unos 20 s antes de la primera prueba) |
| E2E de la fase 4 | `cd pruebas/e2e && pnpm exec playwright test fase4` (o `make probar-e2e` para todas). Tres motores: `KC_E2E_TODOS=1` |
| Matriz de fallas | `cd pruebas && uv run pytest aceptacion -m "fase3 and not lento" -k fallas` (unos 5 min; cada `matar` espera 11 s de estabilidad) |
| Invariantes | `make invariantes` |

Las pruebas de `fn_ingreso` y `fn_m18` deben terminar antes de 40 min tras el reinicio de su archivo: después se cierra la ventana de ingreso.

### Dudas nuevas

45. **F07 (tarjeta `…0119`, V01 §4.4: "`202` y luego `completada` por el aviso").** El simulador aprueba el cargo al instante y solo demora la respuesta HTTP 30 s. Según E08 §5.3, el aviso sale ≈ 1 s después de resolverse el cargo, o sea antes de los 10 s del servidor. Resultado: el `202` llega con la compra ya `completada`. E07 §6.3 describe el `202` "con `estado: iniciada` y `pago.estado: en_proceso`". La prueba acepta los dos cuerpos y sigue exigiendo el `202`. Pido aclarar si el `202` debe devolver el estado del momento (como hoy) y si F07 debe probar "completada por el aviso" con un aviso que llegue después de la respuesta.
46. **F09 y F13 no llegan a la conciliación (posible error del simulador o del diseño).** Con `…0135` ("la conexión se corta sin respuesta y no se envía aviso: solo lo encuentra la conciliación", E08 §5.1) y con `…0127` ("respuesta `500`"), el servidor reintenta con la misma clave a los 0,5 s, como manda E09 §5.4. El simulador le devuelve el cargo ya creado (`200`, E08 §5.2), y la compra queda `completada` en ≈ 0,5 s. Así F09 ("por la conciliación"), F08 ("por el aviso") y F13 ("`completada` por la conciliación") no prueban lo que dicen. Pruebas: F09 `POST /compras/{id}/pagos` → `200 completada` (traza `a5264b412358bf617399137769c01f79`); F13 → `200 completada` (traza `28cdfa279be9cf96f046f90500b95df4`). Para mí, el simulador debería cortar la conexión (`…0135`) o responder `500` (`…0127`) también en los reintentos de ese cargo, como describe E08 §5.1; la otra lectura es que V01 §4.4 debe cambiar. **No se ajustaron las pruebas.**
47. **RN-17, "el turno muestra un movimiento `diferencia_tarifa` de 5,50".** El `turno` de E07 §11 no tiene lista de movimientos ni un campo para la diferencia de tarifa: solo `ventas`, `reembolsos_efectivo` y `efectivo_esperado` (E09 §17.2 suma `diferencia_tarifa` al efectivo esperado). La prueba exige `efectivo_esperado` +5,50 y busca el texto `diferencia_tarifa` con `5.50` en cualquier parte del turno. Pido fijar el campo (por ejemplo, `diferencias_tarifa` o `movimientos: [{tipo, medio, monto}]`).
48. **CA-RF-SUP-02-1, "sin latido por 61 s".** E07 §8 no dice si los 60 s de `en_linea` corren con el reloj de negocio o con el real. La prueba adelanta el reloj 61 s y, si con eso no basta, espera hasta 61 s reales desde el último latido. El criterio se exige igual. Tampoco se dice si un lector registrado que nunca mandó latido cuenta para `conteo_completo`; la prueba usa un escenario propio para no depender de eso.
49. **Pantallas de la fase 4 (E12 §3, §8).** No están fijados ni la ruta ni los nombres de los controles de taquilla, puerta y aforo, y hoy `/taquilla`, `/puerta` y `/gestion` son marcadores ("todavía no está disponible"). Suposiciones de las E2E:
    - **Taquilla:** "Fondo inicial", "Abrir turno"; función con "Sala 5"; el mismo mapa accesible que la web ("Fila A, asiento 1, …"); radio "Efectivo", "Monto recibido", "Cobrar"; código `KC-…`, "Vuelto" y un QR (`role=img`, nombre con "QR") por entrada; "Cerrar turno", "Efectivo contado", texto "cerrado".
    - **Lector:** `/puerta`; "Nombre" + "Registrar"; casilla con "Sala 5"; botón "Empezar" (o "Abrir lector", "Leer", "Continuar", "Listo"); textos de E12 §8: "ADELANTE", "YA USADA", firma inválida, "desconocida o supervisor", "anulada", "Verificar DNI o documento", "En línea", "Sin conexión · N pendientes"; el resultado se cierra solo o al tocarlo.
    - **Aforo:** `/gestion` con un enlace "Aforo"; una fila o tarjeta con "Sala 5" y su `dentro`.

    La implementadora puede tomar estos nombres o fijar otros; en ese caso se ajustan los selectores, no los criterios.
50. **Entrada anulada de `fn_ingreso` (CA-RF-ING-01-3 en el navegador).** Sin mover el reloj (V03 §2), la única forma de anular una entrada de una función que inicia en 10 min es revenderla: la cancelación cierra 120 min antes (RN-27). Por eso esa parte espera T-040. Sugiero que V03 agregue a `fn_ingreso` una entrada anulada en la semilla, o una ruta de apoyo para anular una entrada.
51. **CA-RF-TAQ-04-2, `ventas.efectivo = 54,00` con un reembolso de 18,00.** Se supone que `ventas` es bruto (incluye la venta que luego se reembolsó) y que el reembolso solo va en `reembolsos_efectivo`. Así cuadran los 236,00 del criterio.
52. **Regularización con diferencia 0 (E09 §17.3).** Con la semilla no existe un tipo no adulto que cueste lo mismo que el adulto. La prueba crea un tipo `promo` con 0 % de descuento (E07 §13 no prohíbe el 0 %; se le da `documento_texto`). Si un tipo con 0 % no debe aceptarse, la rama "diferencia 0" no se puede alcanzar y sobra en E09.
53. **`OTRA_FUNCION` "indica sala y hora correctas" (E09 §10.1).** E07 §8.2 no dice en qué campo. La prueba espera `entrada.sala_numero` de la función de la entrada (6 para `fn_m18`).
54. **CA-RNF-REN-04-1 en línea:** versión de 200 validaciones (146 ingresos, que son todas las butacas de `fn_ingreso` salvo las de silla de ruedas y sus acompañantes, y 54 salidas), una tras otra; el p99 de 200 muestras es casi el máximo. La de 500 queda para la carga de la fase 8.
55. **CA-RF-SUP-01-2:** no hay en la semilla una función Prime con la ventana abierta. Se usa `fn_prime`, adelantando el reloj hasta 10 min antes de su inicio. La alerta sale por el outbox (`aforo.umbral_alcanzado`): la prueba fuerza `despachar_outbox` y espera 10 s. V03 §6 no fija el tiempo máximo de la alerta.
56. **Proxy y `matar` (duda 117 de la implementadora).** Con `max_fails=1` y `fail_timeout=10s` por defecto, cada `matar` deja la API sin réplicas durante unos 10 s (`502 no live upstreams`), aunque `/salud/listo` de cada contenedor ya responda. Las pruebas lo esperan. Para RNF-FIA-05 quizá convenga `max_fails` mayor, `proxy_next_upstream` para errores de conexión o un chequeo activo. Lo decide la implementadora (T-039).
57. **F03 intermitente.** En la regresión completa terminó con `D-14` y `D-15` `vendido` donde se esperaba `libre`. En las dos corridas de la matriz sola, pasó. La prueba activa `sin_avisos` y `despues_de_cobrar: matar:una_vez`, avanza 601 s y ejecuta `expirar_apartados`. Si el `matar` no llega a tumbar el proceso antes de emitir (por ejemplo, porque el reintento de E09 §5.4 o la otra réplica atienden), la compra se completa y el criterio no se puede comprobar. Hace falta repetirla con el registro de `api` para ver si el proceso murió; no se clasifica todavía como error del código.

**Lo que quedó sin escribir:** la prueba Vitest de la tabla de decisión sin conexión (T-034) es de la implementadora. `ASIENTO_YA_INGRESADO` y `ENTRADA_VENCIDA` sin conexión no tienen criterio CA propio y no se probaron. El correo a `correo_entrega` de una venta de taquilla (E08 §2, regla 1) tampoco tiene criterio en estas filas.

## Sesión del 2026-11-16 — Fase 5 de G01 (fila y preventa, T-036 a T-039)

Rama `pruebas-fase-5` (fusionada en `main` con `--no-ff`). Solo se tocaron `pruebas/` (salvo `pruebas/carga/`) y este archivo. Estado del sistema: `main` en 68c6f65 (fase 4 cerrada; T-036 a T-039 sin empezar).

### 0. Pendientes

#### a. Fase 4 contra el código ya hecho

**Aceptación** (`-m fase4`, 81 pruebas): **77 pasan, 4 fallan**.

| Prueba | Clasificación |
|---|---|
| CA-RF-TAQ-04-3, registro `caja.turno_cerrado` (`GET /admin/auditoria` → 404) | aún no implementado: T-046 |
| CA-RF-ING-01-2 `ENTRADA_EN_REVENTA` (`POST /reventas` → 404) | aún no implementado: T-040 |
| RN-17 cortesía (`POST /admin/cortesias` → 404) | aún no implementado: T-042 |
| CA-RF-CLI-09-2 carga alterada (`aceptada`) | **la prueba estaba mal** (duda 143 de la implementadora): con `fn_ingreso` (APT) una entrada adulto ya trae `t="AD"`, `d=0` (E09 §9.1), así que la "alteración" daba el mismo token. Ahora cambia la tarifa de verdad (`AD`↔`AM` y el bit 0 de `d`) y comprueba que el token sea distinto. **Pasa** |

**E2E** de la fase 4 (6 pruebas por motor):

| Prueba | Chromium | Firefox | WebKit (Docker) |
|---|---|---|---|
| T-031 venta en efectivo y cierre | ✔ | ✔ | ✔ |
| T-035 aforo cambia al validar | ✔ (tras corregir el selector) | ✔ | ✔ |
| CA-RF-ING-01-3 vigente, segunda lectura, firma inválida, sincroniza | ✔ ×4 | ✔ ×6 | ✔ ×4 |
| CA-RF-ING-01-3 anulada del manifiesto | ✘ T-040 | ✘ T-040 | ✘ T-040 |
| CA-RF-ING-01-4 emitida después / `ENTRADA_DESCONOCIDA` | ✔ ×4 | ✔ ×6 | ✔ ×4 |
| CA-RF-ING-05-2 franja de verificación | ✔ ×4 | ✔ ×6 | ✔ ×4 |

Vueltas del lector: Chromium 1 + 3 (`--repeat-each=3`), Firefox 1 + 5 (`--repeat-each=5`), WebKit 1 + 3. **Todas las pruebas vivas del lector pasaron en todas las vueltas** (Chromium 12/12, Firefox 18/18, WebKit 12/12). La única que falla es la anulada, por `POST /reventas` → 404 (T-040).

Selectores comparados con las pantallas reales (árbol accesible leído con Playwright, sin abrir `web/src`). Coinciden con las suposiciones de la duda 49: taquilla ("Fondo inicial", "Abrir turno", radios del grupo "Función" con "… Sala 5 · …", "Cobrar", "Cerrar turno"), puerta ("Nombre", "Registrar", casilla "Sala 5 · …", "Empezar") y gestión (enlace "Aforo", tabla "Aforo por función" con "Dentro / capacidad" = "0 / 150"). Solo se ajustaron selectores, nunca el criterio:
- taquilla: se elige el radio de la sala 5 dentro del grupo "Función"; se quitó la rama con un combo que se decidía con `isVisible()` (no espera);
- lector: el botón es exactamente "Empezar";
- aforo: se espera el enlace antes del clic (duda 177) y el conteo se busca como "N / 150". Buscar `\b1\b` podía coincidir con la hora de inicio. `textContent` junta las celdas ("0 / 1500 %"): por eso no lleva `\b` al final. Esto hizo fallar una corrida y se corrigió.

#### b. Duda 191 (WebKit)

Aplicado en `apoyo-fase4.ts` y `fase4-lector.spec.ts`:
- `permitirCamara`: `grantPermissions(['camera'])` solo en Chromium.
- `instalarCamara`: `getUserMedia` y `enumerateDevices` se reemplazan en `MediaDevices.prototype` y en la instancia.
- `mostrar`: el PNG se decodifica en Node con `pngjs`. La página recibe los píxeles RGBA y los pinta con `putImageData`, sin `createImageBitmap` ni Blob, así que no depende de la CSP.
- El tiempo de decisión (≤ 1 s) se mide desde que el QR está frente a la cámara. Pasar ≈ 400 KB de píxeles a la página no es parte de la decisión del lector.

Resultado: WebKit 12/12 en las pruebas vivas del lector (ver la tabla).

#### c. Duda 192 (Firefox)

**Causa encontrada; era de la prueba.** `abrirLector` hacía `registrar.isVisible({ timeout: 10_000 })`, que no espera (es lo mismo de la duda 177). Si el formulario de registro aún no se había dibujado (primera carga, en frío), la prueba se saltaba el registro, y la casilla "Sala 5" no aparecía nunca: es justo el síntoma reportado. Ahora espera a que aparezca el botón "Registrar" o la casilla. Después del cambio, Firefox pasó 18 de 18 (1 + 5 vueltas): no se reprodujo y no hubo traza que guardar.

#### d. Dudas de la implementadora que tocan las pruebas

| Duda | Decisión |
|---|---|
| 143 | Prueba mal; corregida (ver arriba) |
| 170 | Prueba mal: CA-RF-CLI-07-2 solo pide superar el máximo de Yape (S/ 10). El total exacto (18,00) dependía del día y la hora (V03 §3.4, sábado noche). Ahora exige `total > 10.00` |
| 177 | Prueba mal; corregida (espera el enlace) |
| 181 | La prueba CA-RF-ING-01-4 verifica el criterio con la decisión `(m + 1) s ≤ generado_en`: la "anterior y ausente" se compra minutos antes de la descarga y la "nueva", después. **Hay que fijarlo en el diseño:** E09 §10.2 compara `carga.m` (segundos enteros, E09 §9.1) con `generado_en` (con fracciones) |
| 182 | Coincide con el ejemplo de E12 §8 ("Verificar DNI: adulto mayor"). La prueba busca `verificar (dni|documento)`. Sin cambios |
| 183 | La prueba solo exige "YA USADA". E12 §8 muestra la hora ("YA USADA a las 7:12 p. m."), pero ni E07 §8.1 ni §8.2 la traen. **Hay que fijarlo en el diseño** (un campo `usada_en`, o el ejemplo sin la hora) |
| 191 | Prueba mal; corregida |
| 192 | Prueba mal; corregida (causa de arriba) |
| 161 a 169, 171 a 176, 178 a 180, 184 a 190 | No piden cambiar ninguna prueba de `pruebas/`. La 175 (la E2E de T-031 cerca de la medianoche de Lima) es cierta: `fn_ingreso` "en 10 min" cae al día siguiente después de las 23:50. Se anota, sin cambio |

#### e. Pruebas que esperaban T-036 y T-039

- **Fila `general` del generador de carga (duda 38):** detecta `POST /filas/general/turnos` por "≠ 404"; hoy da 404, así que sigue con `POST /api/prueba/pases`. Cuando exista la fila, la usará sin cambios. Pero en lugar de seguir las reglas 2 y 3 del cliente (E07 §5: consultar `GET …/estado` cada `sondeo_seg`), consulta `GET …/turnos/mio` cada `sondeo_seg` (duda 72). En `general` no importa, porque admite de inmediato. No se corrigió porque `pruebas/carga/` estaba fuera de alcance en esta sesión.
- **SSE sin pase con `PASE_REQUERIDO` (duda 15):** **pasa** desde T-018 (`test_fase2_apartados.py -k sin_pase`: 2 de 2). Verifica E08 §3.1 en `general`. La duda 15 queda cerrada. El mismo caso en `fn_preventa` está en CA-RNF-ESP-05-1.
- **CSP (CA-RNF-SEG-03-2, fase 3):** la E2E de la fase 3 sigue esperando la cabecera (T-039). En esta fase la cubre además `test_CA_RNF_SEG_03_1_toda_respuesta_trae_las_cabeceras_de_E10_8`, que compara la CSP directiva por directiva con E10 §8 en 11 respuestas (HTML, archivos, API 200/401/403/404/422 y SSE).

### 1. Qué se añadió

- `kc/fila.py`:
  - pedir turno, repetirlo y pedirlo desde otra sesión de la misma cuenta (`otra_sesion`: `POST /sesiones` con el mismo correo);
  - `GET …/turnos/mio`, `DELETE`, estado público y estado interno (`interno`, que acepta campos con números o con listas);
  - `posicion` y espera estimada (regla 1);
  - `esperar_admision` según las reglas 2 a 4 de E07 §5 (sondeo de `sondeo_seg` ± 1 s);
  - `clientes` (`POST /sesiones {cantidad, prefijo}` con un prefijo único);
  - `Medicion` (admisiones por lo que baja `en_espera`, con lo que sube `activos` como control) y `spearman`.
- `kc/preventas.py`:
  - crear, listar, modificar, cerrar y cambiar el ritmo como `gerente1`;
  - `funcion_con_preventa` (`POST /api/prueba/funciones` con `preventa`);
  - `funcion_prime` (una sola función de 60 butacas, LOL 9, desde el día 30);
  - `vender_filas` (filas enteras con pase directo y `compras-completadas`);
  - esperas de `abierta` y `en_preventa`.
- `kc/proxy.py`:
  - peticiones crudas sin `X-KC-Origen-Simulado`;
  - comprobación de las cabeceras de E10 §8 (la CSP por directiva);
  - estado de la micro-caché (duda 61);
  - TLS con una sola versión forzada. Baja el nivel de seguridad del cliente y distingue la alerta del servidor de un error del propio OpenSSL;
  - ráfagas de N peticiones por una conexión.
- `kc/http.py`: cada `Usuario` manda `X-KC-Origen-Simulado` con un valor propio, y `Apoyo` manda uno fijo (duda 58). Sin el perfil de carga se ignora.
- Marcador `fase5`. Aceptación: `test_fase5_fila.py` (11), `test_fase5_preventas.py` (8), `test_fase5_pase.py` (3), `test_fase5_proxy.py` (12). E2E: `fase5-fila.spec.ts` (2).

Reloj en cada prueba (el diseño no lo dice; duda 68):
- **La fila admite con el `tick` real** (cada 1 s) y con `ahora_ms` del reloj de negocio. Las mediciones (06-1, ESP-02-2, ESP-03-1, ESP-04-1) no mueven el reloj.
- **Mueven el reloj** y van al final de su archivo:
  - 06-4: 601 s;
  - 06-2: hasta `abre_en` + 1 s;
  - ESP-04-2: 481 s;
  - GER-10-1: 61 s.
- **Reinicia el escenario:** el cupo general reducido a 5.

### Criterio → prueba → estado

"Espera T-0xx" = la prueba o su preparación usa una ruta de esa tarea. Hoy todas las de la fase 5 fallan por "aún no implementado", salvo las indicadas.

| Criterio | Archivo | Estado |
|---|---|---|
| CA-RF-CLI-06-1 (`fn_preventa`, 30 clientes, ordinales crecientes, `posicion` baja) | `test_fase5_fila.py` | escrita; espera T-036 y T-037 (preventa de la semilla) |
| CA-RF-CLI-06-2 (200 en `antes_de_apertura`, 1 a 200 al abrir, \|ρ\| < 0,3, el que llega 1 s después > 200) | `test_fase5_fila.py` | escrita; espera T-036 y T-037 (duda 68) |
| CA-RF-CLI-06-3 (repetir, otra sesión, `turnos/mio`) en `general` y en `fn_preventa` | `test_fase5_fila.py` | escrita; T-036 (`general`) y T-037 |
| CA-RF-CLI-06-4 (601 s → `PASE_REQUERIDO` en mapa y apartar; ordinal > `seq`) en `general` y en `fn_preventa` | `test_fase5_fila.py` | escrita; T-036 y T-037 |
| CA-RF-CLI-06-5 sala de espera; aviso de agotado (E12 §6) | `e2e/pruebas/fase5-fila.spec.ts` | ambigua (duda 65); espera T-037 y T-038 |
| CA-RF-GER-10-1 (+ `ESTADO_INVALIDO` en `PATCH` tras abrir) | `test_fase5_preventas.py` | escrita (duda 70); espera T-037 |
| E07 §5 `ESTADO_INVALIDO` (función no `programada`; película con otra preventa viva) · E10 §4 cliente → `SIN_PERMISO` | `test_fase5_preventas.py` | escrita; espera T-037 |
| CA-RF-GER-10-2 (4 + 3 → `LIMITE_ASIENTOS`, `disponibles: 2`; con 2 se aparta) | `test_fase5_preventas.py` | escrita; espera T-037. Duda 16: cerrada (la implementadora confirmó `LIMITE_ASIENTOS` en los dos canales con 11 asientos; la cubre CA-RF-TAQ-01-3, que pasa) |
| E09 §3 regla 1, máximo por compra de la preventa | `test_fase5_preventas.py` | escrita; espera T-037 |
| CA-RNF-ESP-01-1 `general` admite de inmediato (+ `Cache-Control: public, max-age=1` del estado) | `test_fase5_fila.py` | escrita; espera T-036 |
| CA-RNF-ESP-01-1 cupo 5 → el sexto `en_espera` (devuelve el parámetro) | `test_fase5_fila.py` | ambigua (duda 66); espera T-036 |
| CA-RNF-ESP-02-1 | — | de Carga (prueba 4.2): solo anotado |
| CA-RNF-ESP-02-2 (54 a 66; tras `PUT …/ritmo` 120, 108 a 132; ritmo visible en ≤ 2 s) | `test_fase5_preventas.py` | escrita (`lento`, ≈ 2,5 min; duda 69); espera T-037 |
| CA-RNF-ESP-03-1 | `test_fase5_fila.py` | escrita; espera T-037 (preventa propia) |
| CA-RNF-ESP-04-1 (`agotada` en ≤ 3 s; `FILA_AGOTADA` 409) | `test_fase5_preventas.py` | escrita; espera T-037 |
| CA-RNF-ESP-04-1 "todo cliente lo ve en ≤ 10 s" | `e2e/pruebas/fase5-fila.spec.ts` | ambigua (duda 65); espera T-038 |
| CA-RNF-ESP-04-2 (`en_pausa`; nadie admitido, ni el primero con la cola vacía; al vencer el apartado, sin pausa) | `test_fase5_preventas.py` | escrita (duda 63); espera T-037 |
| CA-RNF-ESP-05-1 mapa, apartar, sugerencias, SSE (+ control con pase) | `test_fase5_pase.py` | escrita; espera T-037 (hoy `fn_preventa` da `VENTA_CERRADA`) |
| CA-RNF-ESP-05-1 comprar una reventa | `test_fase5_pase.py` | escrita; espera T-037 y T-040 |
| CA-RNF-ESP-05-2 (503 + `Retry-After` en turnos, `turnos/mio`, estado y mapa de `fn_preventa`; `general` sin pase ve el mapa) | `test_fase5_pase.py` | escrita (dudas 60 y 64); espera T-036 y T-037 |
| E07 §5 ámbito inexistente → `NO_ENCONTRADO`; sin turno → `NO_ENCONTRADO` | `test_fase5_fila.py` | escrita; espera T-036 |
| CA-RNF-OPE-06-1 micro-caché de `/cartelera` y cabecera de estado | `test_fase5_proxy.py` | ambigua (duda 61); espera T-039 |
| CA-RNF-OPE-06-1 `/assets/` `immutable`; `/yo/entradas` `no-store` | `test_fase5_proxy.py` | escrita; espera T-039 (hoy `/assets/` sin `Cache-Control`) |
| E11 §8 `index.html` `no-cache`; E11 §2.2 compresión | `test_fase5_proxy.py` | escrita (sin CA propio); espera T-039 |
| CA-RNF-SEG-03-1 `http://` → `https://` (puerto y ruta) | `test_fase5_proxy.py` | escrita (**pasa**) |
| CA-RNF-SEG-03-1 TLS 1.0 y 1.1 rechazados (alerta `protocol_version` del servidor); 1.2 y 1.3 aceptados | `test_fase5_proxy.py` | escrita (**pasa**) |
| CA-RNF-SEG-03-1 cabeceras de E10 §8 en toda respuesta | `test_fase5_proxy.py` | escrita; espera T-039 (hoy no hay ninguna) |
| CA-RNF-SEG-09-1 30 en 1 s → 429 con `Retry-After` desde la 21 (+ `LIMITE_DE_PETICIONES` y cabeceras en el 429) | `test_fase5_proxy.py` | ambigua (duda 67); espera T-039 |
| E09 §13 `GET /filas/*/estado` fuera del límite por origen | `test_fase5_proxy.py` | escrita; espera T-036 |
| CA-RNF-SEG-09-1 cuarto código en 10 min → `LIMITE_DE_PETICIONES` | `test_fase5_proxy.py` | escrita; espera **T-043** (duda 62; hoy el cuarto da `202`) |
| CA-RNF-SEG-03-2 (CSP en el navegador) | `e2e/pruebas/fase3-compra.spec.ts` (fase 3) | escrita; espera T-039 |

### Resultado de la ejecución (2026-11-16, con T-001 a T-035 hechas)

- **Aceptación de la fase 5** (`-m fase5`, 34 pruebas, 1 min 20 s): **4 pasan, 23 fallan, 7 `ERROR`.** Los `ERROR` son la preparación (`fn_preventa` aún está en `general`).
  - **Pasan (4):** CA-RNF-SEG-03-1: `http://` → `https://` con puerto y ruta; TLS 1.0 y 1.1 rechazados con la alerta `protocol_version` del servidor; TLS 1.2 y 1.3 aceptados.
  - **Aún no implementado (30):**
    - **T-036 (6):** `POST` y `GET /filas/…` → `404` en 06-3 `[general]`, 06-4 `[general]`, las dos de ESP-01-1, el ámbito inexistente (ahora exige que la ruta exista) y la exclusión del estado en el límite por origen.
    - **T-037 (17):** `fn_preventa` y `fn_preventa_futura` siguen en `general` (los 7 `ERROR`, y 06-2); `POST /api/prueba/funciones` con `preventa` → `422 VALIDACION` "Las preventas llegan con T-037" (ESP-03-1, regla 1, ESP-04-1, ESP-04-2); `POST /admin/preventas` → `404` (GER-10-1, `ESTADO_INVALIDO`); `fn_preventa` responde `VENTA_CERRADA`, porque sigue `programada` (las dos de ESP-05-1 y ESP-05-2).
    - **T-039 (6):** micro-caché sin cabecera de estado; `/assets/` e `index.html` sin `Cache-Control`; sin compresión; ninguna cabecera de E10 §8 en las 11 respuestas; 30 peticiones en 0,07 s sin ningún `429`.
    - **T-043 (1):** el cuarto código en 10 min responde `202` (duda 62).
  - **El código está mal: 0.**
- **E2E de la fase 5** (Chromium y Firefox): **2 fallan, las dos por "aún no implementado"**. Fallan al preparar los datos: `POST /api/prueba/funciones` con `preventa` → `422` (T-037), y `/fila/:ambito` todavía no existe (T-038). TypeScript compila. **WebKit no se corrió con esta fase**: fallaría en la misma preparación; queda para cuando exista T-038.
- **E2E de la fase 4:** ver la tabla del paso 0.a.
- **Regresión** (`-m "(fase3 or fase4) and not lento"`, 10 min): **149 pasan, 12 fallan, 1 se omite.**
  - Por la duda 46 (6): SIS-02-1 ×3, SIS-02-2, F09 y F13.
  - Aún no implementado (5): FIN-01-1 y TAQ-04-3 (T-046), F16 (T-041), `ENTRADA_EN_REVENTA` (T-040), regularización de una cortesía (T-042).
  - Intermitente (1): F11, con `502` de nginx en `POST …/pagos` y sin `X-Traza-Id` (duda 73). Sola pasó 2 de 2.
  - El código está mal: 0.
- **`make invariantes`:** pasa; INV-13 e INV-14 se omiten (faltan `oferta_reventa` y `cortesia`).

### Cómo se corre cada parte

| Qué | Comando |
|---|---|
| Aceptación de la fase 5 | `cd pruebas && uv run pytest aceptacion -m fase5` (sin la de ≈ 2,5 min: `-m "fase5 and not lento"`) |
| Solo el proxy | `cd pruebas && uv run pytest aceptacion/test_fase5_proxy.py` |
| Redis en pausa | `test_fase5_pase.py` hace `docker compose pause redis` y lo reanuda en un `finally`. Si se corta a mano: `docker compose unpause redis` |
| E2E de la fase 5 | `cd pruebas/e2e && pnpm exec playwright test fase5`. Tres motores: `KC_E2E_TODOS=1`; WebKit, en Docker (nota de entorno de `avance/implementadora.md`) |
| Lector varias vueltas | `pnpm exec playwright test fase4-lector --project=firefox --repeat-each=5` |
| Regresión | `cd pruebas && uv run pytest aceptacion -m "(fase3 or fase4) and not lento"` |

### Dudas nuevas

58. **El límite por origen de T-039 y la suite de pruebas.** E11 §2.2 aplica 10 peticiones/s (ráfaga 20) por IP a todo `/api/`, `/api/prueba` incluido. Las pruebas salen todas de la misma IP y muchas pasan de ese ritmo (200 turnos seguidos, sesiones en masa, consultas cada 0,25 s). Después de T-039 recibirían `429` en todas las fases. Las pruebas mandan ahora `X-KC-Origen-Simulado` (un valor por `Usuario` y otro para `Apoyo`), pero E11 solo lo acepta con `docker-compose.carga.yml`. Propongo aceptarlo también en `local` y `prueba` (no en `demo`), o excluir `/api/prueba`. Las E2E (navegadores en la misma IP) tienen el mismo riesgo.
59. **E06 §6 `preventa_viva_uq` frente a V03 §3.6.** `fn_preventa` (abierta) y `fn_preventa_futura` (programada, abre en 1 h) son las dos de `titicaca`. Si son preventas distintas, el índice único por película las prohíbe. Pido cambiar la película de una de ellas o aclarar que son la misma preventa (no puede ser: una ya está abierta). Lo mismo pasa con la preventa de `titicaca` del escenario `carga`.
60. **Código del `503` con Redis caído (E09 §6.6, CB-37).** E02 §11 no tiene un código para "fila no disponible" (`PASARELA_NO_DISPONIBLE` es de la pasarela). La prueba solo exige `503` y `Retry-After`. Tampoco se dice qué responden `POST /filas/general/turnos` ni `GET /filas/general/estado` con Redis caído: no se prueban. Lo único que se prueba de "general falla abierta" es que un cliente sin pase ve el mapa.
61. **Cabecera de estado de la micro-caché (CA-RNF-OPE-06-1).** Ni V02 ni E11 dan su nombre. Se acepta `X-Cache-Status`, `X-Cache`, `X-KC-Cache`, `X-Proxy-Cache`, `X-Micro-Cache` o `Cache-Status` (RFC 9211) con `HIT`. Pido fijarla en E11 §2.2.
62. **CA-RNF-SEG-09-1 está asignado a T-039, pero su segunda mitad es de T-043.** "3 códigos por correo cada 10 min" está en `antifraude` (E09 §13), y esa es T-043. Hoy el cuarto código responde `202`. Se clasifica "espera T-043".
63. **CA-RNF-ESP-04-2 frente a la vía rápida de E09 §6.2.** `unirse` admite al instante si la cola está vacía y `fichas ≥ 1`, sin mirar `en_pausa`. Además, `tick` sigue sumando fichas durante la pausa. Así, en una pausa con la cola vacía, el primero que llega entra, y el criterio dice "nadie es admitido". La prueba exige que nadie entre, ni siquiera ese. Si falla por esto, es del diseño: propongo guardar `en_pausa` en `kc:fila:<ambito>:estado` y que `unirse` lo respete, o no sumar fichas en pausa.
64. **El `simulador` usa el mismo Redis** (E11 §2.1, base 1). Con `docker compose pause redis` también se cae la pasarela simulada, así que "las compras ya en curso siguen" (CB-37) no se puede probar desde fuera. No se escribió.
65. **Sala de espera (E12 §2 y §6).** No están fijados ni la ruta exacta, ni los textos, ni cómo se llega. La E2E supone:
    - se llega desde la ficha (combo "Sede", grupos "Día" y "Horario", enlace "Elegir asientos": nombres reales del paso 1) y la URL pasa por `/fila/…`;
    - se ven "posición" con un número y la espera con "espera" o "estimad" y una unidad (s, seg o min);
    - al ser admitido, la URL pasa sola a `/funcion/<id>/asientos` con el mapa;
    - el aviso de agotado es el texto de E12 §6, en ≤ 10 s desde la última venta.

    Hoy `/fila/general` dice "Esta página no existe".
66. **"Cupo general" de CA-RNF-ESP-01-1.** Se supone `fila_max_activos` (E02 §10), que es el cupo de `general` (E09 §6.1). La prueba lo baja a 5 y espera 11 s por la caché de parámetros (duda 4). Si el mínimo del parámetro es mayor que 5, `PUT` dará `VALIDACION` y el criterio no se podrá preparar.
67. **"429 desde la 21" (CA-RNF-SEG-09-1).** Con `limit_req … burst=20 nodelay` (E11 §2.2), nginx deja pasar la primera petición más 20 de ráfaga: 21 pasan y el primer `429` es la 22. La prueba exige el criterio tal como está: primer `429` en la posición ≤ 21 + lo que se repone mientras dura la ráfaga (10/s). Una ráfaga de 0,07 s no repone nada, así que la prueba fallaría con la semántica estándar de nginx. Pido corregir el criterio ("desde la 22") o la configuración (`burst=19`). Además, nginx no añade `Retry-After` ni el cuerpo `problem+json` de E07 §2 por sí solo: hay que configurarlo.
68. **Reloj de la fila.** El diseño no dice qué reloj usan las pruebas de la fila. Se usa el `tick` real con el reloj de negocio sin mover. En CA-RF-CLI-06-2, "1 s después de `abre_en`" se logra adelantando el reloj (el desfase es entero, así que el instante real cae entre 1 y 2 s después). Las llamadas a `turnos/mio` tras abrir se hacen enseguida: la espera aleatoria de 0 a 10 s de la regla 4 es para repartir la carga, no cambia el resultado.
69. **Cómo se cuentan las admisiones (CA-RNF-ESP-02-2).** Por lo que baja `en_espera` en `GET /api/prueba/fila/{ambito}`. V03 no dice si ese campo es un número o una lista; se aceptan las dos formas. La segunda ventana empieza al responder `PUT …/ritmo`, así que incluye los ≤ 2 s que tarda en aplicarse.
70. **Forma de `preventa` (E07 §5).** No se define el cuerpo de `201 preventa`. Se supone `{id, estado, ritmo_admision_por_min, …}`, quizá dentro de `preventa`.
71. **`POST /api/prueba/funciones` con `preventa` (V03 §2).** No dice en qué `estado` pedir la función ni si cada llamada crea una preventa nueva. Las pruebas piden `programada`, esperan que `admitir_fila` la pase a `en_preventa` (E09 §6.3) y usan una película distinta por preventa (duda 59).
72. **El generador de carga no sigue las reglas 2 y 3 del cliente** (consulta `turnos/mio` en lugar de `estado`). En `general` no cambia nada; para la preventa del escenario `carga` sí. Hay que corregirlo en `pruebas/carga/` antes de la medición "después".
73. **F11 intermitente en la regresión completa.** `POST /compras/{id}/pagos` recibió `502 Bad Gateway` de nginx, sin `X-Traza-Id`. F11 tumba la réplica que recibe el aviso con `matar`; si esa misma réplica atendía el pago, nginx no reintenta el `POST` y responde `502`. Sola pasó 2 de 2. Es el mismo fenómeno de la duda 56 (`proxy` y `matar`). Se revisará con la configuración de `upstream` de T-039 (`max_fails=2 fail_timeout=5s`).

**Lo que quedó sin escribir o sin probar:**
- Ninguna prueba de la fase 5 se pudo ver pasar contra una fila real (T-036 a T-039 no existen): pueden aparecer errores de las propias pruebas cuando lleguen esas tareas.
- La E2E de la fase 5 no se corrió en WebKit.
- "Las compras en curso siguen con Redis caído" (CB-37) no se escribió (duda 64).
- Tampoco el cierre de una preventa (`POST …/cierre`), `DELETE …/turnos/mio`, CB-40 (20 000 en un minuto: carga) ni CA-RNF-ESP-02-1 (carga, prueba 4.2).

## Sesión del 2026-11-16 (tarde) — Fase 6 de G01 (reventa, cancelaciones y control interno, T-040 a T-045)

Rama `pruebas-fase-6` (fusionada en `main` con `--no-ff`). Solo se tocaron `pruebas/` (salvo `pruebas/carga/`) y este archivo. Estado del sistema: `main` en 011e4fa (fase 5 cerrada; T-040 a T-045 sin empezar). Antes de medir se reconstruyó el entorno con `make levantar` (la imagen salió idéntica: estaba al día).

### 0. Pendientes

#### a. Fase 5 contra la fila real

**Aceptación** (`-m fase5`, 34 pruebas, con la lenta): primera corrida **30 pasan, 4 fallan**; tras corregir las dudas 215, 216 y 227, **31 pasan, 3 fallan**.

| Prueba | Clasificación |
|---|---|
| CA-RF-CLI-06-4 `[fn_preventa]` | **la prueba estaba mal** (duda 216). Corregida: **pasa** |
| CA-RNF-ESP-04-1 agotado en ≤ 3 s | **la prueba estaba mal** (duda 215). Corregida: **pasa** |
| CA-RNF-ESP-05-1 comprar una reventa sin pase | aún no implementado: T-040 (`POST /reventas` → 404) |
| CA-RNF-SEG-09-1 cuarto código en 10 min | aún no implementado: T-043 (responde `202`) |
| CA-RNF-SEG-09-1 "429 desde la 21" | **pasaba por un error de la prueba** (duda 227): el `GET` de calentamiento de `kc.proxy.rafaga` gastaba una ficha. Con el calentamiento en un archivo estático, el primer `429` es la **22** (`200`×21, `429`×9, en 0,02 s). La prueba sigue exigiendo el criterio: falla por la **duda 67/85** (criterio frente a `burst=20` de E11 §2.2) |

**E2E de la fase 5** (con las dudas 219 y 220 corregidas):

| Prueba | Chromium | Firefox | WebKit (Docker) |
|---|---|---|---|
| CA-RF-CLI-06-5 sala de espera → mapa | ✔ | ✔ | ✔ |
| E12 §6 aviso de agotado en ≤ 10 s | ✔ | ✔ | ✔ |

#### b. Dudas de la implementadora sobre pruebas de la fase 5

| Duda | Decisión |
|---|---|
| 215 y 219 | **Prueba mal.** En la sala Prime, F-1 es `silla_ruedas` (V03 §3.2) y solo admite `discapacidad` (E07 §6.1; RN-08, S-14). `vender_filas` (`kc/preventas.py`, `tipos_fila_prime`) y la E2E de agotado mandan ahora `discapacidad` para F-1 |
| 216 | **Prueba mal.** `funcion_06_4` relee `fn_preventa` de la semilla en lugar de usar la fixture de módulo `prev`, que queda vieja tras el reinicio de `cupo_general_5` (V03 §1 regla 5) |
| 220 | **Prueba mal.** `pasadoMananaTemprano` suma ahora 30 s y redondea hacia arriba; el criterio (ver el horario de las 7:30) no cambia |
| 227 | **Prueba mal** (pasaba por accidente). El calentamiento usa `/manifest.webmanifest` (fuera de `/api/`). La prueba ahora falla con la semántica real de nginx: lo que hay que corregir es el criterio o E11 (duda 85). La duda 67 queda **confirmada**, no cerrada |

#### c. Duda 232 (regresión de las fases 3 y 4)

Causa: un `Usuario` de las pruebas es un navegador con un solo origen, y el cajero de módulo (`cajero_lol`) encadena ventas y cierres sin pausa: pasa de 10 peticiones/s y el proxy le responde `429` (E11 §2.2, correcto). Lo que queda a medias (turno abierto o sin abrir) arrastra a las pruebas siguientes. No había `Usuario` con `origen=None` fuera de las pruebas del proxy; `Caja` y `Lector` usan un `Usuario` normal.

Arreglo, sin tocar el límite del sistema: cada `Usuario` se frena solo (`kc/http.py`, "ritmo de las pruebas"):
- por origen: cubeta de 8/s con ráfaga 16 (por debajo de 10 y 20);
- por cuenta, en rutas que modifican: cubeta de 4/s con ráfaga 8 (por debajo de `limite_cuenta_por_seg` = 5 y ráfaga 10, E09 §13), para que T-043 no repita el problema;
- solo clientes: a lo sumo 9 `POST /apartados` y 5 `POST /filas/*/turnos` por cada 61 s (E09 §13: 10 y 6 por minuto);
- las pruebas que buscan el límite usan `ritmo=False` (`kc.antifraude.sin_ritmo`); `KC_PRUEBAS_SIN_RITMO=1` lo apaga todo (para comparar);
- las dos pruebas que miden latencia (CA-RNF-REN-04-1 y el sexto pago con el cortacircuitos) descuentan la pausa (`Usuario.ultima_espera_s`).

| Regresión `-m "(fase3 or fase4) and not lento"` | Pasan | Fallan | `ERROR` | `429` en pruebas que no los buscan |
|---|---|---|---|---|
| Antes (`KC_PRUEBAS_SIN_RITMO=1`) | 125 | 18 | 18 | 17 |
| Después | 149 | 12 | 0 | 0 |
| Después + CA-RF-CLI-09-1 corregida (ver abajo) | **150** | 11 | 0 | 0 |

Las 11 que quedan: 6 por la duda 46 (SIS-02-1 ×3, SIS-02-2, F09, F13) y 5 aún no implementadas (F16 → T-041; FIN-01-1 y TAQ-04-3 auditoría → T-046; `ENTRADA_EN_REVENTA` → T-040; regularizar una cortesía → T-042).

**CA-RF-CLI-09-1 ("la firma no verifica con la llave pública")**, que apareció en la regresión: el reinicio de V03 §2 crea otra llave de firma con el **mismo `kid`** (`k1`), y `GET /entradas/llaves-publicas` es `[caché 300 s]` (E07 §7). El proxy siguió sirviendo la llave anterior (`Cache-Status: hit`) hasta 300 s después; la renovó a los 5 min (`fwd=stale`), así que la caché cumple E07. La API, pedida sin caché, daba la llave nueva en las dos réplicas. Es un efecto del entorno de prueba (en producción una rotación usa un `kid` nuevo). La prueba y el accesorio `llaves` de la taquilla leen ahora la lista sin la micro-caché (`kc.qr.llaves_actuales`, parámetro único). Ver duda 86.

#### d. Duda 231 (COOP y `page.reload` en Firefox)

**Confirmada:** con la prueba sin cambios, CA-RF-CLI-12-1 en Firefox se colgó en `page.reload()` los 3 min completos (`page.reload: Test ended`), sin respetar su tiempo límite. Se cambiaron los dos `page.reload()` por `page.goto` a la misma ruta: es otra navegación, también la atiende el service worker y, sin red, la página sale de su caché, que es lo que pide el criterio. Resultado: **4 de 4** (Chromium y Firefox, `--repeat-each=2`). No hizo falta marcarla como limitación de Playwright.

#### e. Decisiones de la implementadora que tocan mis pruebas o criterios

| Duda | Qué decidió | ¿Fijar en el diseño? |
|---|---|---|
| 203 | `en_pausa` en el hash de la fila; la vía rápida lo respeta (mi 63) | Sí: E02 §13 y E09 §6.2 |
| 204 | `fn_preventa_futura` usa `casona` (mi 59) | Sí: V03 §3.6 |
| 205 | `LIMITE_ASIENTOS` trae `disponibles`, `maximo` y `ya_tiene` | Sí: E09 §3 / E07 §2 |
| 209 | Fila de una preventa cerrada: `NO_ENCONTRADO` en turnos; `estado: cerrada` | Sí: E07 §5 |
| 212 | Qué cuenta el límite por cuenta de una preventa | Sí: E09 §3 regla 2 |
| 213 | Forma de `preventa` y de `POST /api/prueba/funciones` con `preventa` (mis 70 y 71) | Sí: E07 §5 y V03 §2 |
| 217 | Ruta y textos de la sala de espera (mi 65) | Sí: E12 §2 y §6 |
| 223 | Solo gzip, sin brotli | Sí: E11 §2.2 (quitar brotli o cambiar la imagen). Mi prueba acepta los dos |
| 224 | `Cache-Status` (RFC 9211) (mi 61) | Sí: E11 §2.2 |
| 225 | `X-KC-Origen-Simulado` en local, prueba y carga; `/api/prueba/` fuera del límite por origen (mi 58) | Sí: E11 §2.2 y E09 §13 |
| 226 | `429` del proxy con `Retry-After: 1` y `problem+json` | Sí: E07 §1 |
| 228 | `/fuentes/`, `/marca/` e `/iconos/` con `no-cache` | Sí: E11 §8 |

Mis dudas 58 a 73, cerradas o no:

| Duda | Estado |
|---|---|
| 58 | Cerrada (decisión 225). Las E2E no mandan la cabecera y no han llegado al límite |
| 59 | Cerrada (204); falta corregir V03 §3.6 |
| 60 | Cerrada: `503` con `Retry-After: 5` y `ERROR_INTERNO` (respuesta a la 60). Falta fijar el código en E02 §11 |
| 61 | Cerrada (224) |
| 62 | Sigue: el cuarto código espera T-043 |
| 63 | Cerrada (203); ESP-04-2 pasa |
| 64 | **Abierta**: el simulador usa el mismo Redis; CB-37 sigue sin probar |
| 65 | Cerrada (217); la E2E pasa en los tres motores |
| 66 | Cerrada: `fila_max_activos` = 5 se acepta y la prueba pasa |
| 67 | **Confirmada** (227): el criterio choca con E11. Ver duda 85 |
| 68 | Cerrada (respuesta a la 68) |
| 69 | Cerrada: `en_espera` es un número; ESP-02-2 pasa |
| 70, 71 | Cerradas (213) |
| 72 | **Abierta**: `pruebas/carga/` sigue fuera de mi alcance |
| 73 | Cerrada (230): el `502` es del diseño; F11 reintenta ahora con la **misma** `Idempotency-Key`, como pide E07 §6.3, y pasa |

#### f. Pruebas escritas antes que esperaban la fase 6

| Tarea | Prueba | Revisión |
|---|---|---|
| T-040 | `ENTRADA_EN_REVENTA` (`test_fase4_ingreso.py`) | Verifica el criterio. Espera T-040 |
| T-040 | Entrada anulada en el lector (`fase4-lector.spec.ts`) | Verifica el criterio. Ahora acepta la oferta en la raíz o en `oferta` (E07 no lo fija) |
| T-040 | CA-RNF-ESP-05-1 reventa sin pase (`test_fase5_pase.py`) | Verifica el criterio. Espera T-040 |
| T-040 | CB-29 con una entrada `en_reventa` | **Escrita ahora** en `test_fase6_reventa.py` |
| T-040 | `NO_REVENDIBLE` de CA-RF-GER-15-2 | **Escrita ahora** en `test_fase6_reventa.py` |
| T-040 | Reventa vendida de CA-RF-CLI-14-1 | **Escrita ahora** en `test_fase6_reventa.py` |
| T-041 | F16 (`test_fase3_fallas.py`) | **Prueba mal:** esperaba `200` al cancelar y E07 §12 da `202 {funcion_id, estado, compras_afectadas}`. Corregida. Espera T-041 |
| T-041 | 7.4 (`test_fase1_catalogo.py`) | Verifica el criterio (`ESTADO_INVALIDO` sobre una `finalizada`) |
| T-041 | Función cancelada de CA-RF-CLI-14-1 | **Escrita ahora** en `test_fase6_cancelaciones.py` |
| T-042 | `bloqueado` de CA-RF-CLI-03-1 (`test_fase2_apartados.py`) | Verifica el criterio (cuerpo con `asiento_ids` y `motivo`) |
| T-042 | Regularizar una cortesía, RN-17 (`test_fase4_taquilla.py`) | Verifica el criterio |
| T-043 | Cuarto código de CA-RNF-SEG-09-1 (`test_fase5_proxy.py`) | Verifica el criterio |

### 1. Qué se añadió

- `kc/reventa.py`: publicar, retirar, listar las mías y las de una función; reservar y pagar una oferta; vendedor con entradas (pase del ámbito); entrada actual de una compra; pago al vendedor y su espera; comprobantes de RN-35 (boleta y nota de crédito con `comprobante_afectado`); comisión esperada sin `float`.
- `kc/cancelaciones.py`: cancelar y reprogramar como `operaciones`; procesar el outbox; `GET /yo/opciones-cancelacion`, esperar la opción, elegir reembolso o cambio; notificaciones de función cancelada; reembolsos por motivo. El plazo de 48 h se cumple en la prueba con `POST /reloj` + `resolver_opciones_cancelacion`.
- `kc/cortesias.py`: bloquear y desbloquear; pedir cortesías de una o varias funciones; masivas con `202`; listar; aprobar y rechazar; cupo; documento gratuito en el proveedor simulado.
- `kc/antifraude.py`: alertas (leer, esperar, outbox vacío); códigos incorrectos (R1); pagos rechazados con varios medios (R2, R5); `sin_ritmo` (con un origen distinto por petición si hace falta); `es_limite`.
- `kc/http.py`: ritmo de las pruebas (ver 0.c). `kc/qr.py`: `llaves_actuales`.
- Marcador `fase6`. Aceptación: `test_fase6_reventa.py` (17), `test_fase6_cancelaciones.py` (17, una `lento`), `test_fase6_cortesias.py` (15), `test_fase6_antifraude.py` (14, una `lento`). E2E: `fase6-reventa.spec.ts` (3), `fase6-gestion.spec.ts` (1).

Reloj en cada archivo (el simulador usa el reloj real: los pagos se hacen antes de mover el reloj):
- **Reventa:** primero lo de `fn_ingreso` (la venta web cierra a los 10 min). Al final, CA-RF-CLI-15-6 adelanta hasta 60 s después del inicio de `fn_pronto` y fuerza `expirar_ofertas_reventa`.
- **Cancelaciones:** sin mover el reloj, salvo las dos últimas: CA-RF-OPE-02-3 adelanta hasta pasar `vence_en` (48 h) y fuerza `resolver_opciones_cancelacion`; la del plazo tras un cambio adelanta hasta 119 min antes del inicio de la función destino.
- **Cortesías:** no mueve el reloj.
- **Antifraude:** las dos últimas mueven el reloj de negocio: 14 + 1 min para el bloqueo de acceso (R1) y 14 + 17 min para el de pagos (R2). Las ventanas de R1 a R6 no se cierran en ninguna prueba (duda 81).

### Criterio → prueba → estado

Hoy toda la fase 6 falla por "aún no implementado", salvo lo indicado.

| Criterio | Archivo | Estado |
|---|---|---|
| CA-RF-CLI-15-1 (18,00 → 1,80 y 16,20; entrada `en_reventa` sin QR; en las dos listas) | `test_fase6_reventa.py` | escrita; T-040 |
| CA-RF-CLI-15-2 (oferta `vendida`, original `anulada`, nueva `vigente`, `vence_en` a 480 s, pago de 16,20 al cargo del vendedor; la compra del vendedor sigue `completada`) | `test_fase6_reventa.py` | escrita; T-040 |
| CA-RF-CLI-15-3 / CB-53 (puerta: `ENTRADA_EN_REVENTA`, `ENTRADA_ANULADA`, la nueva `aceptada`) | `test_fase6_reventa.py` | escrita; T-040 |
| CA-RF-CLI-15-4 / CB-55: `nino`, 18,50, quinta oferta, cortesía | `test_fase6_reventa.py` | escrita; T-040 (cortesía: T-042 y duda 78) |
| CA-RF-CLI-15-4 entrada de `fn_empezada` | `test_fase6_reventa.py` (CA-RF-CLI-15-6) | ambigua (duda 76): `fn_pronto` ya iniciada |
| CA-RF-CLI-15-5 / CB-51, CB-52 (dos a la vez; reservada no se lista ni se retira) | `test_fase6_reventa.py` | escrita; T-040 |
| CA-RF-CLI-15-6 / CB-54 | `test_fase6_reventa.py` | escrita; T-040 |
| RN-35 (boleta 18,00; nota de crédito 16,20 sobre la boleta original) | `test_fase6_reventa.py` | escrita; T-040 |
| RN-33 retirar; E07 §9 sin pase, ajena, sin sesión, el vendedor compra la suya (duda 77) | `test_fase6_reventa.py` | escrita; T-040 |
| CB-29 con una entrada `en_reventa` | `test_fase6_reventa.py` | escrita; T-040 |
| CA-RF-GER-15-2 `estudiante` no revendible | `test_fase6_reventa.py` | escrita; T-040 |
| CA-RF-CLI-14-1 reventa vendida (bandeja, SSE, correo) | `test_fase6_reventa.py` | escrita; T-040 |
| Fila de riesgo T-040 (INV-01, 02, 06, 07, 13; cuadre) | `test_fase6_reventa.py` | escrita (**pasa** hoy en vacío, sin reventas) |
| CA-RF-OPE-02-1 (3 opciones a 48 h, entradas `anulada`, oferta `retirada`, apartado liberado, bandeja y correo; `compras_afectadas: 3`, duda 79) | `test_fase6_cancelaciones.py` | escrita; T-041 y T-040 |
| CA-RF-OPE-02-1 cancelación masiva (108 compras, ≤ 120 s, `lento`) | `test_fase6_cancelaciones.py` | ambigua (duda 80); T-041 |
| CA-RF-OPE-02-2 reembolso (100 %, `reembolsada`, elegir otra vez → `ESTADO_INVALIDO`, sin duplicar) | `test_fase6_cancelaciones.py` | escrita; T-041 |
| CA-RF-OPE-02-2 cambio (`VALIDACION` por otra película o cantidad; sin cobro; `funcion_id` destino; la compra sigue `completada`; cancelar después con más de 2 h) | `test_fase6_cancelaciones.py` | escrita; T-041 |
| CA-RF-OPE-02-2 a menos de 2 h de la destino → `FUERA_DE_PLAZO` | `test_fase6_cancelaciones.py` | escrita; T-041 |
| CB-60 (cambio a asientos ocupados → `ASIENTO_NO_DISPONIBLE`; la opción sigue `pendiente`) | `test_fase6_cancelaciones.py` | escrita; T-041 |
| CA-RF-OPE-02-3 (`FUERA_DE_PLAZO` al elegir tarde; `reembolso_automatico`; correr otra vez no duplica) | `test_fase6_cancelaciones.py` | escrita; T-041 |
| CA-RF-OPE-02-4 (reprogramación enlazada y sugerida; `fn_empezada` → `ESTADO_INVALIDO`) | `test_fase6_cancelaciones.py` | escrita; T-041 |
| CA-RF-OPE-02-5 / CB-61 (`outbox_antes_de_marcar: matar:una_vez`; 1 opción y 1 notificación por compra; repetir → `ESTADO_INVALIDO`) | `test_fase6_cancelaciones.py` | escrita; T-041 |
| CB-59 (pago en vuelo → `reembolsada`; `iniciada` sin intento → `expirada`; apartado liberado; cuadre) | `test_fase6_cancelaciones.py` | escrita; T-041 |
| E09 §8 (c) regularización reembolsada sola (`pendiente_en_taquilla`, pagada por el cajero) | `test_fase6_cancelaciones.py` | escrita; T-041 |
| CA-RF-CLI-14-1 función cancelada (bandeja y SSE) | `test_fase6_cancelaciones.py` | escrita; T-041 |
| E10 §4 cancelar y reprogramar (cajero, gerente, supervisor, operaciones de CUS, cliente); E10 §3 opción ajena | `test_fase6_cancelaciones.py` | escrita; T-041 |
| CA-RF-OPE-03-1 (mapa `bloqueado`, apartar → `ASIENTO_NO_DISPONIBLE`, sugerencia sin ellos, desbloquear, vendido → `ASIENTO_NO_DISPONIBLE`) | `test_fase6_cortesias.py` | escrita; T-042 |
| E10 §4 bloquear (cajero, supervisor, gerente, operaciones de CUS; sin motivo → `VALIDACION`) | `test_fase6_cortesias.py` | escrita; T-042 |
| CA-RF-GER-09-1 (2 cortesías: `es_cortesia`, `0.00`, QR `t=CO`; correo `cortesia_emitida` con las 2; válida en puerta con `fn_ingreso`, duda 87) | `test_fase6_cortesias.py` | escrita; T-042 |
| CA-RF-GER-09-1 registro en auditoría | `test_fase6_cortesias.py` | escrita; T-042 y T-046 |
| CA-RF-GER-09-2 / CB-64 (motivo; 3 + 4 + 1 → `CUPO_CORTESIA_EXCEDIDO`; cajero, otra sede, cliente → `SIN_PERMISO`) | `test_fase6_cortesias.py` | escrita; T-042 |
| CA-RF-GER-09-3 / CB-63 / E10 §5 (21 en 3 funciones → `202`; `bloqueado`; las pendientes cuentan para el cupo; `AUTOAPROBACION_PROHIBIDA`; aprobar → `vendido`; rechazar a la vez → uno `200`, otro `ESTADO_INVALIDO`, asientos `libre`) | `test_fase6_cortesias.py` | escrita; T-042 |
| CA-RF-GER-09-4 (no revendible; sin `compra_id`) | `test_fase6_cortesias.py` | ambigua (duda 78); T-042 y T-040 |
| CA-RNF-LEG-02-2 (documento `es_gratuita`, total 0, en el proveedor simulado) | `test_fase6_cortesias.py` | escrita; T-042 |
| E10 §4 aprobaciones solo gerencia | `test_fase6_cortesias.py` | escrita (**pasa**) |
| INV-14 e INV-15 | `test_fase6_cortesias.py` | escrita (**pasa**; INV-14 hoy en vacío) |
| CA-RF-ADM-04-1 / CB-67 (5 incorrectos → el sexto, correcto, `CUENTA_BLOQUEADA`; a los 14 min sigue; a los 15 entra) | `test_fase6_antifraude.py` | escrita; T-043 |
| CA-RF-ADM-04-2 / CB-26 (3 rechazos → `fallida`, asientos `libre`; `423 PAGOS_BLOQUEADOS` sin llamar a la pasarela; a los ≤ 29 min sigue; a los 31 paga) | `test_fase6_antifraude.py` | escrita; T-043 |
| CA-RF-ADM-04-3 (5 compras sin alerta; la 6.ª → `velocidad_compras` y bandeja de `admin_ti`; revisión) | `test_fase6_antifraude.py` | escrita; T-043 |
| R4, R5 (duda 82), R6 | `test_fase6_antifraude.py` | escrita; T-043 (R6 también T-040) |
| CA-RNF-SEG-09-2 (11 `POST /apartados` a 0,3 s → la 11.ª `429` con `Retry-After`) | `test_fase6_antifraude.py` | escrita; T-043 |
| E09 §13: 7 turnos en 1 min; 30 escrituras seguidas de una cuenta; lecturas sin límite (con control) | `test_fase6_antifraude.py` | escrita; T-043 |
| E09 §13 falla abierta con Redis caído (con control con Redis sano, `lento`) | `test_fase6_antifraude.py` | escrita; T-043 |
| E10 §4 alertas solo finanzas y `admin_ti` | `test_fase6_antifraude.py` | escrita; T-043 |
| T-044 reventa completa entre dos clientes | `e2e/pruebas/fase6-reventa.spec.ts` | ambigua (duda 83); T-044 |
| T-044 cancelar una compra; elegir reembolso o cambio tras una función cancelada | `e2e/pruebas/fase6-reventa.spec.ts` | ambigua (duda 83); T-044 y T-041 |
| T-045 cambio grande de precios aprobado por `gerente2` (dos contextos) | `e2e/pruebas/fase6-gestion.spec.ts` | ambigua (duda 84); T-045 |

### Resultado de la ejecución (2026-11-16, con T-001 a T-039 hechas)

- **Aceptación de la fase 6** (`-m fase6`, 63 pruebas, ≈ 1 min 20 s): **3 pasan** (aprobaciones solo gerencia, INV-14/15 e invariantes de reventa; estas dos, en vacío). **El código está mal en la fase 6: 0.** Todo lo demás es "aún no implementado":
  - **T-040 (16, todo `test_fase6_reventa.py` salvo las invariantes):** `POST /reventas` → `404` (3 son `ERROR` de la fixture `venta`).
  - **T-041 (17, todo `test_fase6_cancelaciones.py`):** `POST /admin/funciones/{id}/cancelacion` y `…/reprogramacion` → `404`; 9 son `ERROR` de la fixture `cancelada`, que antes ya choca con `POST /reventas` (T-040).
  - **T-042 (13):** `POST /admin/cortesias` y `POST/DELETE …/bloqueos` → `404`.
  - **T-043 (14):** `GET /admin/alertas-antifraude` → `404`; ningún `429` por cuenta ni por ruta (`7 turnos` → 7×`200`; la 11.ª `POST /apartados` → `409 APARTADO_ACTIVO_EXISTENTE`); el sexto código → `CODIGO_INVALIDO` en vez de `CUENTA_BLOQUEADA`; el pago tras 3 rechazos → `200 completada` en vez de `423` (traza `74debc490d5c4f3bb794c832940db1dd`). Tres pruebas que antes pasaban en vacío (lecturas sin límite, Redis caído, desbloqueo de pagos) llevan ahora un control y fallan hasta T-043.
- **Error del código fuera de la fase 6 (nuevo):** una vez, `POST /api/prueba/reinicio` → **`500 ERROR_INTERNO`**, traza `05cbd83a5248f1a77fcafd8e1035b1f2`: `deadlock detected` en el `TRUNCATE … CASCADE` del reinicio, mientras el `worker` y los avisos del simulador (≈ 1 s después de cada cargo) seguían procesando las 108 compras de la prueba masiva del archivo anterior. Criterio: V03 §2 ("vacía la base…") y V03 §1 regla 5. Todo el archivo siguiente falló en su preparación. Se repitió 3 veces sin carga y respondió `200`. No se tapó en las pruebas: el reinicio debería reintentar o detener el trabajo en curso (duda 88).
- **E2E de la fase 6** (Chromium, Firefox y WebKit en Docker): **todas fallan por "aún no implementado"**. T-045: `/gestion` solo enlaza "Aforo" ("Las demás pantallas … todavía no están disponibles"). T-044: llega a "Mis entradas", "Historial de compras" y al detalle `/compra/<id>`, pero no hay control de reventa ni de cancelación; la tercera se detiene en `POST /admin/funciones/{id}/cancelacion` → `404` (T-041). TypeScript compila.
- **Regresión** (`-m "(fase3 or fase4 or fase5) and not lento"`, 13 min 40 s): **179 pasan, 15 fallan, 1 se omite, 0 `ERROR`.**
  - Duda 46 (6): SIS-02-1 ×3, SIS-02-2, F09, F13 (`200 completada` donde el criterio pide `202`).
  - Aún no implementado (7): F16 (T-041); FIN-01-1 y TAQ-04-3 (T-046); `ENTRADA_EN_REVENTA` y ESP-05-1 (T-040); cortesía en RN-17 (T-042); cuarto código (T-043).
  - Criterio frente a E11 (1): "429 desde la 21" (duda 85).
  - F11 (1): `502` del proxy al tumbar la réplica del `POST` (duda 73/230). **Prueba corregida** (reintenta con la misma clave, E07 §6.3); sola, pasa.
  - El código está mal: 0.
- **`make invariantes`:** pasa; INV-13 e INV-14 se omiten (faltan `oferta_reventa` y `cortesia`).

### Cómo se corre cada parte

| Qué | Comando |
|---|---|
| Aceptación de la fase 6 | `cd pruebas && uv run pytest aceptacion -m fase6` (sin la masiva ni Redis caído: `-m "fase6 and not lento"`) |
| Un archivo | `cd pruebas && uv run pytest aceptacion/test_fase6_reventa.py` (reventa: corre antes de 10 min de su reinicio lo de `fn_ingreso`) |
| Redis en pausa | La prueba hace `docker compose pause redis` y lo reanuda en un `finally`; si se corta a mano: `docker compose unpause redis` |
| E2E de la fase 6 | `cd pruebas/e2e && pnpm exec playwright test fase6`; tres motores con `KC_E2E_TODOS=1` (WebKit en Docker, nota de entorno de `avance/implementadora.md`) |
| Regresión | `cd pruebas && uv run pytest aceptacion -m "(fase3 or fase4 or fase5) and not lento"` |
| Comparar sin el ritmo de las pruebas | `KC_PRUEBAS_SIN_RITMO=1 uv run pytest …` |
| Invariantes | `make invariantes` |

### Dudas nuevas

74. **Ritmo de las pruebas (duda 232).** Las pruebas se frenan solas por debajo de E11 §2.2 y E09 §13 (ver 0.c). Si el estudiante prefiere otra vía (por ejemplo, excluir del límite por cuenta las cuentas de prueba), basta con `ritmo=False` por omisión.
75. **¿El límite de 10 `POST /apartados` por cuenta y minuto (E09 §13) alcanza al cajero?** Un cajero en hora punta puede pasar de 10 ventas por minuto. E09 no lo exceptúa. Las pruebas solo frenan a los clientes con esa ventana; si T-043 la aplica al cajero, la regresión de la taquilla lo mostrará.
76. **"Una entrada de `fn_empezada`" (CA-RF-CLI-15-4).** `fn_empezada` está `en_curso` y la web no la vende; la taquilla sí, pero sin cuenta, así que nadie podría publicarla. Se usa una entrada de `fn_pronto` después de su inicio (`funcion_iniciada`). Propongo corregir el criterio o agregar a la semilla una entrada con cuenta en `fn_empezada`.
77. **El vendedor compra su propia oferta** (E07 §9: "cliente (no el vendedor)") no tiene código fijado. La prueba acepta `VALIDACION`, `OFERTA_NO_DISPONIBLE` o `SIN_PERMISO`.
78. **¿De quién es una entrada de cortesía?** Para que exista el `NO_REVENDIBLE` de CA-RF-CLI-15-4 y CA-RF-GER-09-4, un cliente tiene que poder intentar publicarla. Se supone que la cortesía con `destinatario_correo` de una cuenta queda a nombre de esa cuenta. Si no es de nadie, el sistema respondería `NO_ENCONTRADO` (E10 §3 regla 3) y el criterio no se podría cumplir.
79. **Formas no fijadas en E07:** `opcion` (§6), `cortesia` (§14), alerta antifraude (§14) y `compras_afectadas` (§12). Se suponen las columnas de E06 y que `compras_afectadas` cuenta solo las compras `completada` con entradas en la función (3 en CA-RF-OPE-02-1).
80. **Tiempo de una cancelación masiva.** El diseño fija 30 s para 3 compras (CA-RF-OPE-02-1), pero nada para cientos. La prueba `lento` exige 120 s para 108 compras e imprime el tiempo real.
81. **Reloj de las ventanas de R1 a R6.** E09 §13 usa contadores en Redis (tiempo real) y verificación en PostgreSQL (reloj de negocio). Ninguna prueba depende de que una ventana se cierre; los bloqueos (`bloqueo.hasta`) se vencen con el reloj de negocio.
82. **R5 "medios de pago distintos".** El servidor solo ve tokens (cada uno de un solo uso). E09 no dice cómo se distinguen: ¿por `ultimos4` del token (E08 §5.1)? La prueba usa dos tarjetas y un Yape rechazados.
83. **Pantallas de T-044 (E12 §3).** Nombres tomados del árbol accesible actual: "Mis entradas" (`article` "… · Asiento A-1"), "Historial de compras", detalle `/compra/<id>`, pago en `/compra/<id>/pago`. Supuestos: un control /revender/ en la tarjeta de la entrada con /precio/ y /publicar/ (y la comisión visible antes de publicar); un enlace /reventa/ desde el mapa de la función hacia sus ofertas, cada una con /comprar/; /cancelar/ en el detalle de la compra con una confirmación que muestra el total; /reembolso/ y /cambio/ en el detalle de una compra de una función cancelada, con el mapa de la destino.
84. **Pantallas de T-045 (E12 §3).** Supuestos: enlaces "Precios" y "Aprobaciones" en `/gestion`; /nueva versión/; una fila por sede, formato y clase con un campo de monto; /guardar/ y /publicar/; un aviso de aprobación pendiente; en "Aprobaciones", /aprobar/, que no está disponible (o da error) para quien pidió el cambio.
85. **CA-RNF-SEG-09-1 "429 desde la 21" frente a E11 §2.2 (`burst=20 nodelay`).** Medido sin gastar fichas antes: pasan 21 y el primer `429` es la 22. Hay que corregir el criterio ("desde la 22") o la configuración (`burst=19`). Mientras tanto la prueba falla (no se ajustó).
86. **Llave de firma tras el reinicio.** El reinicio de V03 §2 crea otra llave con el mismo `kid`, y la micro-caché (E07 §7, 300 s) sirve la anterior durante hasta 5 min. Las pruebas la piden sin caché. Propongo que el reinicio conserve la llave de la semilla o cambie el `kid`; si no, las E2E del lector (que leen el manifiesto con sus llaves) podrían fallar justo después de un reinicio.
87. **"Válidas en puerta" (CA-RF-GER-09-1) con `fn_normal`.** El día D la ventana de ingreso está cerrada (`FUERA_DE_HORARIO`). Se valida aparte una cortesía de `fn_ingreso`, y en `fn_normal` se comprueba el QR (`t = CO`, `f` = la función).
88. **El reinicio falla con actividad en curso** (traza `05cbd83a5248f1a77fcafd8e1035b1f2`, `deadlock detected` en el `TRUNCATE`). Es un error del código de apoyo (T-007): propongo que el reinicio pause el `worker` o reintente ante un interbloqueo.

**Lo que quedó sin escribir o sin probar:**
- Ninguna prueba de la fase 6 se pudo ver pasar contra el código real (T-040 a T-045 no existen): pueden aparecer errores de las propias pruebas cuando lleguen esas tareas, sobre todo en las formas no fijadas (dudas 77 a 79) y en las E2E (dudas 83 y 84).
- CB-56 (el vendedor pagó en efectivo → su neto `pendiente_en_taquilla`) no se escribió: una compra en efectivo es de taquilla y no tiene cuenta que pueda publicarla.
- R1 con contraseñas o TOTP del personal (E09 §13) no se probó; solo con códigos de cliente.
- La cancelación masiva y la falla abierta con Redis caído (`lento`) solo se corrieron hasta su primer `404`.
- La regresión con la duda 232 llegó a 150 en las fases 3 y 4, pero contando una corrección (CA-RF-CLI-09-1) verificada aparte; la corrida completa de las fases 3 a 5 dio 179.

## Sesión del 2026-11-17 — Fase 7 de G01 (finanzas, legal y analítica, T-046 a T-051)

Rama `pruebas-fase-7` (fusionada en `main` con `--no-ff`). Solo se tocaron `pruebas/` (salvo `pruebas/carga/`) y este archivo. Estado del sistema: `main` en 535ddb3 (fase 6 cerrada; T-046 a T-051 sin empezar). Antes de medir se reconstruyó el entorno con `make levantar`: la imagen era anterior a los commits de T-045.

### 0. Pendientes

#### a. Fase 6 contra el código real

**Aceptación** (`-m fase6`, 63 pruebas, con las `lento`, 2 min): primera corrida **59 pasan, 4 fallan**. Tras corregir las pruebas de las dudas 253, 266 y 287 (vueltas a correr solas, con la de la duda 283: 8 de 8), quedan **62 de 63** (la que falta espera T-046).

| Prueba | Clasificación |
|---|---|
| CA-RF-ADM-04-2, desbloqueo a los 30 min (`409 APARTADO_ACTIVO_EXISTENTE`, traza `490cf77e6558d7bc264de2122227a621`) | **la prueba estaba mal** (duda 287): V03 §2 manda forzar el trabajo tras mover el reloj; el apartado vencido seguía `activo` (RN-12). Ahora fuerza `expirar_apartados`. **Pasa** |
| CA-RF-OPE-02-4 reprogramar (la original seguía `en_venta`) | **la prueba estaba mal** (duda 253): `GET /funciones/{id}` es `[caché 10 s]` (E07 §4). Ahora consulta hasta 15 s. **Pasa** |
| CA-RF-GER-09-2 `"Prensa 123"` → `201` | **la prueba estaba mal** (duda 266): tiene 10 caracteres y E07 §14/E06 §9 aceptan 10. Ahora prueba el borde: `"Prensa 12"` (9) → `VALIDACION`, `"Prensa 123"` (10) → `201`. **Pasa** |
| CA-RF-GER-09-1, registro en auditoría (`GET /admin/auditoria` → 404, traza `996fe581f287fe8febfeba1461c763fd`) | aún no implementado: **T-046** |

Revisión de las formas que el diseño no fijaba (mis dudas 77 a 79), ahora contra el código: la oferta va en la raíz (235), el vendedor que compra lo suyo recibe `OFERTA_NO_DISPONIBLE` (233, la prueba ya lo aceptaba), la cortesía es de la cuenta del `destinatario_correo` (234/270), `opcion` y `cortesia` traen las columnas de E06 (257, 267). Todas las pruebas que dependían de esas formas pasan sin cambios.

**E2E de la fase 6** (con las dudas 292 y 293 corregidas):

| Prueba | Chromium | Firefox | WebKit (Docker) |
|---|---|---|---|
| T-044 reventa completa entre dos clientes | ✔ | ✔ | ✔ |
| T-044 cancelar una compra (RN-27) | ✔ | ✔ | ✔ |
| T-044 función cancelada: reembolso y cambio | ✔ | ✔ | ✔ |
| T-045 cambio grande de precios aprobado por otro gerente | ✔ | ✔ | ✔ |
| Lector (`fase4-lector`, 4 pruebas, con la duda 247 corregida) | ✔ ×4 | ✔ ×4 | ✘ ×4 (duda 90) |

**WebKit y el lector (duda 90, nueva):** las 4 pruebas fallan esperando el manifiesto. Una sonda (fuera del repositorio) muestra que en WebKit, tras registrar el lector, marcar "Sala 5 · … El vuelo del Kuntur" y pulsar "Empezar", **no pasa nada**: no hay petición a `/ingreso/manifiesto`, no hay errores en la consola y la pantalla no cambia. Con la misma sonda, Chromium pide el manifiesto y empieza los latidos. Pasa igual con la versión anterior del archivo de pruebas (sin mi cambio de la duda 247), así que no viene de la prueba. En la fase 5 el lector pasaba 12 de 12 en WebKit. Lo clasifico como **posible error del código en WebKit** (pantalla de la puerta); pido a la implementadora revisarlo.

#### b. Dudas de la implementadora sobre mis pruebas

| Duda | Decisión |
|---|---|
| 266 | **Prueba mal** (E07 §14, E06 §9: mínimo 10 caracteres). Corregida en el borde (9 y 10) |
| 253 | **Prueba mal** (E07 §4 `[caché 10 s]`; V03 §1 regla 6). Ahora consulta hasta 15 s |
| 287 | **Prueba mal** (V03 §2: "tras `POST /reloj` conviene ejecutar el trabajo"). Ahora fuerza `expirar_apartados` también antes de la primera compra |
| 292 | **Prueba mal**: había varias funciones de `andes` a las 5:00 p. m. en una Sala 2. Ahora pulsa el chip del día de `fn_segunda` (nombre como "jue 19 nov", calculado en hora de Lima) antes del horario, como en el paso 1 de E12 §2. Pasa en los tres motores |
| 293 | **Prueba frágil**: tras publicar y tras cancelar, la prueba espera ahora el estado en la API con `expect.poll` (oferta `publicada`; entradas `anulada` **y** reembolso `cancelacion_cliente` en la misma lectura, por la lectura no atómica que describe la duda) y después el texto |
| 247 | **Prueba frágil**: la casilla se elige ahora por la sala **y** la hora de inicio de `fn_ingreso` (12 h o 24 h), leída de `GET /funciones/{id}`. Pasa en Chromium y Firefox |
| 283 | La prueba (CA-RF-ADM-04-3) leía la bandeja de `admin_ti` una sola vez. El cambio de soporte (despacho en cascada) es coherente con V03 §2 ("espera a que termine"). Aun así, la prueba ahora consulta hasta 30 s forzando `despachar_outbox` (V03 §1 regla 6). Pasa |

#### c. Respuestas a mis dudas de la fase 6

| Mi duda (respuesta) | Estado | ¿Fijar en el diseño? |
|---|---|---|
| 77 (233) | Cerrada: `409 OFERTA_NO_DISPONIBLE` | Sí: E07 §9 |
| 78 (234, 270) | Cerrada: la cortesía es de la cuenta de cliente cuyo correo es `destinatario_correo` | Sí: E09 §16 |
| 79 (235, 257, 267) | Cerrada: formas de `oferta`, `opcion` y `cortesia` | Sí: E07 §6, §9, §14 |
| 88 (246) | Cerrada: el reinicio reintenta ante `40P01` (hasta 5 veces). No se repitió en esta sesión | Sí: V03 §2 (el reinicio debe tolerar actividad en curso) |
| 251 | Leída: mapa sin pase para quien tiene una opción `pendiente` de la misma película. Mis pruebas OPE-02-2 y CB-60 pasan | Sí: E07 §4 |
| 256 | Leída: se liberan todos los apartados activos de la función cancelada; CB-59 pasa | Sí: E09 §8 (a) |
| 257, 267 | Ver la 79 | Sí |
| 263 | Leída: apartado `interno` sin RN-10 ni RN-11 | Sí: E09 §16 |
| 265 | **Abierta, para el estudiante.** El correo `cortesia_emitida` no lleva el QR como imagen (E08 §2 lo pide). Mi prueba (CA-RF-GER-09-1) solo comprueba el correo con las 2 entradas, no la imagen: si se decide adjuntar el PNG, la prueba debería exigirlo | Sí: E08 §2 o el código |
| 81 (277) | Cerrada: límites y R1 con reloj real (Redis); R2 a R6 y los bloqueos con reloj de negocio | Sí: E09 §13 y E02 §13 |
| 82 (280) | Cerrada: cada token rechazado distinto cuenta | Sí: E08 §5.1 / E09 §13 |
| 75 (285) | Cerrada: el límite de `POST /apartados` es solo web; el de 5 escrituras/s por cuenta sí alcanza al personal. `kc/http.py` ya frena **toda** cuenta (también la del personal) a 4/s con ráfaga 8 en rutas que modifican; las ventanas por minuto, solo a clientes. Coincide con la decisión | Sí: E09 §13 |
| 74 (284, 285) | Sin cambios: el ritmo de las pruebas respeta los dos límites | — |
| 298, 299, 301 | Leídas: `GET /admin/funciones` para `preventa.administrar` (con `sede_id`); el mapa para `asiento.bloquear` y `cortesia.emitir`; ids de sede deterministas. Ninguna prueba mía esperaba lo contrario. Las pruebas de pronóstico usan `GET /admin/funciones` con `operaciones` | Sí: E07 §4, §12; E10 §4; V03 §3 |
| 302 | Leída: no afecta a mis pruebas | — |
| 85 ("429 desde la 21") | **Abierta**: en esta regresión el primer `429` fue la petición 22 (200 ×21, en 0,02 s), como medí en la fase 5; la implementadora lo vio en la 21. El criterio sigue chocando con `burst=20` de E11 §2.2 | Sí: V02 o E11 §2.2 |
| 86 (llave con el mismo `kid`) | **Abierta**: no hay respuesta. Las pruebas siguen pidiendo las llaves sin la micro-caché | Sí: V03 §2 |

#### d. Duda 303 (cambio grande con una vigencia anterior a la versión vigente)

E09 §2.6 compara el borrador "con la versión que estará vigente en `vigente_desde`", y nada impide un `vigente_desde` en el pasado (mi duda 19). Si es anterior al inicio de la versión vigente, no hay con qué comparar y la versión queda `aprobada` sin segundo gerente. **El diseño permite ese hueco**: no se escribió una prueba, va como duda 89. Con la regla de E06 §4 (rige la `aprobada` con mayor `vigente_desde ≤ t`), esa versión no llega a regir mientras haya una posterior sin `vigente_hasta`, pero queda aprobada sin control y regiría en cuanto venzan todas las posteriores.

#### e. Pruebas escritas antes que esperaban la fase 7

| Tarea | Prueba | Revisión |
|---|---|---|
| T-046 | CA-RF-FIN-01-1 (`test_fase3_avisos.py`): diferencia `pago_sin_compra` `resuelta` y notificación a finanzas | Verifica el criterio. La notificación ya pasa; la diferencia espera `GET /admin/conciliacion/diferencias` |
| T-046 | Auditoría de CA-RF-TAQ-04-3, CA-RF-GER-08-2, CA-RF-GER-09-1 y CA-RF-GER-16-1 | Verifican el criterio con `GET /admin/auditoria` filtrado por `accion`. La de GER-08-2 mira hasta 200 registros sin filtro, pero reinicia el escenario (la semilla no trae registros): basta. La duda 14 sigue abierta |
| T-048 | CA-RF-CLI-20-1 y CA-RNF-LEG-01-1 (`test_fase1_cuentas_cliente.py`) | Siguen valiendo; 20-2 a 20-4 están en el archivo nuevo. LEG-01-1 ("el borrado es efectivo") lo cubre CA-RF-CLI-20-3 |
| T-049 | CA-RF-GER-02-2 con "Baja demanda esperada" | **Escrita ahora** en `test_fase7_pronostico.py` |
| T-051 | CA-RF-CLI-14-1 completo | La API ya está en las fases 3 (compra) y 6 (reventa vendida, función cancelada). **La pantalla, escrita ahora** en `fase7-notificaciones.spec.ts` |

### 1. Qué se añadió

- `kc/finanzas.py`: conciliación (ruta `ejecuciones` y trabajo `conciliacion_diaria`), diferencias (todas o de un cargo), resolución, cargo desconocido, reembolsos manuales con `Idempotency-Key` (el reintento recibe la **misma** clave), lista de reembolsos y lectura de los CSV (`Reporte`: comprueba el BOM, separa por `;`, busca columnas por nombre y lee el dinero con `Decimal`, también con coma decimal).
- `kc/auditoria.py`: consulta con filtros y todas las páginas; registro de una acción y entidad (con espera corta); verificación (INV-17); "sin datos personales"; correo del ancla a `admin_ti`, del que se extrae el hash de 64 hexadecimales.
- `kc/reclamos.py`: hoja de reclamación de E07 §10.1 con datos reconocibles; presentar (público o cliente); seguimiento; atención y respuesta; correos de constancia y respuesta; avisos en la bandeja; plazo en días hábiles (acepta lunes a viernes, con o sin feriados nacionales; duda 96).
- `kc/privacidad.py`: cliente con registro completo; código reciente; borrado; descarga; registros de `docker compose logs` desde una hora dada y búsqueda de valores; fila de `cuenta` por SQL.
- `kc/pronostico.py`: semana de cine siguiente (jueves), corridas, funciones, dulcería y las métricas MAPE por pliegue (forma no fijada; duda 98).
- `kc/panel.py`: `GET /admin/panel` y búsqueda de filas y campos por valor y nombre (duda 99).
- `kc/sql.py`: SQL en una transacción de solo lectura con `docker compose exec db psql` (como `make invariantes`); `kuntur_lectura` no existe y se usa `kuntur` con `default_transaction_read_only=on` (duda 91).
- Marcador `fase7` en `pyproject.toml`. Aceptación: `test_fase7_finanzas.py` (10), `test_fase7_auditoria.py` (11 funciones, 22 casos), `test_fase7_reclamos.py` (14 funciones, 32 casos), `test_fase7_privacidad.py` (10), `test_fase7_pronostico.py` (9 funciones, 13 casos, 2 `lento`), `test_fase7_panel.py` (7 funciones, 11 casos). E2E: `fase7-reclamos.spec.ts` (2), `fase7-notificaciones.spec.ts` (1), `fase7-privacidad.spec.ts` (4).
- Correcciones de la fase 6 (paso 0): `test_fase6_cancelaciones.py`, `test_fase6_cortesias.py`, `test_fase6_antifraude.py`, `fase6-reventa.spec.ts` y `fase4-lector.spec.ts`.

Ritmo: ningún helper nuevo llama sin el `Usuario` de `kc/http.py`, que frena a toda cuenta (cliente o personal) a 4 escrituras/s con ráfaga 8 (duda 285). `POST /autenticacion/codigos` admite 3 por correo cada 10 min con tiempo real: en `test_fase7_privacidad.py` ningún correo pide más de 3.

Reloj en cada archivo (el simulador y Mailpit usan el reloj real, V03 §2):
- **Finanzas:** sin moverlo, salvo las dos últimas (cada una reinicia el escenario): adelantan hasta el día siguiente a las 03:05 de Lima y fuerzan `conciliacion_diaria`. "El día anterior" del trabajo es entonces el día real en que el simulador fechó los cargos, así que los dos relojes coinciden (duda 25). La resolución manual adelanta 1 h para el reintento del reembolso.
- **Auditoría:** solo la última (ancla) adelanta hasta las 00:06 del día siguiente.
- **Reclamos:** las dos últimas: `vigilar_reclamos` adelanta hasta el día hábil anterior al vencimiento a las 08:05; la del sábado reinicia el escenario y adelanta hasta el próximo sábado a las 10:00.
- **Privacidad:** solo el borrado tras un reembolso pendiente adelanta 2 min (espera creciente de `procesar_reembolsos`). El código del borrado se pide justo antes (E10 §2.3: últimos 10 min de negocio).
- **Pronóstico y panel:** no lo mueven.

### Criterio → prueba → estado

Hoy toda la fase 7 falla por "aún no implementado", salvo lo indicado.

| Criterio | Archivo | Estado |
|---|---|---|
| CA-RF-FIN-01-1 (diferencia resuelta sola; notificación a finanzas) | `test_fase3_avisos.py` (fase 3) | escrita; la diferencia espera T-046 |
| CB-24 con `conciliacion_diaria` (una diferencia, un reembolso total, resuelta sola; repetir no duplica; bandeja de finanzas) | `test_fase7_finanzas.py` | escrita; T-046 |
| CA-RF-FIN-01-2 (+ CB-22: aviso repetido) | `test_fase7_finanzas.py` | escrita; T-046 |
| E07 §14 resolución manual de una diferencia (`resuelta_por`, auditoría `conciliacion.diferencia_resuelta`, otra vez → `ESTADO_INVALIDO`) | `test_fase7_finanzas.py` | ambigua (duda 95); T-046 |
| CA-RF-FIN-02-1 (entrada `anulada`, asiento `libre`, auditoría con actor, simulador, cuadre) | `test_fase7_finanzas.py` | ambigua (duda 94); T-046 |
| CA-RF-FIN-02-1 sin motivo, motivo de 9 caracteres, en blanco → `VALIDACION` (borde: 10 se acepta) | `test_fase7_finanzas.py` | escrita; T-046 |
| CA-RF-FIN-02-1 monto mayor al saldo → `VALIDACION` (antes y después de un parcial); INV-07 | `test_fase7_finanzas.py` | escrita; T-046 |
| E03 §7.5 / INV-07 el mismo reintento no duplica; misma clave con otro cuerpo → `IDEMPOTENCIA_CONFLICTO` | `test_fase7_finanzas.py` | escrita; T-046 |
| CA-RF-FIN-03-1 (`ventas.csv`: una fila por compra completada, totales; `reembolsos.csv`; `cortesias.csv`; BOM y `;`; celdas con `=` → `'=`) | `test_fase7_finanzas.py` | ambigua (duda 93); T-046 |
| E10 §4 permisos de finanzas (5 roles y un cliente → `SIN_PERMISO`; sin TOTP → `MFA_REQUERIDO`) | `test_fase7_finanzas.py` | escrita; T-046 |
| CA-RF-FIN-04-1 (precio, cortesía y reembolso con actor y fecha; filtros por acción, entidad, actor y fechas; 4 roles → `SIN_PERMISO`) | `test_fase7_auditoria.py` | escrita; T-046 |
| E02 §15 acciones de las fases 0 a 6 sin datos personales (`parametro.modificado`, `personal.*`, `funcion.creada`, `funcion.cancelada`, `asiento.*`, `caja.turno_*`) | `test_fase7_auditoria.py` | escrita; T-046 |
| E07 §1 paginación de la auditoría | `test_fase7_auditoria.py` | escrita; T-046 |
| CA-RF-ADM-03-1 / INV-17 (`integra`, `registros`, `ultimo_hash`, `seq` sin huecos) | `test_fase7_auditoria.py` | escrita; T-046 |
| CA-RF-ADM-03-2 la aplicación no puede alterar la auditoría (privilegios y disparador, por el catálogo) | `test_fase7_auditoria.py` | escrita (**pasa**) |
| CA-RF-ADM-03-2 / CB-68 registro alterado o borrado → `integra: false` | `test_fase7_auditoria.py` | **se omite** (duda 92) |
| E09 §12 ancla diaria por correo con el hash del cierre; no se repite | `test_fase7_auditoria.py` | escrita; T-046 |
| CA-RF-CLI-22-1 (número, `vence_en` a 15 días hábiles, seguimiento `registrado` sin datos personales) | `test_fase7_reclamos.py` | ambigua (duda 96); T-047 |
| CA-RF-CLI-22-1 constancia por correo en ≤ 30 s | `test_fase7_reclamos.py` | escrita; T-047 |
| CA-RF-CLI-22-1 con cuenta (`GET /yo/reclamos`, bandeja, otro cliente no lo ve) | `test_fase7_reclamos.py` | escrita; T-047 |
| CA-RF-CLI-22-1 plazo desde un sábado | `test_fase7_reclamos.py` | ambigua (duda 96); T-047 |
| CA-RF-CLI-22-2 (atención, respuesta < 20 → `VALIDACION`, `respondido`, correo, auditoría sin datos personales) | `test_fase7_reclamos.py` | escrita; T-047 |
| CA-RF-CLI-22-2 código incorrecto o número inexistente → `NO_ENCONTRADO` | `test_fase7_reclamos.py` | escrita; T-047 |
| Responder dos veces → `ESTADO_INVALIDO` | `test_fase7_reclamos.py` | ambigua (duda 96); T-047 |
| CA-RNF-LEG-03-1 (API) 10 campos obligatorios y 6 valores inválidos → `VALIDACION`; menor con apoderado → `201` | `test_fase7_reclamos.py` | escrita; T-047 |
| CA-RNF-LEG-03-1 aviso de `vigilar_reclamos` (solo el pendiente, solo a su sede) | `test_fase7_reclamos.py` | ambigua (duda 96); T-047 |
| CB-72 supervisor de CUS (no lo ve, `SIN_PERMISO`); finanzas sí; 5 roles y un cliente → `SIN_PERMISO` | `test_fase7_reclamos.py` | escrita; T-047 |
| CA-RF-CLI-20-2 (todo lo del titular, nada de otro, sin el token de sesión) | `test_fase7_privacidad.py` | escrita; T-048 (y T-047 para el reclamo) |
| CA-RF-CLI-20-4 / CB-69 entrada vigente futura | `test_fase7_privacidad.py` | escrita; T-048 |
| CB-69 reembolso sin completar | `test_fase7_privacidad.py` | escrita; T-048 |
| CA-RF-CLI-20-3 (sesiones, SQL de `cuenta` y `compra`, comprobantes, auditoría, registro nuevo con el mismo correo) | `test_fase7_privacidad.py` | escrita; T-048 |
| E10 §2.3 código incorrecto o ausente | `test_fase7_privacidad.py` | escrita; T-048 |
| CA-RNF-LEG-04-1 (API) contenido de la política de cancelación | `test_fase7_privacidad.py` | escrita; T-048 (el documento existe pero no recoge RN-28 ni RN-30) |
| RNF-SEG-08 / V03 §4 ningún dato personal ni secreto en los registros | `test_fase7_privacidad.py` | ambigua (duda 101); **pasa** hoy casi en vacío |
| CA-RNF-DAT-01-1 corrida de la semilla (6 pliegues, MAPE del modelo < línea base) | `test_fase7_pronostico.py` | ambigua (duda 98); T-049 |
| CA-RNF-DAT-01-1 corrida nueva por la ruta (`lento`) | `test_fase7_pronostico.py` | escrita; T-049 |
| CA-RF-OPE-04-1 una fila por función de la semana (semilla, sin los alias); dulcería por producto y día | `test_fase7_pronostico.py` | escrita; T-049 |
| CA-RF-OPE-04-1 tras `pronostico_semanal` (LOL y CUS, `lento`) | `test_fase7_pronostico.py` | escrita; T-049 |
| CA-RF-GER-02-2 "Baja demanda esperada" (−15 % con `ocupacion_esperada` ≤ 0,30; control sin ella) | `test_fase7_pronostico.py` | escrita; T-049 |
| E10 §4 / CB-72 pronóstico (operaciones de LOL con CUS → `SIN_PERMISO`; 5 roles y un cliente) | `test_fase7_pronostico.py` | escrita; T-049 |
| CA-RF-GER-12-1 ventas por día, medios de pago y tipos de entrada (cruzados con 3 compras y una sin pagar) | `test_fase7_panel.py` | ambigua (duda 99); T-050 |
| CA-RF-GER-12-1 ocupación por sede | `test_fase7_panel.py` | ambigua (duda 99); T-050 |
| CA-RF-GER-12-1 pronóstico frente a lo real | `test_fase7_panel.py` | ambigua (duda 99); T-050 (y T-049) |
| E10 §4 panel solo gerencia | `test_fase7_panel.py` | escrita; T-050 |
| T-051 presentar un reclamo y verlo respondido (dos contextos) | `e2e/pruebas/fase7-reclamos.spec.ts` | ambigua (duda 97); T-051 |
| CA-RNF-LEG-03-1 (E2E) el pie de toda pantalla del cliente; formulario vacío no se envía | `e2e/pruebas/fase7-reclamos.spec.ts` | ambigua (duda 97); T-051 |
| CA-RF-CLI-14-1 completo en pantalla (3 avisos, uno en vivo, leído) | `e2e/pruebas/fase7-notificaciones.spec.ts` | ambigua (duda 97); T-051 |
| E12 §11 registro (casillas separadas, sin marcar, marketing opcional) | `e2e/pruebas/fase7-privacidad.spec.ts` | escrita (**pasa** en Chromium) |
| E12 §11 Mi cuenta → Privacidad (marketing, descargar, explicación del borrado) | `e2e/pruebas/fase7-privacidad.spec.ts` | ambigua (duda 97); T-051 |
| CB-69 / RF-CLI-20 borrar la cuenta desde la pantalla | `e2e/pruebas/fase7-privacidad.spec.ts` | ambigua (duda 97); T-051 |
| CA-RNF-LEG-04-1 (E2E) la pantalla de pago enlaza la política | `e2e/pruebas/fase7-privacidad.spec.ts` | escrita (**pasa** en Chromium) |

### Resultado de la ejecución (2026-11-17, con T-001 a T-045 hechas)

- **Aceptación de la fase 7** (`-m fase7`, 98 casos, con las `lento`, 70 s): **2 pasan, 1 se omite, 86 fallan, 9 `ERROR`** (los `ERROR` son la preparación de las fixtures de módulo de reclamos y panel).
  - **Pasan (2):** CA-RF-ADM-03-2 (`kuntur_app` sin UPDATE, DELETE ni TRUNCATE en `auditoria` y `auditoria_ancla`; disparador `auditoria_inmutable` activo) y RNF-SEG-08 (sin datos personales ni secretos en los registros; casi en vacío, duda 101).
  - **Se omite (1):** CB-68 alterado o borrado (duda 92).
  - **Aún no implementado (95):**
    - **T-046 (30):** `GET /admin/auditoria`, `…/verificacion`, `GET /admin/conciliacion/diferencias`, `POST /admin/reembolsos-manuales` → `404`; el trabajo `conciliacion_diaria` → `404 "Ese trabajo no existe"`. La preparación de auditoría (parámetros, versión de precios, personal, funciones, bloqueos, cortesía, cancelación, turno de caja) sí corrió entera.
    - **T-047 (32):** `POST /reclamos` → `404` (también `GET /admin/reclamos`; `vigilar_reclamos` no existe).
    - **T-048 (9):** `DELETE /yo` y `GET /yo/datos` → `404` (CA-RF-CLI-20-2 se corta antes, en `POST /reclamos`, T-047). CA-RNF-LEG-04-1 (API): `GET /documentos-legales/politica_cancelacion` existe (versión 1.0), pero el texto no recoge RN-28 (revender pasado el plazo) ni RN-30 (el reembolso anula las entradas y libera los asientos), ni dice "100 %". La prueba ya acepta "120 minutos" como las 2 horas de RN-27 (la primera versión exigía "2 horas": era un error mío y se corrigió).
    - **T-049 (13):** `/admin/pronosticos/*` → `404`; `pronostico_semanal` no existe.
    - **T-050 (11):** `GET /admin/panel` → `404`; la fixture también llama a `/admin/pronosticos/funciones` (T-049).
  - **El código está mal: 0.**
- **E2E de la fase 7** (7 pruebas; Chromium, Firefox y WebKit en Docker, el mismo resultado en los tres): **2 pasan, 5 fallan.**
  - **Pasan:** E12 §11 en el registro (dos casillas obligatorias y separadas, sin marcar; marketing opcional; sin privacidad no hay cuenta) y CA-RNF-LEG-04-1 (la pantalla de pago enlaza la política, que dice "120 minutos" y "48 horas").
  - **Aún no implementado, T-051 (5):** no hay enlace al Libro de Reclamaciones en el pie (la navegación "Documentos legales" tiene solo términos, privacidad y cancelación), ni `/notificaciones` ("Esta página no existe"), ni la sección "Privacidad" en `/cuenta`. La E2E de notificaciones llega hasta la pantalla: la compra, la reventa vendida y la API de la bandeja ya funcionan.
  - Dos errores míos salieron en la primera corrida y se corrigieron: publicaba la reventa a 18,00 cuando ese día la entrada costaba menos (`NO_REVENDIBLE`, RN-31; ahora usa su precio), y esperaba una pestaña nueva para la política (ahora acepta la misma pestaña).
- **Regresión** (`-m "(fase3 or fase4 or fase5 or fase6) and not lento"`, 14 min 46 s): **244 pasan, 11 fallan, 1 se omite, 0 `ERROR`.**
  - Duda 46 (6): SIS-02-1 ×3, SIS-02-2, F09, F13.
  - Aún no implementado, T-046 (3): FIN-01-1 (diferencia), TAQ-04-3 (auditoría), GER-09-1 (auditoría).
  - Duda 85 (1): "429 desde la 21" (fue la 22).
  - Intermitente (1): F03 (duda 57, la misma firma: `D-14` y `D-15` `vendido` donde se esperaba `libre`). Sigue sin clasificarse como error del código.
  - El código está mal: 0.
- **`make invariantes`:** pasa; 17 de 17 sin filas (ya no se omite ninguna).
- **WebKit, fase 6 y lector:** ver 0.a (lector ✘ ×4, duda 90).

### Cómo se corre cada parte

| Qué | Comando |
|---|---|
| Aceptación de la fase 7 | `cd pruebas && uv run pytest aceptacion -m fase7` (sin las corridas de pronóstico: `-m "fase7 and not lento"`) |
| Un archivo | `cd pruebas && uv run pytest aceptacion/test_fase7_reclamos.py` (cada archivo reinicia el escenario; las pruebas que mueven el reloj van al final o reinician) |
| SQL de solo lectura | Lo usan `kc/sql.py` y `make invariantes`: necesita `docker compose` en la raíz del repositorio |
| Registros (RNF-SEG-08) | La última prueba de `test_fase7_privacidad.py` lee `docker compose logs --since <inicio del archivo>` de `api-1`, `api-2`, `worker`, `proxy` y `db` |
| E2E de la fase 7 | `cd pruebas/e2e && pnpm exec playwright test fase7`; tres motores con `KC_E2E_TODOS=1` (WebKit en Docker, nota de entorno de `avance/implementadora.md`; para el simulador hace falta pasar también `-e KC_PASARELA_CLAVE_PUBLICA=…`) |
| Regresión | `cd pruebas && uv run pytest aceptacion -m "(fase3 or fase4 or fase5 or fase6) and not lento"` |
| Invariantes | `make invariantes` |

### Dudas nuevas

89. **Duda 303: publicar un cambio grande con una vigencia anterior a la versión vigente.** E09 §2.6 compara solo con "la versión que estará vigente en `vigente_desde`", y ni E07 §13 ni E09 impiden un `vigente_desde` pasado (mi duda 19). Si es anterior al inicio de la vigente, no hay con qué comparar y la versión queda `aprobada` sin segundo gerente (RN-21). Por E06 §4 no rige mientras exista una versión posterior sin `vigente_hasta`, pero queda aprobada sin control y regiría si todas las posteriores tuvieran `vigente_hasta` ya vencido. **El diseño lo permite**; no escribí prueba. Propongo exigir `vigente_desde ≥ ahora` al publicar, o comparar también con la vigente en el momento de publicar.
90. **WebKit: el lector de la puerta no empieza** (ver 0.a). En WebKit 1.49.1 (Docker), "Empezar" no pide el manifiesto ni muestra error; en Chromium y Firefox sí. En la fase 5 pasaba 12 de 12. Lo clasifico como posible error del código en WebKit; pido a la implementadora reproducirlo (la sonda está descrita en 0.a: registrar, marcar la casilla de `fn_ingreso`, "Empezar", esperar 20 s y listar las peticiones).
91. **`kuntur_lectura` no existe** (V03 §1). Las pruebas que dicen "por SQL" (CA-RF-CLI-20-3) y la lectura de privilegios de CA-RF-ADM-03-2 entran como `kuntur` con `default_transaction_read_only=on`: no pueden escribir. Amplía la duda 6. Pido crear el rol de solo lectura.
92. **CB-68 / CA-RF-ADM-03-2 ("un administrador de la base altera o borra un registro").** La verificadora solo tiene SQL de lectura y V03 §2 no da una ruta para alterar un registro. Esa mitad del criterio se **omite** (no se inventó ninguna vía). Propongo una ruta de apoyo, solo en `local` y `prueba`, como `POST /api/prueba/auditoria/alteracion {seq, modo: "datos" | "borrar"}` que actúe con el rol de migraciones, o marcar esa mitad como `Manual` con evidencia. La otra mitad (privilegios de `kuntur_app` y el disparador `auditoria_inmutable`) sí se prueba, leyendo el catálogo.
93. **Reportes CSV (E07 §14).** No se fijan: (a) las columnas (las pruebas buscan `total`/`monto`/`importe` y el código o id de la compra en cualquier celda, y aceptan la coma decimal); (b) si `desde`/`hasta` filtran por la fecha de la venta o de la función (las pruebas usan desde hoy hasta hoy + 40 días, que cubre las dos); (c) qué columna de `ventas.csv` lleva texto libre para probar "una celda que empieza con `=`" (CA-RF-FIN-03-1). Las pruebas siembran `=` en la razón social de una factura, el motivo de un reembolso manual y el de una cortesía, y exigen que aparezca en algún reporte y siempre como `'=`; (d) si `ventas.csv` cuenta las compras luego reembolsadas (las pruebas no las mezclan).
94. **Reembolso manual (E07 §14).** No se dice: (a) el monto cuando hay `entrada_ids` y no `monto` (se supone la suma de sus precios); (b) qué hace un `monto` sin `entrada_ids` (se supone un reembolso parcial que no anula entradas); (c) qué acción de auditoría lo registra (se usa `reembolso.creado` con el actor de finanzas, E09 §5.8); (d) la forma de `201 reembolso` (se suponen los campos de `compra.reembolsos`, E07 §6.2).
95. **Diferencias (E07 §14).** No hay ejemplo de `diferencia`: se suponen las columnas de E06 §7 (`referencia_pasarela`, `estado`, `resuelta_por`, `resolucion`). Resolver una diferencia ya `resuelta` → se supone `ESTADO_INVALIDO`. Tampoco se dice si `POST …/ejecuciones` acepta "hoy".
96. **Reclamos.** (a) "Días hábiles" no está definido en la especificación (A06, que no es normativo, dice "sin feriados nacionales" y que la lista es configuración); las pruebas aceptan lunes a viernes con o sin los feriados nacionales de 2026 y 2027, y no miran la hora de `vence_en`. (b) "Próximo a vencer" (`vigilar_reclamos`, CA-RNF-LEG-03-1) no tiene umbral: la prueba usa el día hábil anterior al vencimiento a las 08:05 y exige que no se avise de uno ya respondido ni a otra sede. (c) E05 no define las transiciones del reclamo: se supone que `respondido` es final (responder otra vez → `ESTADO_INVALIDO`) y no se prueba responder sin atender. (d) E07 §10 pone `codigo_seguimiento` en la consulta: el registro de accesos del `proxy` podría guardarlo (RNF-SEG-08); la prueba de registros lo buscará cuando exista T-047. (e) Los `tipo` de las notificaciones de reclamo no están fijados (duda 30): se buscan por el número o el id del reclamo.
97. **Pantallas de T-051 (E12 §3, §11).** Tomado del árbol accesible actual: pie `contentinfo` con la navegación "Documentos legales"; enlace "Hola, <nombre>: mi cuenta" a `/cuenta` (hoy con "Tus datos" y "Llaves de acceso"); en gestión, una lista "Pantallas" con un enlace por pantalla. Supuestos: el enlace "Libro de Reclamaciones" en el pie; el formulario con radios "Reclamo"/"Queja" y "Producto"/"Servicio", combo "Sede" y campos por etiqueta; la constancia con el número y el "código de seguimiento" en pantalla; el seguimiento con "Número" y "Código"; en gestión, "Reclamos" con botones /atender/ y /responder/ y el campo "Respuesta"; "Notificaciones" en el encabezado y `/notificaciones` con un `listitem` o `article` por aviso; en "Mi cuenta", "Privacidad" con un interruptor de marketing, "Descargar mis datos" (una descarga) y "Borrar mi cuenta" (pide un código enviado al correo). Si la implementadora elige otros nombres, se ajustan los selectores, no los criterios.
98. **`metricas` de la corrida (E06 §12, E07 §14).** La forma JSON no está fijada: las pruebas toman la primera lista de objetos como los pliegues y, en cada uno, la clave con `mape` y `modelo` y la de `mape` con `linea_base` (o un sub-objeto `modelo`/`linea_base` con `mape`). Pido fijarla, por ejemplo `{pliegues: [{semana, mape_modelo, mape_linea_base, wape_modelo, wape_linea_base}], mape_modelo, mape_linea_base}`.
99. **Panel (E07 §14).** Solo están los nombres de las cinco partes. No se fijan: la forma de cada una; si el rango filtra por fecha de venta (ventas, medios, tipos) o de función (ocupación, pronóstico); qué es la "ocupación por sede" (las pruebas aceptan vendidas / capacidad de las funciones del rango, con o sin los apartados, como fracción o porcentaje); ni si `pronostico_vs_real` compara entradas u ocupación (se aceptan las dos).
100. **Pronóstico y alias.** V03 §3.6 dice que las funciones con alias no tienen pronóstico, pero `pronostico_semanal` predice "cada función programada o en venta de la semana siguiente" (E09 §15.3), así que tras correrlo `fn_lunes` y `fn_sabado_noche` (en esa semana si se reinicia un martes o miércoles) tendrían `ocupacion_esperada` y sus precios exactos de V03 §3.4 podrían cambiar. Las pruebas `lento` que lo corren van al final de su archivo. Tampoco se fija qué semana cubre la corrida de la semilla: se supone la siguiente.
101. **RNF-SEG-08 en las pruebas.** "Los registros" se toman como los de `api-1`, `api-2`, `worker`, `proxy` y `db` (no `simulador` ni `correo`, que hacen de terceros). Se excluyen las líneas de `/api/prueba/*`, porque `GET /codigos-acceso?correo=` (V03 §2) lleva el correo en la consulta y el `proxy` la anota. Hoy la prueba pasa, pero casi en vacío: los flujos se cortan en los `404` de la fase 7.

**Lo que quedó sin escribir o sin probar:**
- Ninguna prueba de la fase 7 se pudo ver pasar contra el código real (T-046 a T-051 no existen), salvo las 2 de aceptación y las 2 E2E indicadas. Pueden aparecer errores de las propias pruebas cuando lleguen esas tareas, sobre todo en las formas no fijadas (dudas 93 a 99) y en los nombres de las pantallas (duda 97).
- CB-68 con un registro alterado o borrado: omitida (duda 92).
- Las diferencias `compra_sin_pago`, `monto_distinto`, `reembolso_sin_registro` y `reembolso_no_ejecutado` de la conciliación diaria: el simulador (E08 §5.4) no permite provocarlas desde fuera. Solo se prueban `pago_sin_compra` y "un día sin fallas no crea diferencias".
- CB-71 (evento entregado dos veces) solo indirectamente: repetir `conciliacion_diaria`, `conciliar_pagos` y `ancla_auditoria` no duplica nada. No hay vía para entregar dos veces un mismo evento del outbox desde fuera.
- La revisión de registros (RNF-SEG-08) pasa hoy casi en vacío: hay que repetirla cuando existan T-047 y T-048 (reclamos y borrado con datos reales).
- Las corridas de pronóstico `lento` solo llegaron hasta su primer `404`; no se sabe cuánto tardará un entrenamiento real.
- El lector en WebKit (duda 90) no se investigó más allá de la sonda: no se puede abrir `web/src`.

## Sesión del 2026-12-02 — Fase 8 de G01 (endurecimiento y cierre, T-052 a T-060)

Rama `pruebas-fase-8`. Solo se tocaron `pruebas/` y este archivo (no el cambio sin commit de `Makefile` ni `docs/entregables/`, `docs/guia-presentacion.md` y `guiones/datos_presentacion.py`). Estado del sistema: `main` en a47ad60 (fase 7 cerrada; T-052 a T-060 sin empezar). `git branch --no-merged main` solo dio `der-base-de-datos`. Antes de medir se corrió `make levantar` (`db`, `redis` y `correo` estaban detenidos; la imagen del servidor ya era la del código actual).

### 0. Pendientes

#### a. Fase 7 contra el código real

**Aceptación** (`-m fase7`, 98 casos, con las `lento`, 3 min 10 s): primera corrida, con las correcciones de 308 y 345 ya hechas, **96 pasan, 1 se omite, 1 falla**. La que falla la causó mi propia corrección de la 345 (el panel esperaba 6 adultos y ahora son 7: `A-1, A-2, B-1` + `E-1..E-4`); corregida: **97 de 98** (la omitida es CB-68, duda 92).

**E2E de la fase 7 y `fase2-asientos`, Chromium: 9 de 9.** Firefox (`fase6-gestion` + `fase7-reclamos`, 6 vueltas seguidas): 6 de 6 antes del cambio de la 359 y 4 de 4 después (Chromium y Firefox).

| Duda (implementadora) | Clasificación | Qué se hizo |
|---|---|---|
| 308 (3 pruebas de finanzas) | **prueba mal**: `kc/finanzas.py::reembolso_de` llamaba `.json()` sobre el cuerpo ya leído por `esperar_estado` | Acepta la respuesta o el cuerpo. `test_fase7_finanzas.py`: 10 de 10 |
| 345 (asiento aislado en la fixture del panel) | **prueba mal** (E09 §3.1, RN-11: con `E-1..E-3` queda `E-4` solo) | Compra el segmento entero `E-1..E-4`; esperados ajustados a 4 entradas y 7 adultos. `test_fase7_panel.py`: 11 de 11 |
| 352 (prefijo `e2e-privacidad-`) | **prueba mal**: el enlace "Hola, e2e-privacidad-…: mi cuenta" coincide con `/privacidad/` (WCAG 2.5.3 obliga a dejar el nombre, E12 §5) | El enlace se busca dentro de la navegación "Secciones de mi cuenta" (nombre de la respuesta a mi 97) y el prefijo pasa a `e2e-priv-datos`. 4 de 4 |
| 359 (reclamos en Firefox, 1 de 5) | **prueba frágil**: tras "Ver", `atender.count()` no espera; si el detalle aún no se dibujó, se saltaba "Atender" y se respondía un reclamo `registrado`, que nunca llegaba a `respondido`. Más probable en Firefox, que es más lento | Espera el detalle (botón "Atender" o campo "Respuesta") y, si atiende, espera `en_atencion` (E02 §6) en la API. No se reprodujo en 6 vueltas antes del cambio, así que la causa es una deducción |
| 360 (conexiones SSE por página) | **prueba frágil** ante una pantalla con dos canales | `fase2-asientos.spec.ts` solo simula las conexiones cuyo `?canal=` incluye `funcion:<id>`; las demás van al servidor (`route.continue`) |
| Respuesta a mi 97 | Leída: los nombres que se usaron coinciden con lo que suponían las pruebas | Ningún cambio, salvo el de la 352 |

### 1. Qué se añadió

**Aceptación (`-m fase8`, corren con `make probar-aceptacion`):**
- `test_fase8_permisos.py` (215 casos, 4 min 20 s): CA-RF-ADM-01-1 sin escribir a mano lo esperado de cada ruta. Lee `x-kc-acceso` de cada una de las 139 operaciones de `openapi.json` y la tabla de E10 §4 (copiada en `MATRIZ`) y llama cada operación con 13 identidades (anónimo, cliente y las 11 cuentas de personal de V03 §3.5), cada una con el `sede_id` de su sede. Toda ruta que modifica recibe como cuerpo campos de tarjeta (`numero`, `cvv`): con `extra='forbid'` un rol autorizado solo puede recibir `VALIDACION`, así la matriz no cambia nada **y** a la vez prueba CA-RNF-SEG-04-2 (además tiene su propia prueba por ruta). Aparte: sede ajena con recursos reales (aforo, lectores, cancelar, bloquear y cambiar `fn_cusco` desde LOL → `SIN_PERMISO` y la función sigue igual), sede propia, gerencia en todas las sedes, pronóstico de otra sede, V01 §6 "segundo factor" (personal sin TOTP en las 120 rutas protegidas), "recursos ajenos" (compra, comprobantes, PDF, entrada, apartado y oferta de otro cliente → 404), "manipulación de precio y estado" (`precio`, `estado`, `total`, `cuenta_id`, `rol`, `resultado` en apartar, comprar, pagar y `PATCH /yo` → `VALIDACION`) y cerrar la sesión (al final, porque la cierra).
- `test_fase8_seguridad.py`: cifrados débiles (resto de SEG-03-1), SEG-04-1 (tarjeta con CVV y titular reconocibles y Yape con celular reconocible; se busca en `pg_dump --data-only`, en los registros y en Mailpit), SEG-05-1 (dos reclamos con el mismo DNI y teléfono, `PATCH /yo {telefono}` y una boleta con DNI; ninguna columna `*_cifrado` guarda el valor en claro y dos cifrados del mismo valor difieren), SEG-06-1 (`gitleaks` si está instalado; el servidor no completa el arranque con `KC_CLAVE_DATOS` vacía o de 16 bytes, probado con `docker compose run --no-deps api-1`) y SEG-08-1 (recorrido completo con datos reconocibles; registros de `api-1`, `api-2`, `worker`, `proxy` **y** `simulador`, también cookie, código de acceso, código de seguimiento y `token_qr`). No se repiten las de fases anteriores (SEG-03-1 y 09 en `test_fase5_proxy.py`, CSP en `fase3-compra.spec.ts`, QR, avisos, CSRF, auditoría y CS-35).
- `test_fase8_documentos.py` (34 casos): los criterios `Doc` y la evidencia de los `Manual`. Solo lee `docs/`, `.github/workflows/` e `infra/observabilidad/`. REN-05-1 (planes de Q1 a Q5: `BUFFERS`, `Execution Time` < 50 ms, índice de E06 §13), REN-08-1 (`estres.md`), V01 §4.7 (`antes-y-despues.md`), V01 §12 (una carpeta por prueba de §4), SEG-01-1 (columnas "Controles" y "Prueba" de cada `AM-xx` de A05), SEG-02-1 (lista ASVS y ZAP sin altos), SEG-07-1 (`seguridad.yml` con las siete herramientas e informes), FIA-04-1, USA-02-1 (recalcula el SUS de cada fila con la fórmula de E12 §10), recorrido manual de E12 §5, MAN-03-1, MAN-01-1 (informe por módulo y `ci.yml`), MAN-02-1, MAN-04-1, OPE-03-1 (tablero con SLO-1 a SLO-4 y presupuesto), las 7 alertas de E11 §6.5, `despliegue.yml` y la evidencia de OPE-01-1, 01-2, 02-1 y 02-2.
- `test_fase8_observabilidad.py`: métricas de E11 §6.2, etiquetas sin identificadores, alertas cargadas, traza completa de una compra por `X-Traza-Id` (OPE-01-1) y `ErroresAltos` con `error_500` durante 7 min (OPE-01-2, `lento`). **Se omiten** sin `KC_URL_PROMETHEUS` / `KC_URL_TEMPO` (duda 111).
- Marcador `fase8` en `pyproject.toml`.

**E2E (`pruebas/e2e`):**
- `fase8-accesibilidad.spec.ts` (10 pruebas): `@axe-core/playwright` 4.10.1 (dependencia nueva de `pnpm`, versión fija), etiquetas `wcag2a`, `wcag2aa`, `wcag21a` y `wcag21aa`; fallan solo los impactos `serious` y `critical` (CA-RNF-USA-03-1); todas las violaciones quedan adjuntas al informe. Cubre: las 5 pantallas del flujo (con un asiento elegido y con "factura" abierta), la sala de espera (preventa propia a 1/min con 3 personas delante), 11 pantallas más del cliente (cartelera, ficha, mis entradas, mis compras, notificaciones, mi cuenta, Libro de Reclamaciones, documentos legales, ingresar) y la portada y cada enlace de la navegación de taquilla, puerta y gestión para 7 cuentas del personal. CA-RNF-USA-03-2 ya estaba (teclado en `fase3-compra.spec.ts`; nombre accesible en `fase2-asientos.spec.ts`).
- `fase8-humo-demo.spec.ts`: E11 §5.3 contra `KC_URL_DEMO` (salud con el despertar de Render, CS-35, cartelera, manifiesto, HSTS y, con `KC_DEMO_SESION`/`KC_DEMO_CSRF`, una compra completa). Se omite sin `KC_URL_DEMO`.

**Carga (`pruebas/carga`, a mano; no corren con `make probar-aceptacion`):**
- Generador: los recorridos registran `compra_id` (4.5 "0 compras perdidas"); el usuario sigue las reglas del cliente de E07 §5 en cualquier ámbito (sala previa, `estado` cada `sondeo_seg` ± 1 s, `turnos/mio` al llegar su turno, agotado, hasta 5 reintentos con espera) y escribe `turnos-NN.csv`; `--estres` (500/min + 250 cada 3 min, V01 §4.6) y `python -m generador.estres <carpeta>` (punto de quiebre, margen y CPU por contenedor por escalón).
- `python -m generador.llegada` (4.2): reinicia `carga`, pide las sesiones, mueve la apertura si hace falta (duda 114), programa 5 000 llegadas en la sala previa y 15 000 tras abrir, muestrea la fila cada 1 s, cambia el ritmo a 300/min en el minuto 5, intercala 1 000 peticiones sin pase y evalúa REN-06-1, ESP-02-1 (ventanas de 60 s y cambio en ≤ 2 s), RN-40 (Spearman), ESP-03, ESP-04, ESP-05 y FIA-03-1 (`llegada.md`).
- `k6/mismo_asiento.js` y `mismo_asiento.sh` (4.3, CA-RNF-FIA-01-1): 1 000 VU con barrera de hora común, 20 rondas por una butaca más 3 de la variante (3 butacas en 6 órdenes distintos), el ganador cancela a mitad del periodo, umbrales por ronda (`count==1` ganadores y `count==999` `ASIENTO_NO_DISPONIBLE`, 0 `5xx`, p99 < 1 s). El envoltorio levanta `docker-compose.carga.yml`, reinicia `base`, revisa INV-01, 03 y 11, el cuadre y que el registro de `db` no tenga "deadlock detected". Con `CAOS=1` mata `api-1` en la ronda 5 (V01 §5) y solo exige "a lo sumo un ganador".

**Caos (`pruebas/caos`, fuera de `testpaths`):**
- `test_f20_reinicio_db.py`: F20 (V01 §4.4; mi duda 32) en dos momentos, con el punto de falla `demorar:8000` que ya usa F16: después de cobrar y antes de cobrar. Exige estado final correcto, ≤ 1 cargo, cargo con entradas o con reembolso, ventas confirmadas antes del reinicio intactas, cuadre e INV-04 a 09; luego, que se pueda volver a comprar, y el cuadre final de CA-RNF-FIA-02-1.
- `caida.py`: corre el generador de 4.1 y actúa sobre los contenedores en los minutos de V01 §4.5 (escenario `caida`) o de §5 (`db`: `restart db` en el minuto 5; `simulador-lento`: `lenta` 5 000 ms). En paralelo, la sonda sintética de CA-RNF-FIA-03-2 (`GET /salud/listo` cada 10 s). Al final: ventana de degradación tras cada acción (≤ 30 s), compras `completada` que el generador vio y no están en la base (SQL de solo lectura), invariantes, cuadre, disponibilidad de la sonda y, con el simulador lento, cuántos `PASARELA_NO_DISPONIBLE`. Al terminar (o si se corta) deja todo arrancado y el simulador sin fallas.
- `simulacro_respaldo.py`: **no destruye nada**. `antes` guarda las compras `completada` con su hora; `despues` comprueba `salud/listo`, que existan todas las de hasta `t − 5 min`, `make invariantes` y la API, y escribe el tiempo total y la pérdida que lee `test_fase8_documentos.py`.

**Guiones (`pruebas/guiones/`):** observabilidad (OPE-01-1, 01-2, 03-1), despliegue (OPE-02-1, 02-2), simulacro (FIA-04-1), prueba con 5 usuarios con la plantilla de `sus.md` (USA-02-1), accesibilidad manual (teclado, lector de pantalla, zoom) y mutación (cómo debe ser el informe de `mutmut`; la verificadora no lo ejecuta).

### Criterio → prueba → estado

| Tarea | Criterio | Archivo | Estado |
|---|---|---|---|
| T-052 | CA-RNF-OPE-01-1 | `test_fase8_observabilidad.py` (traza por Tempo) + `guiones/observabilidad.md` + evidencia en `test_fase8_documentos.py` | **pendiente** (Manual; lo automático se omite sin `KC_URL_TEMPO`, duda 111) |
| T-052 | CA-RNF-OPE-01-2 | `test_fase8_observabilidad.py` (`lento`) + guion + evidencia | ambigua (duda 112); se omite sin `KC_URL_PROMETHEUS` |
| T-052 | CA-RNF-OPE-03-1 | `test_fase8_documentos.py` (tablero) | escrita; falla: no existe `infra/observabilidad/` |
| T-052 | E11 §6.2 y §6.5 (métricas, etiquetas, alertas) | `test_fase8_observabilidad.py`, `test_fase8_documentos.py` | escrita; se omite o falla hasta T-052 |
| T-053 | CA-RNF-REN-01-1, 02-1, 03-1, 07-1 | `carga/generador` (4.1, ya de T-029) | escrita; **pendiente de ejecución** (corrida "después" con `docker-compose.carga.yml`) |
| T-053 | CA-RNF-REN-04-1 | `test_fase4_ingreso.py`, `fase4-lector.spec.ts` (fase 4) | ya escrita |
| T-053 | CA-RNF-REN-05-1 | `test_fase8_documentos.py` (Q1 a Q5) | ambigua (duda 107); falla: no existe `docs/evidencias/planes/` |
| T-053 | CA-RNF-REN-06-1, CA-RNF-ESP-02-1, CA-RNF-FIA-03-1 | `carga/generador/llegada.py` (4.2) | ambigua (duda 114); **sin ejecutar** |
| T-053 | CA-RNF-REN-08-1 | `generador --estres` + `generador.estres` + `test_fase8_documentos.py` | escrita; **sin ejecutar**; el informe falta |
| T-053 | CA-RNF-FIA-01-1 (4.3 completa, 1 000) | `carga/k6/mismo_asiento.js`, `mismo_asiento.sh` | ambigua (duda 115); **sin ejecutar: falta k6** |
| T-053 | CA-RNF-FIA-01-2 | `test_fase2_apartados.py` (fase 2, 200 solapadas) | ya escrita |
| T-053 | CA-RNF-FIA-01-3 | `mismo_asiento.sh`, `caos/caida.py`, `generador.llegada` (los tres miran invariantes al final) | escrita; sin ejecutar |
| T-053 | CA-RNF-FIA-02-1 (4.4 completa con F20 y cuadre final) | `test_fase3_fallas.py` + `caos/test_f20_reinicio_db.py` | escrita (ver "Resultado") |
| T-053 | CA-RF-CLI-08-1 F20 | `caos/test_f20_reinicio_db.py` | escrita (ver "Resultado") |
| T-053 | CA-RNF-FIA-03-2 (sonda sintética) | `caos/caida.py` | escrita; sin ejecutar |
| T-053 | CA-RNF-FIA-05-1, 07-1 (4.5 y §5) | `caos/caida.py`, `mismo_asiento.sh` con `CAOS=1` | escrita; sin ejecutar |
| T-053 | Informe "antes y después" | `test_fase8_documentos.py` | escrita; falla: falta `antes-y-despues.md` |
| T-054 | CA-RF-ADM-01-1 | `test_fase8_permisos.py` | ambigua (dudas 102 a 104); **pasa** |
| T-054 | CA-RNF-SEG-01-1 | `test_fase8_documentos.py` | escrita; falla por AM-29 (duda 108, es del diseño) |
| T-054 | CA-RNF-SEG-02-1, 07-1 | `test_fase8_documentos.py` | escrita; falla: no existen `seguridad.yml` ni `docs/evidencias/seguridad/` |
| T-054 | CA-RNF-SEG-03-1 | `test_fase5_proxy.py` (fase 5) + cifrados débiles en `test_fase8_seguridad.py` | ambigua (duda 105); **pasa** |
| T-054 | CA-RNF-SEG-03-2 | `fase3-compra.spec.ts` (fase 3) | ya escrita |
| T-054 | CA-RNF-SEG-04-1 | `test_fase8_seguridad.py` | ambigua (duda 106); **pasa** |
| T-054 | CA-RNF-SEG-04-2 | `test_fase8_permisos.py` | ambigua (duda 117); **pasa** |
| T-054 | CA-RNF-SEG-05-1 | `test_fase8_seguridad.py` | escrita; **pasa** |
| T-054 | CA-RNF-SEG-06-1 | `test_fase8_seguridad.py` | ambigua (duda 113); el arranque **pasa**; `gitleaks` **falla** (3 hallazgos) |
| T-054 | CA-RNF-SEG-08-1 | `test_fase8_seguridad.py` | escrita; **pasa** |
| T-054 | CA-RNF-SEG-09-1, 09-2 | `test_fase5_proxy.py`, `test_fase6_antifraude.py` | ya escritas |
| T-054 | V01 §6: segundo factor, recursos ajenos, manipulación | `test_fase8_permisos.py` | escrita; **pasa** |
| T-055 | CA-RNF-OPE-02-1 | `fase8-humo-demo.spec.ts`, `guiones/despliegue.md`, evidencia | **pendiente** (no hay `demo`; duda 116) |
| T-055 | CA-RNF-OPE-02-2 | `guiones/despliegue.md`, evidencia | **pendiente** (Manual, PC limpia) |
| T-056 | CA-RNF-FIA-04-1 | `caos/simulacro_respaldo.py`, `guiones/simulacro-respaldo.md`, `test_fase8_documentos.py` | ambigua (duda 109); **pendiente** (faltan `respaldar.sh` y `restaurar.sh`) |
| T-057 | CA-RNF-USA-02-1 | `guiones/usabilidad-sus.md`, `test_fase8_documentos.py` | **pendiente** (Manual: 5 personas) |
| T-057 | CA-RNF-USA-03-1 | `fase8-accesibilidad.spec.ts` | escrita; falla (contraste, ver "Resultado") |
| T-057 | CA-RNF-USA-03-2 | `fase3-compra.spec.ts`, `fase2-asientos.spec.ts` | ya escrita; la parte con lector de pantalla queda en `guiones/accesibilidad-manual.md` |
| T-058 | CA-RNF-MAN-03-1 | `test_fase8_documentos.py`, `guiones/mutacion.md` | ambigua (duda 110); falla: falta el informe |
| T-060 | CA-RNF-MAN-01-1 | `test_fase8_documentos.py` | ambigua (duda 110); `ci.yml` **pasa**; el informe por módulo falta |
| T-060 | CA-RNF-MAN-02-1 | `test_fase8_documentos.py` | escrita; falla: `ci.yml` no tiene el trabajo `aceptacion` (E11 §5.1) |
| T-060 | CA-RNF-MAN-04-1 | `test_fase8_documentos.py` | escrita; **pasa** (G04 tiene todos los RNF de V02) |
| T-059 | Contrato con `KC_PASARELA=mercadopago` | — | sin criterio de caja negra (opcional; la batería de contrato es de la implementadora) |

### Resultado de la ejecución (2026-12-02, con T-001 a T-051 hechas y T-052 a T-060 sin empezar)

- **Aceptación de la fase 8** (`-m fase8`, 264 casos, con las `lento`, 6 min 42 s): **226 pasan, 5 se omiten, 33 fallan.**
  - **Pasan contra el código real (226):** toda la matriz de permisos (CA-RF-ADM-01-1, 139 operaciones × 13 identidades), CA-RNF-SEG-04-2 en las 60 rutas con cuerpo, sede ajena y propia, segundo factor en las 120 rutas protegidas, recursos ajenos, manipulación de precio y estado, cifrados débiles, SEG-04-1 (tablas, registros y correos), SEG-05-1, el arranque sin `KC_CLAVE_DATOS`, SEG-08-1 (también con el `simulador`), MAN-01-1 en `ci.yml` y MAN-04-1. **No encontraron ningún error del código.**
  - **Se omiten (5):** observabilidad, sin `KC_URL_PROMETHEUS` ni `KC_URL_TEMPO` (T-052).
  - **Aún no implementado (33):** 32 de `test_fase8_documentos.py` porque faltan las evidencias y flujos de T-052 a T-060 (`docs/evidencias/planes/`, `seguridad/`, `respaldo/`, `mutacion/`, `cobertura/`, `observabilidad/`, `despliegue/`, `accesibilidad/`, `usabilidad/sus.md`, `carga/estres.md`, `carga/antes-y-despues.md`, las carpetas de V01 §12, `seguridad.yml`, `despliegue.yml`, `infra/observabilidad/` y el trabajo `aceptacion` de `ci.yml`), salvo SEG-01-1, que falla por AM-29 (duda 108, del diseño). Y **`gitleaks`: 3 hallazgos `generic-api-key`** en el historial (dos en archivos de pruebas y uno en un esquema de `cuentas`; vistos solo la ruta y la regla, el valor sale censurado). Seguramente falsos positivos; resolverlos (lista de permitidos o cambio) es de T-054.
  - Correcciones mías durante la sesión (errores de mis pruebas, no del código): en la matriz, las cuentas de CUS recibían el `sede_id` de LOL (el `SIN_PERMISO` era correcto), `canal=1` sin formato válido, y "acepta campos de tarjeta" se aplicaba también a rutas sin cuerpo (duda 117); en SEG-06-1 la llave corta no era base64 válido; en SEG-08-1 leía un código ya consumido y apartaba en la fila J (silla de ruedas, `ASIENTO_RESTRINGIDO`); en SEG-01-1 la columna "Prueba" se buscaba con una expresión demasiado estrecha.
- **E2E de la fase 8, Chromium:** `fase8-accesibilidad`: **5 pasan** (taquilla, puerta y gestión de gerencia, finanzas y TI) y **5 fallan por contraste** (`color-contrast`, impacto `serious`), que es **código aún no hecho (T-057)**: las 5 pantallas del flujo, la fila, las 11 pantallas del cliente auditadas (cartelera, ficha, mis entradas, mis compras, notificaciones, mi cuenta, Libro de Reclamaciones, los tres documentos legales e ingresar), y la portada y el aforo de gestión del supervisor y de operaciones. Ninguna otra regla seria o crítica apareció. Los nodos señalados se repiten: `.meta`, `dt`, títulos de sección, `legend`, `.boton`, enlaces activos de la navegación. Tres errores míos corregidos antes de esta cuenta: `count()` sin esperar al encabezado, "Mis compras" no está en el encabezado (se llega desde "Mis entradas") y `waitForLoadState('networkidle')`, que nunca llega en pantallas con sondeo o SSE. `fase8-humo-demo`: se omite (no hay `demo`).
- **Caos, F20** (`uv run pytest caos`, 51 s): **4 de 4 pasan.** `db` volvió en 1,5 s y 0,7 s; las dos compras terminaron `completada` con un cargo; las ventas previas siguen; el cuadre y los invariantes están bien y se vuelve a comprar enseguida.
- **Regresión de las fases 0 a 7** (`-m "not fase8"`, con las `lento`, 31 min 34 s): **493 pasan, 3 se omiten, 11 fallan.** Ninguna usa un archivo que cambié en esta sesión.
  - Duda 46 (7): SIS-02-1 ×3, SIS-02-2, F09, F13 y FIA-06-1 (F09 sin forzar).
  - Duda 85 (1): "429 desde la 21" (fue la 22).
  - Duda 59 de la implementadora (1): USA-04-1, por el historial.
  - Duda 28 (1): CB-29 en el límite exacto de 120 min (reloj real; intermitente).
  - **Prueba frágil, nueva (1):** CA-RF-OPE-01-4 "20 creaciones simultáneas solapadas, un solo 201": 2 de las 20 recibieron `LIMITE_DE_PETICIONES` (límite por cuenta de 5 escrituras/s con ráfaga 10, T-043, posterior a la prueba). Duda 118. No se corrigió en esta sesión.
  - El código está mal: 0.
- **E2E de las fases 1 a 7, Chromium: 29 de 29.**
- **`make invariantes`:** 17 de 17 sin filas. **`make revisar`:** pasa.
- **Generador de carga modificado** (`--humo`): 20 de 20 recorridos `completada`, con `compra_id` y `turnos-NN.csv`; la 4.1 sigue funcionando.
- **Sin ejecutar:** 4.1 "después", 4.2 (`generador.llegada`), 4.3 (falta **k6**; la persona prefirió no instalarlo por ahora), 4.5 y §5 (`caos.caida`), 4.6 (estrés), el simulacro de respaldo (faltan los guiones de T-056), la observabilidad (falta T-052) y el humo de `demo` (falta T-055). Ni `generador.llegada --humo` ni `caos.caida --humo` se probaron: el primero reinicia el escenario `carga` y el segundo cambia el entorno al perfil de carga y mata contenedores; quedan para la sesión de T-053. Son el código más nuevo y menos probado de esta sesión.

### Cómo se corre cada parte

| Qué | Comando |
|---|---|
| Aceptación de la fase 8 (entra en `make probar-aceptacion`) | `cd pruebas && uv run pytest aceptacion -m fase8` (sin la matriz completa ni la alerta de 7 min: `-m "fase8 and not lento"`) |
| Observabilidad (tras T-052) | `KC_URL_PROMETHEUS=… KC_URL_TEMPO=… uv run pytest aceptacion/test_fase8_observabilidad.py` |
| Accesibilidad | `cd pruebas/e2e && pnpm exec playwright test fase8-accesibilidad` (≈ 20 min; las violaciones menores quedan adjuntas al informe) |
| Humo de `demo` (tras T-055) | `KC_URL_DEMO=… [KC_DEMO_SESION=… KC_DEMO_CSRF=…] pnpm exec playwright test fase8-humo-demo` |
| F20 y cierre de 4.4 (**no** entra en `make probar-aceptacion`; reinicia `db`) | `cd pruebas && uv run pytest aceptacion/test_fase3_fallas.py && uv run pytest caos` |
| 4.1 después (V01 §4.7) | `docker compose -f docker-compose.yml -f docker-compose.carga.yml up -d --wait`, reinicio `carga` y `cd pruebas/carga && uv run python -m generador --salida ../../docs/evidencias/carga/<fecha>-carga-sostenida-despues` |
| 4.2 llegada masiva | `cd pruebas/carga && uv run python -m generador.llegada --salida ../../docs/evidencias/carga/<fecha>-llegada-masiva` (`--humo` primero) |
| 4.3 mismo asiento (necesita k6: `sudo pacman -S k6`) | `pruebas/carga/mismo_asiento.sh docs/evidencias/carga/<fecha>-mismo-asiento`; con `CAOS=1`, la de V01 §5 |
| 4.5 y V01 §5 | `cd pruebas && uv run python -m caos.caida {caida|db|simulador-lento} --salida ../docs/evidencias/carga/<fecha>-<escenario>` (`--humo` primero) |
| 4.6 estrés | `cd pruebas/carga && uv run python -m generador --estres --salida …-estres && uv run python -m generador.estres …-estres`; la variante con `fila_max_activos` alto: cambiar el parámetro con `PUT /admin/parametros/fila_max_activos` antes y devolverlo después |
| Simulacro de respaldo (tras T-056; destruye el volumen a mano) | `pruebas/guiones/simulacro-respaldo.md` |
| Guiones manuales | `pruebas/guiones/README.md` |

Orden sugerido para T-053 (una sola cosa a la vez; cada una deja el sistema bajo carga): 4.3 → 4.1 después → 4.2 → 4.5 → §5 (`db`, `simulador-lento`, `CAOS=1` de 4.3) → 4.6. Después de cada una: `make invariantes` y el cuadre (los guiones ya los registran).

### Dudas nuevas

102. **Matriz de permisos, rutas `sesion`.** E10 §4 no dice qué recibe el personal en las rutas de acceso `sesion` (mapa, apartar, compras, eventos…): la prueba solo exige que no responda `NO_AUTENTICADO` ni `MFA_REQUERIDO`. Para `cliente`, que el personal reciba `SIN_PERMISO` (así responde hoy).
103. **Alcance `sede` con un recurso que no existe.** Un rol con alcance de sede y un id inventado en la ruta puede recibir `SIN_PERMISO` o `NO_ENCONTRADO` (no hay sede con qué comparar): se aceptan los dos. Además, `GET /eventos?canal=1` responde `422 VALIDACION` **antes** que `401 NO_AUTENTICADO` a un anónimo (la validación de la consulta va antes que la sesión). Con un canal bien formado responde 401; la prueba usa uno bien formado. No lo clasifico como error del código, pero muestra el esquema a quien no inició sesión.
104. **Segundo factor frente a permiso.** V01 §6 dice "personal sin TOTP en cualquier ruta protegida → `MFA_REQUERIDO`"; E10 §3 comprueba el permiso (paso 1) antes que el segundo factor (paso 3). En las rutas de un permiso que el rol no tiene se acepta `SIN_PERMISO` o `MFA_REQUERIDO`. Hoy el código responde `MFA_REQUERIDO` en todas: cumple las dos lecturas.
105. **"Sin cifrados débiles" (V01 §6, SEG-03-1).** No se define. OpenSSL 4 ya no puede ofrecer RC4, 3DES, NULL ni EXPORT; se prueban intercambio RSA sin secreto hacia adelante (`kRSA`) y CBC con SHA-1, y el proxy rechaza los dos. Si el curso exige `testssl.sh` o `sslyze`, hay que instalarlos.
106. **SEG-04-1 y el simulador.** "Ningún registro contiene el número de tarjeta": se revisan `api`, `worker`, `proxy` y `db`, no el `simulador`, que hace de pasarela (es quien recibe la tarjeta). SEG-08-1, en cambio, nombra al `simulador` y se revisa. El CVV y el código de Yape son números cortos: se buscan junto a su nombre (`cvv`, `codigo`), no sueltos.
107. **Evidencias de T-053.** No se fijan: el nombre de los archivos de `docs/evidencias/planes/` (se busca `q1` … `q5` en el nombre), cómo consta que se usó el escenario `carga` (se busca "carga" en el texto o el nombre) ni el sufijo de cada carpeta de V01 §12 (se esperan `carga-sostenida`, `llegada-masiva`, `mismo-asiento`, `caida` y `estres`).
108. **A05, AM-29** ("el servidor guarda su propia hora…"): su columna "Prueba" dice solo "Riesgo residual (§5)". CA-RNF-SEG-01-1 pide que **cada** amenaza tenga una prueba. Es del diseño, no del código: o se agrega una prueba o el criterio admite riesgos aceptados.
109. **Simulacro (FIA-04-1).** El formato del registro no está fijado; la prueba lee "Tiempo total: N min" y "Pérdida: N min", que es lo que escribe `caos/simulacro_respaldo.py`.
110. **Informes de mutación y de cobertura.** No se fija su formato ni (cobertura) su carpeta: se usan `docs/evidencias/mutacion/` y `docs/evidencias/cobertura/`. Además, V01 §2 mide la cobertura "sobre unitarias + integración", pero `ci.yml` (y E11 §5.1) solo la mide en `unitarias`: discrepancia del diseño.
111. **Perfil `obs`.** E11 no fija qué servidor de métricas y de trazas usa ni sus puertos. Las pruebas leen `KC_URL_PROMETHEUS` y `KC_URL_TEMPO` (API estándar de Prometheus y Tempo) y se omiten sin ellas (amplía la 26).
112. **CA-RNF-OPE-01-2.** "Con el simulador provocando `500`" no produce `5xx` del sistema: E09 §5.4 reintenta y responde `202` o `503`. La prueba lo detecta y queda `xfail` si el sistema no da ningún 5xx. Pido decir cómo se provocan los 5xx (por ejemplo, un punto de falla).
113. **"El servidor no arranca sin `KC_CLAVE_DATOS`".** Con la llave vacía o inválida la aplicación no carga (`ValidationError` que nombra `clave_datos`), pero el proceso de `uvicorn` sigue vivo (salida 124 al cortarlo a los 40 s). La prueba lo acepta como "no arranca" (nunca llega a `Application startup complete`); E10 §10 dice "el arranque falla", que también puede leerse como "el proceso termina con error".
114. **Llegada masiva (4.2).** (a) "20 000 llegan en 60 s (40 % en los primeros 10 s). 5 000 llegan antes de la apertura": se interpreta 5 000 en la sala previa y 15 000 tras abrir, con 8 000 (40 % de 20 000) en los primeros 10 s. (b) Pedir 20 000 sesiones puede tardar más que los 2 min que faltan para abrir (V03 §3.7); el generador mueve la apertura con `PATCH /admin/preventas/{id}` como gerente. (c) "El ordinal crece con el instante de llegada" se mide con Spearman ≥ 0,99 (llegadas casi simultáneas pueden invertirse).
115. **4.3 y las filas.** "Una fila distinta en cada repetición" con 20 repeticiones no cabe en la sala regular de `fn_normal` (10 filas). Las rondas 0 a 9 usan el asiento 1 de A a J y las 10 a 19 el asiento 12 (primero del tercer segmento) de las mismas filas, que vuelven a estar vacías porque el ganador cancela.
116. **Humo en `demo`.** E11 §5.3 pide "una compra completa" en `demo`, donde no hay API de apoyo ni Mailpit: no hay forma automática de iniciar sesión (código por correo real). La prueba usa una cookie de una cuenta ya creada (`KC_DEMO_SESION`, `KC_DEMO_CSRF`); sin ella omite la compra. Pido decidir cómo se entra en `despliegue.yml` (una cuenta de prueba con llave de acceso virtual, un secreto, …).
117. **CA-RNF-SEG-04-2 en rutas sin cuerpo.** Las rutas que `openapi.json` declara sin cuerpo (por ejemplo `POST /filas/{ambito}/turnos`) ignoran lo que se mande y responden 200. Se toma "ninguna ruta acepta campos de tarjeta" como "ninguna ruta **con cuerpo**". Si se quiere que también esas rechacen un cuerpo, es un cambio del código.
118. **CA-RF-OPE-01-4 frente al límite por cuenta (E09 §13).** El criterio pide 20 creaciones **simultáneas** de una misma cuenta de operaciones; desde T-043 toda cuenta tiene 5 escrituras/s con ráfaga 10, así que algunas reciben `LIMITE_DE_PETICIONES` antes de llegar a la regla de solapamiento. La prueba (de la fase 1) debería exigir "a lo sumo un `201` y ninguna otra creación aceptada", o repartir las 20 entre varias cuentas de operaciones de LOL (la semilla tiene una sola). Pido decidir cuál; no la cambié todavía.

**Lo que quedó sin escribir o sin probar:**
- Ninguna prueba de carga, caos bajo carga, simulacro, observabilidad ni `demo` se ejecutó: dependen de T-052 a T-056 o de k6. Pueden salir errores de las propias pruebas cuando se corran, sobre todo en `generador.llegada`, `caos.caida` y el guion de k6.
- `fase8-accesibilidad` solo se corrió en Chromium; Firefox y WebKit quedan para T-057.
- La prueba con 5 usuarios, el recorrido con lector de pantalla, la traza en Grafana, el despliegue y la PC limpia son manuales: hay guion y comprobación de la evidencia, nada más.
- CA-RNF-MAN-03-1: no se ejecutó `mutmut` (lo hace la implementadora); solo se comprueba el informe.

## Sesión del 2026-12-03 — Correcciones de carga tras T-053 (sesión B)

Rama `pruebas-fase-8-carga` desde `main`. Corrige las pruebas de carga de la fase 8 que la implementadora encontró defectuosas al correrlas en T-053 (dudas de `avance/implementadora.md` en `t-053-rendimiento`). No se tocó `servidor/`, `simulador/`, `web/src/` ni `infra/`, ni la rama `t-053-rendimiento`.

| Duda | Clasificación | Por qué (diseño) | Qué se hizo |
|---|---|---|---|
| 398 (bloqueante) | **Prueba mal** | V01 §4: "límite por origen activo usando `X-KC-Origen-Simulado`"; cada usuario es un origen. `Usuario.pedir(..., con_sesion=False)` no mandaba la cabecera y los 2 000 usuarios compartían el origen del generador en `/sedes`, `/cartelera`, `/peliculas/{id}` y `/funciones/{id}` | `pedir` manda `X-KC-Origen-Simulado: <id del usuario>` también sin sesión, salvo hacia el simulador (va directo, V03 §1). `caos/caida.py` y `--estres` lanzan el mismo generador: heredan el arreglo sin cambios |
| 395 | **Prueba mal** | V01 §4.3 pide para la variante "las 3 primeras de una fila vacía", pero la sala regular tiene segmentos 4 + 7 + 4 (V03 §3) y apartar 1 a 3 deja la 4 aislada: `422 ASIENTO_AISLADO` (regla 5, después del bloqueo, E09 §4.1), cero ganadores siempre. El mismo V01 pide que la butaca "no pueda dejar un asiento aislado" y, en la variante, "a lo sumo 1 ganador por butaca" | La variante usa las 3 primeras del segmento central (5, 6, 7), que dejan 4 libres al lado y el pasillo al otro; umbral `count<=1` en las rondas de la variante (las 20 normales siguen en `count==1`). `setup` falla si alguna butaca no existe. Para el diseño: V01 §4.3 debería decir "3 butacas de un segmento que no dejen ninguna aislada" |
| 397 | **Prueba mal** | CLAUDE.md y E10: nunca registrar cookies ni tokens | `handleSummary` reemplaza `setup_data` por `{fid, rondas, sesiones: <número>}` antes de escribir `k6-resumen.json` |
| 399 | **Prueba mal** (no es contradicción del diseño) | RNF-ESP-03 mide la "antigüedad máxima de la **posición** mostrada" (G04). En `antes_de_apertura` no hay posición (`ordinal` null, E07 §5; la posición es `ordinal − admitidos_hasta`, regla 1) y el cliente solo muestra `abre_en`, que no envejece; la regla 4 lo hace esperar a propósito. ESP-03 no se aplica antes de conocer el ordinal | El hueco de ESP-03 empieza cuando `turnos/mio` devuelve el ordinal tras la apertura, no al pedir el turno. Humo: 7,0 s (antes 64 a 71 s) |
| 402 | **Prueba mal** | V01 §4.2: "se registra la CPU del generador y, si supera 80 %, la prueba se repite en otra máquina" | `generador.llegada` corre el mismo muestreo que la 4.1 (`bruto/cpu_generador.csv`, que `analisis` resume en `cpu_generador`) y `llegada.md` escribe el máximo por proceso con un aviso si pasa de 80 % |
| 403 | **Prueba mal** (dos defectos) | V01 §4.2: "500 ± 10 % en cada ventana de 1 min **mientras hay espera y cupo**" | (a) `medible` exige también `activos < max_activos` en toda la ventana (`max_activos` de la preventa; si falta, `fila_max_activos` = 2 000, E02); cada ventana lleva `con_cupo`. (b) `llegada.md` escribe las ventanas en la celda (`min k: admitidos/esperado cumple \| no \| sin cupo \| no medible`) y escapa los `\|` de los nombres de criterio, que rompían la tabla |
| 391 | **No es de la prueba: es del simulador** (igual que la duda 46) | E08 §5.1: el valor de la tarjeta "determina el comportamiento del cargo"; `…0135` corta la conexión y "solo lo encuentra la conciliación", `…0127` responde `500`. V01 §4.4 (F08, F09, F13) y CA-RF-SIS-02-1/2 esperan que el servidor **no** se entere por la respuesta. E09 §5.1 no está mal: el servidor reintenta con la misma clave (E09 §5.4), y el reintento idempotente debe repetir lo que pasó la primera vez (el mismo principio que E09 §5.1 aplica a nuestros pagos: "responder lo mismo que la primera vez"). Si el simulador responde `200` al reintento, la tarjeta deja de hacer lo que dice E08 §5.1, y F09/F13 ya no prueban la conciliación | **No se cambiaron las pruebas** (`test_fase3_avisos.py`, F09 y F13). Para el simulador: cortar (`…0135`) o responder `500` (`…0127`) en **todas** las llamadas de ese cargo, reintentos incluidos; `GET /pasarela/v1/cargos…` (lo que usa la conciliación) sigue devolviéndolo. Para el diseño: E08 §5.2 ("misma clave → `200` con el mismo cargo") debería decir "salvo las tarjetas de §5.1 que fijan la respuesta" |

### Comprobación

Entorno: `make levantar` (desde esta rama: el servidor de `main`) y luego el perfil de carga (`docker compose -f docker-compose.yml -f docker-compose.carga.yml up -d --wait` y `restart proxy`). Una prueba a la vez, solo humos; las completas son de la implementadora.

- **Límite por origen en una ruta pública** (curl, 60 `GET /sedes` simultáneos): con un mismo `X-KC-Origen-Simulado`, 26 `200` y 34 `429`; con uno distinto por petición, 60 `200`. El generador manda la cabecera sin sesión (`u00007` hacia `/sedes` y el mapa) y no hacia el simulador (comprobado con una sesión HTTP falsa).
- **`generador --humo` (4.1):** 20 de 20 recorridos, 0 errores en régimen, **0 `429`** y todos los umbrales cumplidos. Con 20 recorridos no se llega al límite, así que esto no demuestra la corrección: la demuestra la prueba de curl de arriba, y la medirá la 4.1 "después".
- **`generador.llegada --humo`:** sale bien; ESP-03 = 7,0 s; REN-06, RN-40 tras abrir, ESP-05 y FIA-03-1 cumplen; `cpu_generador.csv` escrito (máximo 20 % de un núcleo); la celda de ESP-02 muestra las ventanas. Con 400 usuarios no hay espera ni cambio de ritmo, así que ESP-02, el `ρ` de la sala previa y ESP-04 no dicen nada en el humo.
- **`caos.caida caida --humo`:** sale bien; 0 `429`; degradación tras `kill api-2` 5 s; 0 compras `completada` perdidas; invariantes y cuadre correctos; sonda 100 %. 4 tiempos agotados durante el `kill api-2` (esperables). El paso de Redis (minuto 12) no llega a correr en el humo.
- **`mismo_asiento.js` con 20 usuarios virtuales** (no con 1 000; el envoltorio `guiones/k6/k6` de `t-053-rendimiento`, copiado solo para esta corrida): 23 de 23 rondas con 1 ganador (las 3 de la variante también, antes 0), `otras_respuestas` = 0, 0 `5xx`, p99 191 ms. `k6-resumen.json` sin `kc_sesion` ni cookies.
- **`make invariantes`:** sin filas. Pyflakes sin errores; mypy sobre `llegada.py` y `usuario.py`: los mismos 10 avisos que antes del cambio (ninguno nuevo).
- **Pruebas de aceptación:** no se tocó ninguna (la 391 queda como está), así que no se volvieron a correr.

**Lo que queda sin probar:** las corridas completas de 4.1, 4.2, 4.3 (1 000 usuarios virtuales), 4.5 y 4.6 (son de la implementadora en la sesión C de T-053). En particular, que la 4.1 "después" quede sin `429` masivos con 2 000 usuarios, y que ESP-02 tenga ventanas medibles con cupo en la 4.2 completa.
