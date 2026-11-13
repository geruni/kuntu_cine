# G01 · Plan de implementación

> **Tipo:** especificación normativa · **Lectores:** IA implementadora (principal), estudiante (supervisa), IA verificadora (sabe qué probar en cada fase)
> 60 tareas en 9 fases. El orden numérico **es** el orden de ejecución: cada tarea solo depende de tareas con número menor.

## 1. Cómo trabajar cada tarea

1. **Leer** solo las secciones de la columna "Lee" (más `CLAUDE.md` y E02). No hace falta leer `aprendizaje/`.
2. **Una rama y una solicitud de integración por tarea** (`t-018-inventario`). Mensajes de commit en español: `T-018: apartar asientos con SKIP LOCKED`.
3. **Alcance cerrado:** implementar solo lo que pide la tarea. Si algo parece faltar en la especificación, **no inventar**: anotar la duda en la solicitud de integración y elegir la opción más conservadora.
4. **Pruebas propias:** unitarias del dominio y de integración contra PostgreSQL y Redis reales, en la misma tarea.
5. **Contrato:** regenerar `docs/api/openapi.json` (`make openapi`) si cambió la API.
6. **No tocar** `pruebas/` (es de la IA verificadora) ni `docs/diseno/`.

### Definición de "hecho" (aplica a todas)

- [ ] `make revisar` sin errores (incluye las fronteras entre módulos de E03 §4).
- [ ] `make probar-unitarias` y `make probar-integracion` en verde.
- [ ] Los criterios de aceptación listados pasan (`make probar-aceptacion`; si la IA verificadora aún no escribió esa prueba, la tarea queda "pendiente de verificación").
- [ ] `make invariantes` sin filas.
- [ ] Nombres exactamente como en E02. Sin `now()` de SQL en lógica de negocio. Sin dinero en `float`.
- [ ] Sin datos personales ni tokens en los registros.
- [ ] Migración de Alembic incluida si cambió el esquema, y reversible.

### Qué modelo usar

| Modelo | Para | Criterio |
|---|---|---|
| **Opus** | Concurrencia, consistencia de pagos, criptografía, seguridad, sin conexión, scripts atómicos | Un error aquí pierde dinero, vende un asiento dos veces o abre un hueco de seguridad; hay que razonar sobre intercalados y fallas |
| **Sonnet** | Altas, bajas y cambios; pantallas; plantillas; configuración; reportes | El camino está bien especificado y un error se ve en las pruebas |

Tamaño: **S** ≈ medio día de sesión, **M** ≈ un día, **L** ≈ dos a tres días (dividir en varias sesiones con el mismo objetivo).

## 2. Hitos

| Hito del curso | Al terminar | Qué se puede demostrar |
|---|---|---|
| **PC3** — interfaces y codificación I | Fase 3 | Un cliente compra por la web de principio a fin con pago simulado; evaluación heurística hecha; informe de carga "antes" |
| **PC4** — base de datos, servidor y prototipo | Fase 6 | Todos los requerimientos Must funcionando: taquilla, ingreso sin conexión, fila de preventa, reventa, cancelaciones; planes de ejecución; pruebas "mismo asiento" y "fallas en la compra" |
| **Entrega final** — pruebas, calidad y cierre | Fase 8 | Todo V02 en verde; pruebas de carga, estrés y caos con informe; seguridad; despliegue en la nube; evidencias |

Si falta tiempo, se recorta en este orden (de primero a último): T-059, T-050, T-058, T-015, T-019 (todas Should o Could). **Nunca** se recorta una tarea que cubra un Must. T-049 (pronóstico) **no** se recorta: cubre CA-RF-GER-02-2, porque las reglas de precio por ocupación esperada (RF-GER-02, Must) necesitan un pronóstico.

## 3. Tareas

### Fase 0 — Cimientos

| ID | Tarea | Lee | Depende | Hecho cuando | Modelo | Tam. |
|---|---|---|---|---|---|---|
| T-001 | **Repositorio y herramientas.** Estructura de E04; `Makefile`; `docker-compose.yml` con `db`, `redis`, `proxy`, `correo`; `pyproject.toml` con `uv`; `web/` con Vite; `ruff`, `mypy`, `import-linter` (contratos de niveles), ESLint; `.env.ejemplo`; guion de llaves | E04, E03 §2, §4 | — | `make preparar && make levantar` deja `GET /salud/vivo` en `200`; `make revisar` pasa | Sonnet | M |
| T-002 | **Plataforma, núcleo.** `config`, `bd` (transacción por petición), `redis`, `reloj` (con desfase de prueba), `errores` (formato de E07 §2), `dinero`, `registros` (filtro de datos personales), `telemetria`, `cripto` (AES-GCM, índice ciego), rutas de salud | E03 §7, E07 §1–2, E09 §1, E10 §6, §7.3 | T-001 | Unitarias de `dinero` (redondeos de E09 §1), `cripto` (ida y vuelta; AAD distinto falla) y del filtro de registros | Sonnet | M |
| T-003 | **Plataforma: bandeja de salida, `worker`, puntos de falla, cortacircuitos.** `outbox.publicar`, trabajo `despachar_outbox` con lotes de 100, 10 en paralelo y sin esperar mientras haya pendientes; armazón del `worker` (una tarea por trabajo, errores aislados) con la tabla `ejecucion_trabajo` para poner al día los trabajos de hora fija; `fallas.punto`; cortacircuitos con estado en Redis | E03 §7.2, §7.8, §9; E02 §9; E06 §11; E09 §5.4, §5.6 | T-002 | Integración: un evento se entrega aunque el `worker` muera a mitad (al menos una vez); un suscriptor que falla se reintenta con espera; **5 000 eventos pendientes se despachan en < 60 s**; un trabajo diario cuya hora pasó con el `worker` detenido corre al arrancar, una sola vez; el cortacircuitos recorre cerrado → abierto → semiabierto → cerrado | **Opus** | M |
| T-004 | **Plataforma: eventos en vivo.** `GET /eventos`, publicación por Redis Pub/Sub, agrupación de 500 ms por función, cola acotada con `resincronizar`, latido, `fin` | E08 §3, E03 §7.6 | T-002 | Integración con 2 procesos `api`: un mensaje publicado en uno llega a un cliente conectado al otro en < 1 s; una cola llena produce `resincronizar` | **Opus** | M |
| T-005 | **Integración continua.** `ci.yml` con los trabajos `estatico`, `unitarias`, `integracion`, `contrato`, `construir` | E11 §5.1 | T-001 | El flujo corre en una solicitud de integración y falla ante un error de `import-linter` | Sonnet | S |
| T-006 | **Parámetros y auditoría.** Tabla `parametro` con los valores de E02 §10, lectura con caché corta; `auditoria.registrar` con cadena de hash, disparador de inmutabilidad, privilegios, `verificar_cadena`, trabajo `ancla_auditoria` | E02 §10, E06 §4, §10, E09 §12 | T-003 | CA-RF-GER-16-1, 2 (por API cuando exista T-010); integración: alterar un registro con un usuario dueño hace fallar la verificación en el `seq` correcto; el usuario `kuntur_app` no puede hacer `UPDATE` | **Opus** | M |
| T-007 | **Soporte de pruebas.** Módulo `soporte_pruebas` con `reinicio` (escenario `vacio`), `reloj`, `fallas`, `trabajos`, `invariantes`, `outbox`; deshabilitado en `demo` | V03 §2 | T-003, T-006 | Las rutas responden según V03 §2; con `KC_ENTORNO=demo` responden `404` | Sonnet | M |
| T-008 | **Simulador.** Servicio `simulador`: tokens, cargos, reembolsos, avisos firmados con reintentos, valores de prueba, control de fallas, proveedor de comprobantes | E08 §5 | T-001 | Pruebas propias del simulador para cada valor de prueba y cada modo de falla | Sonnet | L |

### Fase 1 — Identidad y catálogo

| ID | Tarea | Lee | Depende | Hecho cuando | Modelo | Tam. |
|---|---|---|---|---|---|---|
| T-009 | **Cuentas de cliente.** Códigos por correo, registro, sesiones (cookie, CSRF, caché, listar y cerrar), consentimientos, documentos legales; `ServicioCorreo` con `CorreoSmtp` y la plantilla `codigo_acceso`; `soporte_pruebas`: `sesiones`, `codigos-acceso` | E10 §2.1, §2.3; E07 §3; E06 §2 | T-007 | CA-RF-CLI-17-1 a 3, CA-RF-CLI-19-1, CA-RF-CLI-20-1, CA-RF-CLI-21-1 | **Opus** | L |
| T-010 | **Personal, segundo factor y RBAC.** Contraseña Argon2id, TOTP, cambio de contraseña, `permisos.py` (matriz de E10 §4), `exigir_permiso` con sede, administración de personal, revocación de sesiones, **prueba que recorre todas las rutas de `openapi.json`** y exige que cada una sea pública o declare permiso | E10 §2.2, §3–5; E07 §3 | T-009 | CA-RF-ADM-01-2, 3; CA-RF-ADM-02-1, 2; la prueba de rutas pasa (y se mantiene en todas las tareas siguientes) | **Opus** | M |
| T-011 | **Catálogo y semilla.** Sedes (con `/admin/sedes` y el permiso `sede.administrar`), salas, asientos, películas, funciones con RN-01 a 03 (restricción de exclusión y disparador de formato), creación de `asiento_funcion` y `aforo_funcion`, trabajo `actualizar_estados_funcion`; semilla `base` y `carga` (sin historial todavía); `soporte_pruebas`: `funciones`, `semilla` | E06 §3; E07 §12; E05 §2.4; V03 §3 | T-010 | CA-RF-OPE-01-1 a 4 (el 5 se completa en T-017, cuando existen las versiones de precios); RN-04 y 7.4 de V02 §11; la semilla produce 42 salas y 6 300 butacas | Sonnet | L |
| T-012 | **Cartelera y búsqueda.** Lectura pública con caché, búsqueda por trigramas, `funcion_detalle` (los precios llegan en T-017: mientras tanto, precio base) | E07 §4 | T-011 | CA-RF-CLI-01-1 a 3; CA-RF-CLI-02-1 (sin `precio_desde` definitivo) | Sonnet | M |
| T-013 | **Bocetos y evaluación heurística.** Bocetos de las pantallas del flujo de compra, la fila, el lector y taquilla; informe de evaluación con las 10 heurísticas. *Lo hace el estudiante con apoyo de la IA* | E12 §2–4, §8–9 | — | CA-RNF-USA-04-1 | Sonnet | S |
| T-014 | **Web: base.** PWA (manifiesto, service worker con las estrategias de E12 §7), rutas por área con carga bajo demanda, cliente tipado generado de `openapi.json`, cliente SSE con el protocolo de E08 §3.3, estilos, formatos de moneda y fecha, mensajes de error de E12 §6; pantallas de ingreso, registro, cartelera, búsqueda y ficha | E12 §1, §6–7; E03 §10; E08 §3.3 | T-012, T-013 | CA-RNF-USA-01-1, CA-RNF-USA-05-1; extremo a extremo: registrarse e ingresar con código | Sonnet | L |
| T-015 | **Llaves de acceso (WebAuthn).** Registro y acceso con passkey en servidor y web | E10 §2.1; E07 §3 | T-014 | CA-RF-CLI-17-4 | **Opus** | M |

### Fase 2 — Precios y asientos

| ID | Tarea | Lee | Depende | Hecho cuando | Modelo | Tam. |
|---|---|---|---|---|---|---|
| T-016 | **Motor de precios (dominio puro).** `precios/dominio.py`: `calcular_precios`, condiciones, validación de versiones, detección de cambio grande. Sin base de datos | E09 §1–2 | T-002 | Unitarias con los ejemplos de V03 §3.4; propiedades P1 a P7 con `hypothesis`; cobertura de ramas ≥ 95 % | **Opus** | M |
| T-017 | **Versiones de precios y aprobaciones.** Tipos de entrada, versiones (borrador, publicación, vigencia, copia), simulación; módulo `aprobaciones` con resolutores y `AUTOAPROBACION_PROHIBIDA`; precios reales en `cartelera` | E09 §2.5–2.7; E07 §13; E06 §4, §9 | T-016, T-012 | CA-RF-GER-01-1; 02-1, 3; 03-1 a 3; 04-1, 2; 05-1; 06-1, 2; 08-1 a 3; 15-1, 2 (crear tipos de entrada); CA-RF-OPE-01-5 | **Opus** | L |
| T-018 | **Inventario: apartar, liberar, expirar.** `apartar` con `FOR UPDATE SKIP LOCKED`, reglas de selección (límites, restringidos, asiento aislado, un apartado por función), precios congelados, `liberar_apartado`, trabajo `expirar_apartados`, mapa, eventos en vivo, rutas `/apartados`; `soporte_pruebas`: `pases` (provisional hasta T-036) | E09 §3–4; E06 §5; E07 §4.2, §6; E05 §2.1 | T-017, T-004 | CA-RF-CLI-03-1; 05-1 a 5; CA-RF-GER-07-1 (parte de apartado); RN-08, RN-11, RN-12 de V02 §11; **integración: 200 corrutinas por el mismo asiento → 1 ganador**; solapadas → sin interbloqueo | **Opus** | L |
| T-019 | **Sugerencia de asientos.** Heurística de E09 §14 | E09 §14 | T-018 | CA-RF-CLI-04-1, 2 | Sonnet | S |
| T-020 | **Web: asientos.** Mapa accesible en SVG con eventos en vivo, sugerencia, apartar, contador, manejo de `ASIENTO_NO_DISPONIBLE` y `ASIENTO_AISLADO` | E12 §2, §4; E08 §3.3 | T-018, T-014 | CA-RF-CLI-03-2; CA-RNF-USA-03-2 (parte del mapa) | **Opus** | L |

### Fase 3 — Compra y pago → **PC3**

| ID | Tarea | Lee | Depende | Hecho cuando | Modelo | Tam. |
|---|---|---|---|---|---|---|
| T-021 | **Pagos: puerto e intentos.** `PasarelaPagos`, `PasarelaSimulada`, `intento_pago` con sus índices únicos, `cobrar` con tiempos límite, reintentos y cortacircuitos, prueba de contrato del puerto | E03 §6; E09 §5.1, §5.4; E06 §7; E08 §5 | T-008, T-003 | CA-RF-SIS-03-1 a 3; CA-RNF-COM-02-1 | **Opus** | M |
| T-022 | **Entradas: emisión y QR.** `llave_firma`, firma Ed25519, `token_qr`, `entradas.emitir`, `anular`, `GET /yo/entradas`, llaves públicas | E09 §9; E06 §8; E07 §7 | T-018 | CA-RF-CLI-09-1; CA-RF-CLI-11-1 (parcial); unitarias: token alterado o con otra llave no verifica | **Opus** | M |
| T-023 | **Compras: el flujo completo.** `POST /compras`, `POST /compras/{id}/pagos` (T1), `procesar_resultado_pago` (T2), `emitir` (T3), puntos de falla, estados de E05 §2.3, `fila.liberar_cupo` (provisional), `soporte_pruebas`: `compras-completadas`, `cuadre-dinero` | E09 §5.1–5.3, §5.6; E05 §2.3; E07 §6 | T-021, T-022 | CA-RF-CLI-07-1, 2; 26-1, 2; CA-RF-SIS-01-1 a 3; 7.3 de V02 §11; F02, F04, F05, F06, F15 de V01 §4.4 | **Opus** | L |
| T-024 | **Avisos y conciliación.** `POST /webhooks/pasarela/{pasarela}` con firma, ventana y deduplicación; trabajo `conciliar_pagos` (pasos A, B, C); reembolso automático de cargos sin compra (`registrar_pago_sin_compra`) | E09 §5.5, §5.7, §5.7.1; E08 §5.3 | T-023 | CA-RF-SIS-02-1, 2; CA-RNF-FIA-06-1; F01, F07 a F14, F21; CA-RNF-FIA-02-2 (CA-RF-FIN-01-1 se completa en T-025, con `procesar_reembolsos`) | **Opus** | M |
| T-025 | **Reembolsos y cancelación por el cliente.** `solicitar_reembolso`, trabajo `procesar_reembolsos`, suscriptor que avanza la compra, `POST /compras/{id}/cancelacion` | E09 §5.8, §7 | T-024 | CA-RF-CLI-08-2; CA-RF-CLI-16-1, 2; F03, F16 a F18 | **Opus** | M |
| T-026 | **Comprobantes.** `ProveedorComprobantes`, `ComprobantesSimulados`, suscriptor que crea el comprobante `pendiente`, trabajo `emitir_comprobantes` (numeración, envío, reintentos), boleta, factura, nota de crédito, PDF | E09 §17.1; E06 §9; E07 §10 | T-025 | CA-RF-CLI-10-1 a 3; CA-RNF-LEG-02-1 | Sonnet | M |
| T-027 | **Notificaciones.** Bandeja, plantillas de correo de E08 §2, suscriptores (encolan en `correo_saliente`), trabajo `enviar_correos`, evento `notificacion.nueva`, idempotencia | E08 §1.2, §2; E06 §11; E09 §17.1 | T-026 | CA-RF-CLI-13-1; CA-RF-CLI-14-1 (parcial); F19 | Sonnet | M |
| T-028 | **Web: pago y mis entradas.** Pasos 3 a 5, tokenización directa en la pasarela, clave de idempotencia persistida, pantalla "confirmando", mis entradas con QR dibujado en el dispositivo y guardado para uso sin conexión, historial | E12 §2, §6–7 | T-023, T-020 | CA-RNF-USA-01-2; CA-RF-CLI-12-1; CA-RF-SIS-03-4; CA-RNF-COM-01-1; CA-RNF-SEG-03-2 | Sonnet | L |
| T-029 | **Informe de carga "antes".** *Lo ejecuta la IA verificadora o el estudiante:* prueba 4.1 de V01 con una réplica y sin optimizaciones | V01 §4.1, §4.7 | T-028 | Existe `docs/evidencias/carga/antes.md` | Sonnet | S |

### Fase 4 — Taquilla e ingreso

| ID | Tarea | Lee | Depende | Hecho cuando | Modelo | Tam. |
|---|---|---|---|---|---|---|
| T-030 | **Caja y venta en taquilla.** Turnos, movimientos, arqueo; canal `taquilla` en apartar y comprar; efectivo; ventana de 20 min; reembolso en efectivo; regularización de tarifa como compra de origen `regularizacion` | E09 §5.3 (efectivo), §17.2, §17.3; E07 §6, §11; E05 §2.4 | T-025 | CA-RF-TAQ-01-1 a 4; 02-1, 2; 03-1; 04-1 a 3; 06-1; RN-17 de V02 §11 | Sonnet | L |
| T-031 | **Web: taquilla.** Pantalla de venta ancha con atajos, turno, cierre con arqueo, búsqueda por código, impresión | E12 §3 | T-030 | Extremo a extremo: venta en efectivo completa y cierre de caja | Sonnet | M |
| T-032 | **Ingreso en línea y aforo.** Dispositivos, funciones del día, manifiesto, validación en línea (ingreso, salida, reingreso), `aforo_funcion`, alerta al 90 %, eventos en vivo, trabajo `vencer_entradas` | E09 §10.1, §10.4; E07 §8; E06 §8 | T-023 | CA-RF-ING-01-1, 2; 04-1, 2; 05-1; CA-RF-SUP-01-1 a 3; CA-RF-CLI-09-2, 3; RN-36 y 7.2 de V02 §11; CA-RNF-REN-04-1 (parte en línea) | **Opus** | L |
| T-033 | **Sincronización y lectores.** `POST /ingreso/sincronizaciones` idempotente con conflictos, latidos, `conteo_completo` | E09 §10.3–10.4 | T-032 | CA-RF-ING-02-1 a 4; CA-RF-SUP-02-1 | **Opus** | M |
| T-034 | **Web: lector de puerta.** Lectura de QR con la cámara, verificación Ed25519 local, IndexedDB, decisión sin conexión, cola de pendientes, reloj lógico híbrido, sincronización, pantalla de resultado, modos | E09 §10.2; E12 §7–8 | T-033, T-014 | CA-RF-ING-01-3, 4; CA-RF-ING-05-2; Vitest: tabla de decisión sin conexión completa | **Opus** | L |
| T-035 | **Web: aforo en vivo.** Tablero del supervisor con alerta y lectores | E12 §3 | T-033 | Extremo a extremo: el aforo cambia en pantalla al validar | Sonnet | S |

### Fase 5 — Fila y preventa

| ID | Tarea | Lee | Depende | Hecho cuando | Modelo | Tam. |
|---|---|---|---|---|---|---|
| T-036 | **Fila: núcleo.** Scripts Lua `unirse`, `tick`, consulta de turno y la subrutina `abrir_si_corresponde` al comienzo de los tres, pase y cupo; ámbito `general` siempre activo; rutas de turnos y estado; trabajo `admitir_fila`; verificación del pase en mapa, sugerencia, apartar, eventos y reventa; comportamiento ante caída de Redis | E09 §6; E07 §5; E02 §13 | T-018 | CA-RF-CLI-06-1, 3, 4; CA-RNF-ESP-01-1; 03-1; 05-1, 2; integración: la cubeta admite `ritmo × t` ± 1 por ciclo | **Opus** | L |
| T-037 | **Preventas.** Configuración, apertura con orden aleatorio (en Redis, en el primer script tras `abre_en`; en PostgreSQL, en `admitir_fila`), estados, agotado y pausa, cambio de ritmo en vivo, límites por cuenta, cupo global entre ámbitos | E09 §6.3–6.5, §3; E07 §5; E06 §6 | T-036 | CA-RF-CLI-06-2; CA-RF-GER-10-1, 2; CA-RNF-ESP-02-2; 04-1, 2 | **Opus** | M |
| T-038 | **Web: sala de espera.** Posición, espera estimada, sondeo con aleatoriedad, reintentos silenciosos, paso automático al mapa, agotado | E07 §5 (reglas del cliente); E12 §2 | T-037 | CA-RF-CLI-06-5 | Sonnet | M |
| T-039 | **`proxy` completo y perfil de carga.** Micro-caché, límite por origen, SSE, cabeceras de seguridad, TLS, compresión; `docker-compose.carga.yml` con 2 réplicas | E11 §2; E10 §8 | T-036 | CA-RNF-OPE-06-1; CA-RNF-SEG-03-1; CA-RNF-SEG-09-1 | Sonnet | M |

### Fase 6 — Reventa, cancelaciones y control interno → **PC4**

| ID | Tarea | Lee | Depende | Hecho cuando | Modelo | Tam. |
|---|---|---|---|---|---|---|
| T-040 | **Reventa.** Publicar, reservar y comprar, finalizador, retirar, expirar, pago al vendedor, comprobantes de RN-35 | E09 §11; E07 §9; E05 §2.5 | T-036, T-026 | CA-RF-CLI-15-1 a 6; RN-35 de V02 §11 | **Opus** | L |
| T-041 | **Cancelación y reprogramación de funciones.** Suscriptores de `funcion.cancelada` (buscan las entradas por `entrada.funcion_id`; reembolsan las compras de regularización), opciones, elección, cambio de función, reembolso automático | E09 §8; E07 §6, §12 | T-040 | CA-RF-OPE-02-1 a 5 | **Opus** | L |
| T-042 | **Cortesías y bloqueos.** Bloqueo de asientos; cortesías con cupo, motivo, operación multi-función, aprobación de masivas, comprobante gratuito, correo `cortesia_emitida` | E09 §16; E07 §12, §14 | T-017, T-022 | CA-RF-OPE-03-1; CA-RF-GER-09-1 a 4; CA-RNF-LEG-02-2 | Sonnet | M |
| T-043 | **Antifraude y límites.** Reglas R1 a R6, bloqueos, límites por cuenta y por ruta | E09 §13 | T-023 | CA-RF-ADM-04-1 a 3; CA-RNF-SEG-09-2 | **Opus** | M |
| T-044 | **Web: reventa y cancelaciones.** Publicar, mis ofertas, comprar una oferta, cancelar una compra, elegir reembolso o cambio | E12 §3 | T-041 | Extremo a extremo: reventa completa entre dos clientes | Sonnet | M |
| T-045 | **Web: gestión I.** Catálogo, funciones, bloqueos, cancelar y reprogramar, precios (versiones, reglas, simulación, publicación), tipos de entrada, parámetros, preventas, aprobaciones, cortesías | E12 §3; E07 §12–14 | T-042 | Extremo a extremo: publicar un cambio grande con aprobación de un segundo gerente | Sonnet | L |

### Fase 7 — Finanzas, legal y analítica

| ID | Tarea | Lee | Depende | Hecho cuando | Modelo | Tam. |
|---|---|---|---|---|---|---|
| T-046 | **Finanzas.** `conciliacion_diaria`, diferencias, reembolso manual, reportes CSV, consulta de auditoría | E09 §5.7–5.8; E07 §14 | T-025 | CA-RF-FIN-01-1, 2; 02-1; 03-1; 04-1; CA-RF-ADM-03-1, 2 | Sonnet | M |
| T-047 | **Libro de Reclamaciones.** Registro, constancia, seguimiento, atención, plazo en días hábiles, trabajo `vigilar_reclamos` | E07 §10; E06 §11 | T-027 | CA-RF-CLI-22-1, 2; CA-RNF-LEG-03-1 | Sonnet | M |
| T-048 | **Privacidad.** Descarga de datos, borrado de cuenta, política de cancelación publicada | E10 §7 | T-047 | CA-RF-CLI-20-2 a 4; CA-RNF-LEG-01-1; CA-RNF-LEG-04-1 | **Opus** | M |
| T-049 | **Pronóstico.** Generador del historial sintético, modelo, línea base, validación temporal, corrida semanal, dulcería, rutas | E09 §15; E06 §12 | T-011 | CA-RF-OPE-04-1; CA-RNF-DAT-01-1; CA-RF-GER-02-2 con la regla de ocupación esperada | **Opus** | L |
| T-050 | **Panel de gerencia.** Ventas, ocupación, pronóstico frente a lo real | E07 §14 | T-049 | CA-RF-GER-12-1 | Sonnet | M |
| T-051 | **Web: gestión II y cuenta.** Conciliación, reembolsos, reportes, auditoría, personal, antifraude, reclamos, pronóstico, panel; en el área cliente: privacidad, sesiones, reclamo, notificaciones | E12 §3, §11 | T-046 a T-050 | CA-RF-CLI-14-1 completo; extremo a extremo: presentar un reclamo y verlo respondido | Sonnet | L |

### Fase 8 — Endurecimiento y cierre → **Entrega final**

| ID | Tarea | Lee | Depende | Hecho cuando | Modelo | Tam. |
|---|---|---|---|---|---|---|
| T-052 | **Observabilidad.** Métricas de E11 §6.2, tramos manuales, tableros, SLO, alertas | E11 §6, §9 | T-039 | CA-RNF-OPE-01-1, 2; CA-RNF-OPE-03-1 | Sonnet | M |
| T-053 | **Rendimiento.** `EXPLAIN (ANALYZE, BUFFERS)` de Q1 a Q7; ejecutar las pruebas 4.1 a 4.6 con la IA verificadora; corregir cuellos de botella; informes | E06 §13; V01 §4; A04 | T-052 | CA-RNF-REN-01-1 a 08-1; CA-RNF-ESP-02-1; CA-RNF-FIA-01-1 a 3; 03-1, 2; 05-1; 07-1; informe "antes y después" | **Opus** | L |
| T-054 | **Seguridad.** `seguridad.yml` (SAST, SCA, DAST, secretos, imágenes); corregir hallazgos; lista de verificación ASVS nivel 2; pruebas de V01 §6 en verde | E10; E11 §5.2; V01 §6 | T-039 | CA-RNF-SEG-01-1 a 08-1; CA-RF-ADM-01-1 | **Opus** | M |
| T-055 | **Despliegue en la nube.** `render.yaml`, Pages Function de `/api` (con sus alternativas si falla algo de AV-16), `CorreoHttp`, modo `KC_PROCESO=todo`, conexión a Neon por el agrupador sin caché de sentencias preparadas, pronóstico reducido en `demo`, `despliegue.yml` con prueba de humo | E11 §3, §5.3 | T-052 | CA-RNF-OPE-02-1, 2 | Sonnet | M |
| T-056 | **Respaldo y simulacro.** Archivado de WAL, guiones de respaldo y restauración, simulacro documentado | E11 §7 | T-039 | CA-RNF-FIA-04-1 | Sonnet | S |
| T-057 | **Accesibilidad y usabilidad.** `axe-core` en el flujo, correcciones, recorrido con teclado y lector de pantalla; apoyo a la prueba con 5 usuarios | E12 §4–5, §10 | T-051 | CA-RNF-USA-02-1; CA-RNF-USA-03-1, 2 | Sonnet | M |
| T-058 | **Mutación de precios.** `mutmut` sobre `precios/dominio.py`; matar o justificar mutantes | V01 §7 | T-016 | CA-RNF-MAN-03-1 | Sonnet | S |
| T-059 | **Adaptador de Mercado Pago (opcional).** `PasarelaMercadoPago` con credenciales de prueba; debe pasar la prueba de contrato de T-021 sin tocar `compras` | E03 §6; AV-11 | T-024 | La batería de contrato pasa con `KC_PASARELA=mercadopago` | **Opus** | M |
| T-060 | **Cierre.** `README`, actualización de la trazabilidad con el resultado de cada criterio, índice de evidencias, cobertura final | G03; V01 §11–12 | todas | CA-RNF-MAN-01-1, 02-1, 04-1; todo V02 en verde o con su excepción documentada | Sonnet | S |

## 4. Trampas conocidas (leer antes de las tareas marcadas)

| Tarea | Trampa | Qué hacer |
|---|---|---|
| T-003 | Marcar el evento como procesado **antes** de ejecutar los suscriptores pierde eventos si el proceso muere | Ejecutar primero, marcar después; por eso los suscriptores son idempotentes |
| T-004 | Publicar el evento en vivo dentro de la transacción avisa de cambios que luego se revierten | Publicar solo después del `COMMIT` |
| T-018 | `SELECT … FOR UPDATE` sin `SKIP LOCKED` hace que 999 peticiones esperen en cola y agoten el tiempo límite | Usar `SKIP LOCKED` y tratar "menos filas de las pedidas" como no disponible |
| T-018 | Actualizar sin `ORDER BY` puede interbloquear selecciones solapadas | Bloquear siempre en orden de `asiento_id` |
| T-018 | Usar `now()` de PostgreSQL rompe el reloj de prueba | Pasar `:ahora` como parámetro |
| T-021 | Reintentar un cobro con una clave nueva cobra dos veces | La clave hacia la pasarela es `intento_pago.id` y nunca cambia entre reintentos |
| T-021 | Contar un rechazo de negocio como falla abre el cortacircuitos con tarjetas sin fondos | Solo cuentan errores de conexión, tiempos agotados y `5xx` |
| T-023 | Llamar a la pasarela con una transacción abierta retiene conexiones y bloqueos durante segundos | T1 → `COMMIT` → llamada externa → T2 |
| T-023 | Suponer que la respuesta de la pasarela llega antes que el aviso | Los tres caminos llaman a `procesar_resultado_pago`, que empieza comprobando si el intento sigue `en_proceso` |
| T-023 | Marcar `rechazado` un intento por tiempo agotado | Queda `en_proceso`; solo lo resuelve una respuesta explícita o la conciliación |
| T-024 | Comparar la firma con `==` permite un ataque de tiempo | `hmac.compare_digest`; verificar sobre el cuerpo **exacto** recibido, antes de interpretar el JSON |
| T-032 | Rechazar al sincronizar lo que un lector ya aceptó sin conexión | Nunca: se registra con `conflicto` |
| T-034 | Verificar la firma con la API criptográfica del navegador falla en navegadores sin Ed25519 | Usar `@noble/ed25519` |
| T-034 | Dejar que el service worker cachee o reintente peticiones de la API de compra | Solo red para todo lo que no sea lectura de entradas y cartelera |
| T-036 | Leer y escribir la cola con varias órdenes de Redis separadas rompe el orden bajo concurrencia | Cada operación es **un** script Lua |
| T-036 | Con Redis caído, dejar pasar a todos en una preventa | Preventa: falla cerrada (`503`); `general`: falla abierta |
| T-040 | Emitir la entrada nueva antes de anular la original viola `entrada_viva_uq` | Anular primero, emitir después, en la misma transacción |
| T-041 | Procesar una cancelación masiva en una sola transacción bloquea la tabla y, si falla, se pierde todo | Lotes; una transacción por compra; todo idempotente |
| T-049 | Mezclar semanas futuras en el entrenamiento (fuga de datos) da un MAPE irreal | Validación de origen móvil: entrenar solo con fechas anteriores a la evaluada |
| Todas | Añadir un permiso comparando `usuario.rol == "…"` en un router | Declarar el permiso; la tabla está solo en `cuentas/permisos.py` |

## 5. Lo que **no** se implementa

Todo lo de E01 §2.2 (alcance D), §2.3 (alcance F) y las variantes avanzadas de A07 §3. Si una tarea parece necesitar algo de esa lista, es señal de que se está saliendo del alcance: detenerse y reportarlo.
